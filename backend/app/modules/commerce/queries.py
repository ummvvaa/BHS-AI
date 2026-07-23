"""SQL слоя метрик коммерции — единый источник запросов для API и дашборда.

Перенос analytics_core/queries.py боевой системы. Паттерн «слой метрик = один
источник SQL» сохранён намеренно: те же запросы кормят и ручки /api/commerce/*,
и хуки дашборда, поэтому цифра на дашборде не может разойтись с цифрой раздела.

ДВЕ БАЗЫ РАСЧЁТА — ядро семантики, упрощать нельзя:
  • closed-in-period — сделки, ЗАКРЫТЫЕ в периоде (по closed_at). Отвечает на
    «сколько продали за месяц»; conversion_pct = выигранные / закрытые.
  • created-когорта  — сделки, СОЗДАННЫЕ в периоде (по created_at), с их судьбой
    независимо от даты закрытия. Отвечает на «что принёс трафик периода»;
    conversion_cohort_pct — это и есть «Конверсия в продажу».
Смешивать нельзя: CAC/ROAS считаются ТОЛЬКО на когорте, иначе выручка прошлых
месяцев делится на расход текущего.

Период всюду полуинтервал [from, to+1): сессия БД живёт в Asia/Almaty
(core/db.py), поэтому границы суток совпадают с местным календарём.
"""
from __future__ import annotations

# ── Воронка ─────────────────────────────────────────────────────────────────
# entered = сколько сделок ВХОДИЛО в статус за период (по времени смены), а не
# сколько стоит там сейчас. Немонотонность (в поздний статус входило больше, чем
# в ранний) КОРРЕКТНА: часть сделок заводят сразу в середине воронки.
FUNNEL = """
WITH pipeline AS (
    SELECT COALESCE(
        (SELECT pipeline_id FROM stg.pipelines WHERE is_main ORDER BY pipeline_id LIMIT 1),
        (SELECT pipeline_id FROM stg.pipelines ORDER BY sort, pipeline_id LIMIT 1)
    ) AS id
),
entered AS (
    SELECT sc.status_after AS status_id, count(DISTINCT sc.lead_id) AS cnt
      FROM stg.stage_changes sc
      JOIN commerce.leads_in_scope l ON l.lead_id = sc.lead_id
     WHERE l.pipeline_id = (SELECT id FROM pipeline)
       AND sc.status_after IS NOT NULL
       AND sc.changed_at >= :date_from
       AND sc.changed_at <  (CAST(:date_to AS date) + 1)
     GROUP BY 1
),
current_state AS (
    SELECT status_id, count(*) AS cnt
      FROM commerce.leads_in_scope
     WHERE pipeline_id = (SELECT id FROM pipeline)
     GROUP BY 1
),
-- Сколько сделка простояла в статусе: от входа до следующей смены (или до
-- «сейчас», если она всё ещё там).
dwell AS (
    SELECT status_id,
           avg(EXTRACT(EPOCH FROM (next_at - changed_at)) / 86400.0) AS days
      FROM (
        SELECT sc.status_after AS status_id,
               sc.changed_at,
               COALESCE(lead(sc.changed_at) OVER (PARTITION BY sc.lead_id
                                                  ORDER BY sc.changed_at), now()) AS next_at
          FROM stg.stage_changes sc
          JOIN commerce.leads_in_scope l ON l.lead_id = sc.lead_id
         WHERE l.pipeline_id = (SELECT id FROM pipeline)
           AND sc.status_after IS NOT NULL
      ) t
     GROUP BY 1
)
SELECT s.status_id,
       s.name AS stage,
       s.sort,
       s.is_won,
       s.is_lost,
       COALESCE(e.cnt, 0) AS entered,
       COALESCE(c.cnt, 0) AS current_count,
       round(COALESCE(d.days, 0)::numeric, 1)::float AS avg_days_in_stage
  FROM stg.statuses s
  LEFT JOIN entered       e ON e.status_id = s.status_id
  LEFT JOIN current_state c ON c.status_id = s.status_id
  LEFT JOIN dwell         d ON d.status_id = s.status_id
 WHERE s.pipeline_id = (SELECT id FROM pipeline)
 ORDER BY s.sort, s.status_id
"""

# ── Каналы: created-когорта ─────────────────────────────────────────────────
# Все счётчики — по когорте созданных в периоде сделок: только так лиды и
# продажи соотносятся с расходом ЭТОГО периода. Закрытая база отдаётся
# дополнительными полями, чтобы не терять вторую точку зрения.
CHANNELS_COHORT = """
SELECT a.channel                                               AS code,
       -- Лиды считаем ВСЕ: в момент прихода лида продукт ещё не известен, а
       -- расход на него уже потрачен (см. миграцию 020).
       count(*)                                                AS leads,
       count(*) FILTER (WHERE ss.is_school_won)                AS contracts,
       count(*) FILTER (WHERE l.qual_status = 'квал')          AS qual,
       count(*) FILTER (WHERE l.qual_status = 'не квал')       AS disqual,
       count(*) FILTER (WHERE ss.is_other_product)             AS other_product,
       COALESCE(sum(l.price) FILTER (WHERE ss.is_school_won), 0)::float AS revenue
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
 WHERE l.created_at >= :date_from
   AND l.created_at <  (CAST(:date_to AS date) + 1)
 GROUP BY a.channel
"""

CHANNELS_CLOSED = """
SELECT a.channel                                                AS code,
       count(*) FILTER (WHERE l.is_closed)                      AS deals_closed,
       count(*) FILTER (WHERE ss.is_school_won)                 AS deals_won,
       COALESCE(sum(l.price) FILTER (WHERE ss.is_school_won), 0)::float AS revenue_closed
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
 WHERE l.closed_at >= :date_from
   AND l.closed_at <  (CAST(:date_to AS date) + 1)
 GROUP BY a.channel
"""

# ── Расход Meta ─────────────────────────────────────────────────────────────
# Разнесение по каналам правилами владельца (commerce.spend_rules): на каждое
# объявление берётся ПЕРВОЕ подходящее правило по priority. Курс дня — с
# carry-forward (выходные/праздники). Если курса нет ВОВСЕ за часть периода,
# поднимается any_missing_fx и тенговые метрики становятся NULL: выдумывать
# курс нельзя.
SPEND_BY_CHANNEL = """
WITH ad AS (
    SELECT m.ad_id, m.day, m.ad_name, m.campaign_name, m.spend_usd, fx.usd_kzt,
           m.destination_type, m.optimization_goal
      FROM stg.meta_creative_daily m
      -- Только школьная реклама: в одном кабинете с ней крутится лагерь, и его
      -- расход, делённый на школьные договоры, завысил бы CAC школы.
      JOIN commerce.instagram_accounts ig
        ON ig.instagram_user_id = m.instagram_user_id AND ig.is_school
      -- Кампании-исключения: крутятся со школьной страницы, но школе не
      -- принадлежат (лагеря). Страницей их не отделить — только по имени.
      AND NOT EXISTS (SELECT 1 FROM commerce.spend_exclusions e
                       WHERE e.enabled
                         AND ((e.match_field = 'campaign_name'
                               AND m.campaign_name ILIKE '%%' || e.match_value || '%%')
                           OR (e.match_field = 'ad_name'
                               AND m.ad_name ILIKE '%%' || e.match_value || '%%')))
      LEFT JOIN LATERAL (
          SELECT f.usd_kzt FROM stg.fx_rates f
           WHERE f.rate_date <= m.day
           ORDER BY f.rate_date DESC LIMIT 1
      ) fx ON true
     WHERE m.day >= :date_from AND m.day <= :date_to
),
-- Ручное правило по имени кампании — ИСКЛЮЧЕНИЕ, оно важнее назначения.
by_rule AS (
    SELECT DISTINCT ON (ad.ad_id, ad.day)
           ad.ad_id, ad.day, r.channel_code
      FROM ad
      JOIN commerce.spend_rules r
        ON r.enabled
       AND ((r.match_field = 'campaign_name' AND r.match_op = 'contains'
             AND ad.campaign_name ILIKE '%%' || r.match_value || '%%')
         OR (r.match_field = 'campaign_name' AND r.match_op = 'equals'
             AND ad.campaign_name = r.match_value)
         OR (r.match_field = 'ad_name' AND r.match_op = 'contains'
             AND ad.ad_name ILIKE '%%' || r.match_value || '%%')
         OR (r.match_field = 'ad_name' AND r.match_op = 'equals'
             AND ad.ad_name = r.match_value))
     ORDER BY ad.ad_id, ad.day, r.priority, r.id
),
-- Назначение группы объявлений — основа. Точное совпадение по паре
-- (назначение, цель) важнее совпадения только по назначению.
by_destination AS (
    SELECT DISTINCT ON (ad.ad_id, ad.day)
           ad.ad_id, ad.day, d.channel_code
      FROM ad
      JOIN commerce.destination_channels d
        ON d.destination_type = ad.destination_type
       AND (d.optimization_goal = '' OR d.optimization_goal = ad.optimization_goal)
     ORDER BY ad.ad_id, ad.day, (d.optimization_goal <> '') DESC
),
matched AS (
    SELECT ad.ad_id, ad.day, ad.spend_usd, ad.usd_kzt,
           COALESCE(r.channel_code, d.channel_code) AS channel_code
      FROM ad
      LEFT JOIN by_rule        r ON r.ad_id = ad.ad_id AND r.day = ad.day
      LEFT JOIN by_destination d ON d.ad_id = ad.ad_id AND d.day = ad.day
     WHERE COALESCE(r.channel_code, d.channel_code) IS NOT NULL
)
SELECT channel_code,
       COALESCE(sum(spend_usd), 0)::float AS spend_usd,
       sum(spend_usd * usd_kzt)::float    AS spend_kzt,
       bool_or(usd_kzt IS NULL)           AS any_missing_fx
  FROM matched
 GROUP BY channel_code
"""

# Авторитетный итог расхода за период: от него считается нераспределённый
# остаток. Инвариант — Σ разнесённого + нераспределённое = этот итог.
SPEND_TOTAL = """
SELECT count(*)                                AS days,
       COALESCE(sum(m.spend_usd), 0)::float    AS spend_usd,
       sum(m.spend_usd * fx.usd_kzt)::float    AS spend_kzt,
       bool_or(fx.usd_kzt IS NULL)             AS any_missing_fx,
       COALESCE(sum(m.impressions), 0)::bigint AS impressions,
       COALESCE(sum(m.clicks), 0)::bigint      AS clicks
  FROM stg.meta_ad_daily m
  LEFT JOIN LATERAL (
      SELECT f.usd_kzt FROM stg.fx_rates f
       WHERE f.rate_date <= m.day
       ORDER BY f.rate_date DESC LIMIT 1
  ) fx ON true
 WHERE m.day >= :date_from AND m.day <= :date_to
"""

# Разделение расхода на школу, лагерь и неклассифицированное — по инстаграм-
# странице объявления. Лагерный расход НЕ выбрасывается: он остаётся видимой
# строкой, иначе выписка рекламного кабинета перестанет сходиться с дашбордом.
SPEND_SPLIT = """
WITH ad AS (
    SELECT m.spend_usd,
           m.instagram_user_id,
           m.campaign_name,
           m.ad_name,
           fx.usd_kzt,
           EXISTS (SELECT 1 FROM commerce.spend_exclusions e
                    WHERE e.enabled
                      AND ((e.match_field = 'campaign_name'
                            AND m.campaign_name ILIKE '%%' || e.match_value || '%%')
                        OR (e.match_field = 'ad_name'
                            AND m.ad_name ILIKE '%%' || e.match_value || '%%'))) AS excluded
      FROM stg.meta_creative_daily m
      LEFT JOIN LATERAL (
          SELECT f.usd_kzt FROM stg.fx_rates f
           WHERE f.rate_date <= m.day
           ORDER BY f.rate_date DESC LIMIT 1
      ) fx ON true
     WHERE m.day >= :date_from AND m.day <= :date_to
)
SELECT count(*)                                                            AS rows_total,
       COALESCE(sum(ad.spend_usd), 0)::float                               AS ad_total_usd,
       COALESCE(sum(ad.spend_usd) FILTER (WHERE ig.is_school AND NOT ad.excluded), 0)::float
                                                                           AS school_usd,
       sum(ad.spend_usd * ad.usd_kzt) FILTER (WHERE ig.is_school AND NOT ad.excluded)::float
                                                                           AS school_kzt,
       -- Лагерь = чужая страница ИЛИ кампания-исключение со школьной страницы.
       COALESCE(sum(ad.spend_usd) FILTER (WHERE ig.is_school = false OR ad.excluded), 0)::float
                                                                           AS camp_usd,
       COALESCE(sum(ad.spend_usd) FILTER (WHERE ig.instagram_user_id IS NULL AND NOT ad.excluded), 0)::float
                                                                           AS unclassified_usd,
       COALESCE(bool_or(ad.usd_kzt IS NULL) FILTER (WHERE ig.is_school AND NOT ad.excluded), false)
                                                                           AS any_missing_fx
  FROM ad
  LEFT JOIN commerce.instagram_accounts ig
         ON ig.instagram_user_id = ad.instagram_user_id
"""

# ── Причины отказа: closed-база ─────────────────────────────────────────────
LOSS_REASONS = """
SELECT COALESCE(NULLIF(btrim(l.loss_reason), ''), 'не указано') AS reason,
       count(*)                                                 AS count,
       COALESCE(sum(l.price), 0)::float                          AS revenue_lost
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
 WHERE l.is_lost
   AND NOT ss.is_other_product
   AND l.closed_at >= :date_from
   AND l.closed_at <  (CAST(:date_to AS date) + 1)
 GROUP BY 1
 ORDER BY count(*) DESC
"""

# ── Продажи периода: closed-база ────────────────────────────────────────────
# Считаются по дате ЗАКРЫТИЯ: сделка, созданная в июне и выигранная в июле, —
# продажа июля, хотя в когорту июля она не входит. Это вторая база расчёта, и
# смешивать её с когортой нельзя (см. шапку файла).
#
# Три корзины, и «прочее» показывается наравне со школой: продажа лагеря — это
# по-прежнему деньги отдела, просто не школьные. Спрятать её значило бы потерять
# работу менеджеров из виду.
SALES_CLOSED = """
SELECT CASE WHEN ss.is_school_won   THEN 'school'
            WHEN ss.is_other_product THEN 'other'
            ELSE 'unclassified' END          AS bucket,
       COALESCE(ss.product, '(не указан)')   AS product,
       count(*)                              AS deals,
       COALESCE(sum(l.price), 0)::float      AS revenue
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
 WHERE l.is_won
   AND l.closed_at >= :date_from
   AND l.closed_at <  (CAST(:date_to AS date) + 1)
 GROUP BY 1, 2
 ORDER BY 4 DESC
"""

# ── Менеджеры: когорта созданных ────────────────────────────────────────────
# deals — сколько сделок пришло менеджеру за период, won — сколько из них
# выиграно. Так виден вклад менеджера в трафик периода, а не хвост старых
# сделок, случайно закрытых в этом месяце.
MANAGERS = """
SELECT COALESCE(NULLIF(l.manager_name, ''), 'не назначен')       AS name,
       count(*)                                                  AS deals,
       count(*) FILTER (WHERE ss.is_school_won)                  AS won,
       count(*) FILTER (WHERE l.is_closed AND NOT l.is_won)      AS lost,
       COALESCE(sum(l.price) FILTER (WHERE ss.is_school_won), 0)::float AS revenue
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
 WHERE l.created_at >= :date_from
   AND l.created_at <  (CAST(:date_to AS date) + 1)
 GROUP BY 1
 ORDER BY count(*) FILTER (WHERE l.is_won) DESC, count(*) DESC
"""

# ── Данные к дозаполнению: школьные успешки с пустыми обязательными полями ──
# Комдир видит список и раздаёт поручения. Каждый прогон ETL пересобирает stg —
# карточка, исправленная в amoCRM, уходит из списка на ближайшем часовом синке.
# Обязательные поля успешки: класс (8–11), язык обучения, ФИО ученика.
INCOMPLETE_WON = """
SELECT l.lead_id,
       replace(p.name, ' (архив)', '')                  AS pipeline,
       l.price::float                                    AS amount,
       COALESCE(NULLIF(l.manager_name, ''), 'не назначен') AS manager,
       (l.closed_at AT TIME ZONE 'Asia/Almaty')::date    AS closed_at,
       (l.class_raw = '' OR l.class_raw !~ '^(8|9|10|11)$')          AS missing_class,
       (lower(l.language_raw) NOT IN ('казахский', 'русский'))       AS missing_language,
       (l.student_name_raw = '')                                     AS missing_student_name
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
  JOIN stg.pipelines p ON p.pipeline_id = l.pipeline_id
 WHERE ss.is_school_won
   AND l.closed_at >= :date_from
   AND l.closed_at <  (CAST(:date_to AS date) + 1)
   AND (l.class_raw = '' OR l.class_raw !~ '^(8|9|10|11)$'
        OR lower(l.language_raw) NOT IN ('казахский', 'русский')
        OR l.student_name_raw = '')
 ORDER BY l.price DESC, l.lead_id
"""

# ── Дашборд ─────────────────────────────────────────────────────────────────
# Когорта периода и такая же когорта предыдущего периода равной длины (для
# delta_pct), плюс выигранные из когорты.
KPI_LEADS = """
SELECT count(*) FILTER (WHERE created_at >= :date_from
                          AND created_at <  (CAST(:date_to AS date) + 1))       AS leads,
       count(*) FILTER (WHERE created_at >= (CAST(:date_from AS date) - :span)
                          AND created_at <  :date_from)                 AS leads_prev,
       count(*) FILTER (WHERE created_at >= :date_from
                          AND created_at <  (CAST(:date_to AS date) + 1)
                          AND ss.is_school_won)                         AS won_cohort
  FROM commerce.leads_in_scope l
  JOIN commerce.lead_sales_scope ss ON ss.lead_id = l.lead_id
"""

# Холодный лид: создан, ещё в работе, с момента создания прошло больше порога, а
# движения по воронке не было. Пока нет переписок Wazzup, «нет ответа»
# приближается отсутствием смены статуса — это честнее, чем не показывать ничего.
COLD_LEADS = """
SELECT count(*) AS cnt
  FROM commerce.leads_in_scope l
 WHERE NOT l.is_closed
   AND l.created_at >= :date_from
   AND l.created_at <  (CAST(:date_to AS date) + 1)
   AND l.created_at <  now() - make_interval(hours => :cold_hours)
   AND NOT EXISTS (SELECT 1 FROM stg.stage_changes sc WHERE sc.lead_id = l.lead_id)
"""

# Свежесть данных для футера «Данные на ЧЧ:ММ».
DATA_FRESHNESS = """
SELECT max(last_run_at) AS last_success_at
  FROM etl.sync_state
 WHERE last_run_status = 'success'
"""
