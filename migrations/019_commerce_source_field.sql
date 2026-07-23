-- ============================================================================
-- 019 — COMMERCE: единый канал «Инстаграм» + добор источника из поля сделки
-- ----------------------------------------------------------------------------
-- Два уточнения владельца (2026-07-21):
--
-- 1. ОТКАТ разделения Директа на платный и органический (миграция 018). Тег
--    `direct` ставится не на все платные сделки, поэтому «нет тега → органика»
--    оказалось неверным: часть платных лидов уезжала в бесплатный канал и
--    занижала CAC. Возвращаем ОДИН канал «Инстаграм» — лучше честное «здесь и
--    таргет, и органика», чем аккуратное на вид, но неправильное деление.
--
-- 2. У сделок вообще без тегов есть кастомное поле «Источник» (829699), которое
--    менеджер заполняет руками: оно закрывает 94 из 162 таких лидов за июль.
--    Используем его как ЗАПАСНОЙ источник канала — после тегов, но до догадки
--    по таргетологу: явно указанное менеджером значение надёжнее вывода.
--
-- Порядок разрешения канала теперь такой:
--     тег канала (override → first-touch → priority)
--       → поле «Источник»
--         → есть таргетолог, но нет канала → WhatsApp
--           → «Без тегов»
-- ============================================================================

-- ── Сырое значение поля «Источник» ──────────────────────────────────────────
ALTER TABLE stg.leads ADD COLUMN IF NOT EXISTS source_raw text NOT NULL DEFAULT '';
COMMENT ON COLUMN stg.leads.source_raw IS
  'Кастомное поле amoCRM «Источник» (829699), заполняется менеджером вручную.';

-- ── Соответствие значения поля каналу ───────────────────────────────────────
CREATE TABLE IF NOT EXISTS commerce.source_field_channels (
    source_value  text PRIMARY KEY,
    channel_code  text NOT NULL REFERENCES commerce.channels(code),
    note          text NOT NULL DEFAULT ''
);

COMMENT ON TABLE commerce.source_field_channels IS
  'Значение поля «Источник» → канал. Работает только когда теги канал не дали.';

-- ── Атрибуция с добором по полю «Источник» ──────────────────────────────────
-- Во вью добавляется колонка channel_from_source_field → CREATE OR REPLACE не
-- подходит, нужен DROP CASCADE. По правилу из миграции 016 зависимые объекты
-- (commerce.school_won_leads, mart.traffic) восстанавливаются здесь же, ниже.
DROP VIEW IF EXISTS commerce.lead_attribution CASCADE;
CREATE VIEW commerce.lead_attribution AS
WITH channel_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS channel_raw, tag_name AS channel_tag
      FROM commerce.lead_tags_matched WHERE dimension = 'channel'
     ORDER BY lead_id, is_override DESC, added_at NULLS LAST, priority, tag_name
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
resolved AS (
    SELECT l.lead_id,
           l.main_contact_id,
           l.created_at,
           CASE
               WHEN c.channel_raw = 'organic'  THEN COALESCE(o.organic_channel, 'referral')
               WHEN c.channel_raw IS NOT NULL  THEN c.channel_raw
               -- Тегов канала нет: сначала то, что менеджер указал руками…
               WHEN sf.channel_code IS NOT NULL THEN sf.channel_code
               -- …затем вывод по таргетологу (его трафик идёт в WhatsApp)…
               WHEN t.targetolog IS NOT NULL   THEN 'target_whatsapp'
               ELSE 'untagged'                  -- …иначе источник действительно неизвестен
           END AS channel,
           c.channel_raw,
           c.channel_tag,
           (c.channel_raw IS NULL AND sf.channel_code IS NOT NULL) AS channel_from_source_field,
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
      LEFT JOIN commerce.source_field_channels sf ON sf.source_value = l.source_raw
),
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
       r.channel_from_source_field,
       r.channel_tag,
       r.targetolog,
       r.goal,
       r.product_tag,
       r.creative
  FROM resolved r
  LEFT JOIN inherited i ON i.lead_id = r.lead_id;


-- ── Восстановление зависимых объектов, снесённых каскадом ──────────────────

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
