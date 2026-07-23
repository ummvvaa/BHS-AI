-- ============================================================================
-- 011 — COMMERCE: скоуп воронок, продукт и канал «Рассылка»
-- ----------------------------------------------------------------------------
-- Уточнения владельца после первого боевого прогона (2026-07-21):
--
-- 1. В аналитику школы идут ТОЛЬКО воронки «Отдел продаж», «ДОД», «ДОД 11.07»,
--    «ДОД 21.07», «ОП Анелия». Остальные 22 воронки аккаунта — другие продукты
--    («Зарубежные Лагеря», «BHS Sport», «Вакансия МОП»…). Без этого фильтра
--    в воронку школы попадало 2600+ чужих сделок.
-- 2. Внутри этих воронок сделка с «Продуктом» ≠ «Школа BHS» тоже не в счёт.
-- 3. `land` — копия лендинга Tilda, то есть тот же канал «Таргет / Лендинг».
-- 4. Теги рассылок — отдельный канал «Рассылка», НО: если у контакта есть другая
--    сделка с настоящим источником, лид наследует канал оттуда. Рассылка бьёт
--    по существующей базе, поэтому записывать её себе в заслугу как «источник»
--    для человека, который уже пришёл с таргета, нельзя.
--
-- ВАЖНО про область применения фильтра «Продукт». Поле заполняют ПРИ ЗАКРЫТИИ:
-- в скоупе оно заполнено у 270 сделок из 7397 (3.6%). Поэтому:
--   • фильтр ВОРОНОК применяется ко всем метрикам (лиды, каналы, воронка);
--   • фильтр ПРОДУКТА — только к ученикам/occupancy, где сделка уже выиграна.
-- Иначе воронка потеряла бы 85% лидов — все открытые сделки, у которых продукт
-- ещё физически не проставлен.
-- ============================================================================

-- ── Скоуп воронок ───────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS commerce.pipeline_scope (
    pipeline_id  bigint PRIMARY KEY,
    title        text    NOT NULL DEFAULT '',
    enabled      boolean NOT NULL DEFAULT true,
    note         text    NOT NULL DEFAULT ''
);

COMMENT ON TABLE commerce.pipeline_scope IS
  'Воронки школы. Пустая таблица = скоуп не задан → в аналитику идут ВСЕ воронки.';

-- ── Новое измерение словаря: продукт (школа против лагеря) ──────────────────
ALTER TABLE commerce.tag_dict DROP CONSTRAINT IF EXISTS tag_dict_dimension_check;
ALTER TABLE commerce.tag_dict ADD CONSTRAINT tag_dict_dimension_check
    CHECK (dimension IN ('channel','organic_sub','targetolog','goal','product','ignore'));

-- ── Атрибуция: пересборка с наследованием канала для рассылок ───────────────
-- Пересоздаём через DROP: в вью добавляются колонки (product_tag,
-- channel_inherited), а CREATE OR REPLACE менять состав колонок не умеет.
-- CASCADE снимает зависимую матвью mart.traffic — её пересоздаёт миграция 012,
-- которая идёт следом.
DROP VIEW IF EXISTS commerce.lead_attribution CASCADE;
CREATE VIEW commerce.lead_attribution AS
WITH channel_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS channel_raw, tag_name AS channel_tag
      FROM commerce.lead_tags_matched WHERE dimension = 'channel'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
organic_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS organic_channel
      FROM commerce.lead_tags_matched WHERE dimension = 'organic_sub'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
targetolog_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS targetolog
      FROM commerce.lead_tags_matched WHERE dimension = 'targetolog'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
goal_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS goal
      FROM commerce.lead_tags_matched WHERE dimension = 'goal'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
product_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS product_tag
      FROM commerce.lead_tags_matched WHERE dimension = 'product'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
creative_tag AS (
    SELECT DISTINCT ON (lt.lead_id) lt.lead_id, lt.tag_name AS creative_from_tag
      FROM stg.lead_tags lt
     WHERE NOT EXISTS (SELECT 1 FROM commerce.lead_tags_matched m
                        WHERE m.lead_id = lt.lead_id AND m.tag_id = lt.tag_id)
     ORDER BY lt.lead_id, lt.tag_name
),
-- Базовое разрешение канала (до наследования по контакту).
resolved AS (
    SELECT l.lead_id,
           l.main_contact_id,
           l.created_at,
           CASE
               WHEN c.channel_raw IS NULL     THEN 'untagged'
               WHEN c.channel_raw = 'organic' THEN COALESCE(o.organic_channel, 'referral')
               ELSE c.channel_raw
           END AS channel,
           c.channel_raw,
           c.channel_tag,
           t.targetolog,
           g.goal,
           p.product_tag,
           CASE
               WHEN c.channel_raw = 'target_whatsapp' THEN NULLIF(cr.creative_from_tag, '')
               WHEN c.channel_raw = 'target_landing'  THEN NULLIF(btrim(l.utm_content), '')
               ELSE NULL
           END AS creative
      FROM stg.leads l
      LEFT JOIN channel_pick    c  ON c.lead_id  = l.lead_id
      LEFT JOIN organic_pick    o  ON o.lead_id  = l.lead_id
      LEFT JOIN targetolog_pick t  ON t.lead_id  = l.lead_id
      LEFT JOIN goal_pick       g  ON g.lead_id  = l.lead_id
      LEFT JOIN product_pick    p  ON p.lead_id  = l.lead_id
      LEFT JOIN creative_tag    cr ON cr.lead_id = l.lead_id
),
-- Рассылка — это касание существующей базы, а не источник человека. Если у
-- контакта есть другая сделка с настоящим источником, наследуем канал оттуда
-- (берём самую раннюю такую сделку — это и есть первое касание человека).
inherited AS (
    SELECT DISTINCT ON (r.lead_id) r.lead_id, other.channel
      FROM resolved r
      JOIN resolved other
        ON other.main_contact_id = r.main_contact_id
       AND other.lead_id <> r.lead_id
     WHERE r.channel = 'newsletter'
       AND r.main_contact_id IS NOT NULL
       AND other.channel NOT IN ('newsletter', 'untagged')
     ORDER BY r.lead_id, other.created_at
)
SELECT r.lead_id,
       COALESCE(i.channel, r.channel) AS channel,
       (i.channel IS NOT NULL)        AS channel_inherited,
       r.channel_tag,
       r.targetolog,
       r.goal,
       r.product_tag,
       r.creative
  FROM resolved r
  LEFT JOIN inherited i ON i.lead_id = r.lead_id;

COMMENT ON VIEW commerce.lead_attribution IS
  'Тег-модель: канал (органика уточняется со-тегом, рассылка наследует канал '
  'контакта), таргетолог, цель, продукт, креатив.';

-- ── Сделки в скоупе школы ───────────────────────────────────────────────────
-- Все метрики коммерции читают ЭТУ вью, а не stg.leads напрямую: иначе фильтр
-- воронок пришлось бы дублировать в каждом запросе и однажды забыть.
CREATE OR REPLACE VIEW commerce.leads_in_scope AS
SELECT l.*
  FROM stg.leads l
 WHERE NOT EXISTS (SELECT 1 FROM commerce.pipeline_scope WHERE enabled)
    OR l.pipeline_id IN (SELECT pipeline_id FROM commerce.pipeline_scope WHERE enabled);

COMMENT ON VIEW commerce.leads_in_scope IS
  'Сделки школьных воронок. Скоуп не задан → отдаёт всё (чтобы пустой конфиг не обнулял отчёты).';

-- ── Кто считается поступившим в школу ───────────────────────────────────────
-- Продукт «Школа BHS» — прямое подтверждение. Пустой продукт (его ставят при
-- закрытии и иногда забывают) допускается, если есть школьный тег ИЛИ заполнен
-- класс: на живых данных у 5 из 7 таких сделок класс проставлен (8..11), и
-- выкидывать реальных учеников из главной метрики школы нельзя.
CREATE OR REPLACE VIEW commerce.school_won_leads AS
SELECT l.*
  FROM commerce.leads_in_scope l
  LEFT JOIN commerce.lead_attribution a ON a.lead_id = l.lead_id
 WHERE l.is_won
   AND (
        l.product_raw = 'Школа BHS'
     OR (l.product_raw = ''
         AND (a.product_tag = 'school' OR l.class_raw <> ''))
   );

COMMENT ON VIEW commerce.school_won_leads IS
  'Выигранные сделки школы → источник core.dim_student и occupancy.';
