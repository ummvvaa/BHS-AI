-- ============================================================================
-- 016 — COMMERCE: пересоздание витрин после правки вью атрибуции
-- ----------------------------------------------------------------------------
-- Миграция 015 пересобирала commerce.lead_attribution через DROP ... CASCADE
-- (в вью добавился приоритет is_override, а CREATE OR REPLACE состав колонок
-- менять не умеет). Каскад снёс матвью mart.traffic, которая на неё опирается.
--
-- ПРАВИЛО НА БУДУЩЕЕ: любая миграция, дропающая commerce.lead_attribution,
-- обязана следом пересоздать витрины — иначе ближайший прогон ETL упадёт на
-- REFRESH несуществующей матвью. Определения ниже не изменились.
-- ============================================================================

-- ── Воронка: сколько сейчас в статусе + сколько когда-либо в него входило ────
-- «Входило» считается по событиям смены статуса ПЛЮС текущее положение сделки
-- (сделка, созданная сразу в статусе, события не имеет). Немонотонность
-- (в поздний статус входило больше, чем в ранний) — КОРРЕКТНА: часть сделок
-- заводят минуя первые шаги.
DROP MATERIALIZED VIEW IF EXISTS mart.funnel CASCADE;
CREATE MATERIALIZED VIEW mart.funnel AS
WITH entered AS (
    SELECT pipeline_id, status_id AS status, lead_id FROM commerce.leads_in_scope
    UNION
    SELECT l.pipeline_id, sc.status_after AS status, sc.lead_id
      FROM stg.stage_changes sc
      JOIN commerce.leads_in_scope l ON l.lead_id = sc.lead_id
     WHERE sc.status_after IS NOT NULL
),
ever AS (
    SELECT pipeline_id, status, count(DISTINCT lead_id) AS ever_entered
      FROM entered GROUP BY pipeline_id, status
),
cur AS (
    SELECT pipeline_id, status_id AS status, count(*) AS current_count
      FROM commerce.leads_in_scope GROUP BY pipeline_id, status_id
)
SELECT s.pipeline_id,
       p.name AS pipeline_name,
       s.status_id,
       s.name AS status_name,
       s.sort,
       s.is_won,
       s.is_lost,
       COALESCE(c.current_count, 0) AS current_count,
       COALESCE(e.ever_entered, 0)  AS ever_entered
  FROM stg.statuses s
  JOIN stg.pipelines p ON p.pipeline_id = s.pipeline_id
  LEFT JOIN cur  c ON c.pipeline_id = s.pipeline_id AND c.status = s.status_id
  LEFT JOIN ever e ON e.pipeline_id = s.pipeline_id AND e.status = s.status_id;
CREATE UNIQUE INDEX IF NOT EXISTS mart_funnel_pk ON mart.funnel (pipeline_id, status_id);

-- ── Метрики менеджеров ──────────────────────────────────────────────────────
DROP MATERIALIZED VIEW IF EXISTS mart.manager_stats CASCADE;
CREATE MATERIALIZED VIEW mart.manager_stats AS
WITH won AS (
    SELECT responsible_user_id AS uid, count(*) AS c, COALESCE(sum(price), 0) AS rev
      FROM commerce.leads_in_scope WHERE is_won GROUP BY 1
),
lost AS (
    SELECT responsible_user_id AS uid, count(*) AS c
      FROM commerce.leads_in_scope WHERE is_lost GROUP BY 1
),
inwork AS (
    SELECT responsible_user_id AS uid, count(*) AS c
      FROM commerce.leads_in_scope WHERE NOT is_closed GROUP BY 1
),
tsk AS (
    SELECT responsible_user_id AS uid, count(*) AS c
      FROM stg.tasks WHERE is_overdue GROUP BY 1
)
SELECT u.user_id,
       u.name,
       COALESCE(inwork.c, 0) AS deals_in_work,
       COALESCE(won.c, 0)    AS deals_won,
       COALESCE(lost.c, 0)   AS deals_lost,
       COALESCE(won.rev, 0)  AS revenue_won,
       COALESCE(tsk.c, 0)    AS overdue_tasks
  FROM stg.users u
  LEFT JOIN won    ON won.uid    = u.user_id
  LEFT JOIN lost   ON lost.uid   = u.user_id
  LEFT JOIN inwork ON inwork.uid = u.user_id
  LEFT JOIN tsk    ON tsk.uid    = u.user_id;
CREATE UNIQUE INDEX IF NOT EXISTS mart_manager_stats_pk ON mart.manager_stats (user_id);

-- ── Выигранные сделки по месяцам: средний чек и сумма ───────────────────────
-- Средний чек — ТОЛЬКО по price > 0. Выигранные сделки с нулевой ценой в школе
-- обычны (перевод, брат/сестра, служебная сделка) и в среднем чеке дают
-- систематическое занижение; их количество показывается отдельно.
DROP MATERIALIZED VIEW IF EXISTS mart.deals_overview CASCADE;
CREATE MATERIALIZED VIEW mart.deals_overview AS
SELECT date_trunc('month', closed_at AT TIME ZONE 'Asia/Almaty')::date AS month,
       count(*) FILTER (WHERE price > 0)                        AS won_deals,
       COALESCE(sum(price) FILTER (WHERE price > 0), 0)         AS total_sum,
       COALESCE(round(avg(price) FILTER (WHERE price > 0)), 0)  AS avg_check,
       count(*) FILTER (WHERE price <= 0)                       AS won_zero_price
  FROM commerce.leads_in_scope
 WHERE is_won AND closed_at IS NOT NULL
 GROUP BY 1;
CREATE UNIQUE INDEX IF NOT EXISTS mart_deals_overview_pk ON mart.deals_overview (month);

-- ── Причины отказа ──────────────────────────────────────────────────────────
DROP MATERIALIZED VIEW IF EXISTS mart.loss_reasons CASCADE;
CREATE MATERIALIZED VIEW mart.loss_reasons AS
SELECT COALESCE(NULLIF(btrim(loss_reason), ''), 'не указано') AS reason,
       count(*)                AS cnt,
       COALESCE(sum(price), 0) AS revenue_lost
  FROM commerce.leads_in_scope
 WHERE is_lost
 GROUP BY 1;
CREATE UNIQUE INDEX IF NOT EXISTS mart_loss_reasons_pk ON mart.loss_reasons (reason);

-- ── Просроченные задачи по менеджерам ───────────────────────────────────────
DROP MATERIALIZED VIEW IF EXISTS mart.overdue_tasks CASCADE;
CREATE MATERIALIZED VIEW mart.overdue_tasks AS
SELECT t.responsible_user_id AS manager_id,
       max(t.manager_name)   AS manager_name,
       count(*)              AS overdue_tasks,
       round(max(EXTRACT(EPOCH FROM (now() - t.complete_till)) / 86400.0)::numeric, 1) AS max_days_overdue,
       round(avg(EXTRACT(EPOCH FROM (now() - t.complete_till)) / 86400.0)::numeric, 1) AS avg_days_overdue
  FROM stg.tasks t
 WHERE t.is_overdue AND t.responsible_user_id IS NOT NULL
 GROUP BY t.responsible_user_id;
CREATE UNIQUE INDEX IF NOT EXISTS mart_overdue_tasks_pk ON mart.overdue_tasks (manager_id);

-- ── Трафик: измерения тег-атрибуции в длинном формате ───────────────────────
-- «Без тегов»/«(не задан)» присутствуют намеренно: Σ по строкам измерения
-- должна сходиться с общим числом сделок, иначе потерянные лиды не видны.
DROP MATERIALIZED VIEW IF EXISTS mart.traffic CASCADE;
CREATE MATERIALIZED VIEW mart.traffic AS
WITH base AS (
    SELECT 'channel' AS dim,
           COALESCE(ch.title, a.channel) AS val,
           l.is_won, l.is_closed, l.price
      FROM commerce.leads_in_scope l
      JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
      LEFT JOIN commerce.channels ch   ON ch.code   = a.channel
    UNION ALL
    SELECT 'targetolog', COALESCE(a.targetolog, '(не задан)'), l.is_won, l.is_closed, l.price
      FROM commerce.leads_in_scope l JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
    UNION ALL
    SELECT 'goal', COALESCE(a.goal, '(не задана)'), l.is_won, l.is_closed, l.price
      FROM commerce.leads_in_scope l JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
    UNION ALL
    SELECT 'creative', COALESCE(a.creative, '(без креатива)'), l.is_won, l.is_closed, l.price
      FROM commerce.leads_in_scope l JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
)
SELECT dim,
       val AS channel,
       count(*)                                          AS deals,
       count(*) FILTER (WHERE is_won)                    AS won,
       count(*) FILTER (WHERE is_closed AND NOT is_won)  AS lost,
       COALESCE(sum(price) FILTER (WHERE is_won), 0)     AS revenue,
       CASE WHEN count(*) > 0
            THEN round(100.0 * count(*) FILTER (WHERE is_won) / count(*), 2)
            ELSE 0 END                                   AS cr_pct
  FROM base
 GROUP BY dim, val;
CREATE UNIQUE INDEX IF NOT EXISTS mart_traffic_pk ON mart.traffic (dim, channel);
