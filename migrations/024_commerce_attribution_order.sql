-- ============================================================================
-- 024 — COMMERCE: канонический порядок атрибуции (тег → источник → без тегов)
-- ----------------------------------------------------------------------------
-- Правило владельца (2026-07-23), для текущих и дальнейших прогонов:
--     сначала по ТЕГУ; если тега нет — по полю «Источник»; если и там пусто —
--     сделка без атрибуции.
--
-- «По тегу» включает и вывод по таргетологу (лид с тегом fb_* и без канального
-- тега — это WhatsApp): таргетолог — тоже тег, поэтому он должен разрешаться
-- ДО поля «Источник». Раньше поле «Источник» проверялось раньше таргетолога,
-- из-за чего у 4 сделок (тег таргетолога + заполненный «Источник») побеждал
-- источник. Теперь порядок:
--     канальный тег (органика уточняется со-тегом)
--       → тег таргетолога → WhatsApp
--         → поле «Источник»
--           → «Без тегов»
--
-- Колонки вью не меняются → CREATE OR REPLACE без DROP CASCADE: зависимые
-- объекты (school_won_leads, lead_sales_scope, mart.traffic) не трогаются.
-- ============================================================================

CREATE OR REPLACE VIEW commerce.lead_attribution AS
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
               -- 1) канальный тег (органика доуточняется со-тегом)
               WHEN c.channel_raw = 'organic'  THEN COALESCE(o.organic_channel, 'referral')
               WHEN c.channel_raw IS NOT NULL  THEN c.channel_raw
               -- 2) тег таргетолога без канального тега — это WhatsApp (тоже «по тегу»)
               WHEN t.targetolog IS NOT NULL   THEN 'target_whatsapp'
               -- 3) тегов нет — ручное поле «Источник»
               WHEN sf.channel_code IS NOT NULL THEN sf.channel_code
               -- 4) и тегов, и источника нет
               ELSE 'untagged'
           END AS channel,
           c.channel_raw,
           c.channel_tag,
           -- канал взят из поля «Источник» (ни канального тега, ни таргетолога)
           (c.channel_raw IS NULL AND t.targetolog IS NULL
            AND sf.channel_code IS NOT NULL) AS channel_from_source_field,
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

COMMENT ON VIEW commerce.lead_attribution IS
  'Атрибуция: тег (канал → таргетолог) → поле «Источник» → «Без тегов». '
  'Рассылка наследует канал контакта; лид-форма перебивает канал.';
