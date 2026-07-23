-- ============================================================================
-- 015 — COMMERCE: канал «Лид-форма» и исключение лагерного расхода по имени
-- ----------------------------------------------------------------------------
-- Уточнения владельца (2026-07-21):
--
-- 1. Лид-форма — ОТДЕЛЬНЫЙ канал. Путь лида такой: человек оставляет заявку в
--    форме Meta, попадает в WhatsApp, пишет туда — и только тогда сделка
--    появляется в amoCRM уже с тегом линии `WZ (77064489431)`. По факту это лид
--    формы, а не WhatsApp: WhatsApp здесь лишь транспорт. Поэтому тег
--    `лид-форма` должен ПЕРЕБИВАТЬ канальный тег WhatsApp.
--
--    Обычного priority для этого мало: канал выбирается first-touch'ем по
--    времени появления тега, а тег линии часто появляется раньше. Нужен признак
--    «это правило важнее времени» — колонка is_override.
--
-- 2. Расход по кампаниям «BHS лагерь» и «Америка \РУС видео» крутится со
--    ШКОЛЬНОЙ инстаграм-страницы, но относится к лагерю. Страницей их не
--    отделить — нужно исключение по имени кампании.
-- ============================================================================

-- ── Признак «правило важнее first-touch» ───────────────────────────────────
ALTER TABLE commerce.tag_dict
    ADD COLUMN IF NOT EXISTS is_override boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN commerce.tag_dict.is_override IS
  'Канал этого тега побеждает независимо от того, какой тег появился раньше.';

-- ── Исключения расхода: не школьный, хотя со школьной страницы ─────────────
CREATE TABLE IF NOT EXISTS commerce.spend_exclusions (
    id           bigserial PRIMARY KEY,
    match_field  text NOT NULL DEFAULT 'campaign_name'
                 CHECK (match_field IN ('campaign_name', 'ad_name')),
    match_value  text NOT NULL,
    enabled      boolean NOT NULL DEFAULT true,
    note         text NOT NULL DEFAULT '',
    UNIQUE (match_field, match_value)
);

COMMENT ON TABLE commerce.spend_exclusions IS
  'Кампании со школьной страницы, чей расход школьным не считается (лагеря и т.п.).';

-- ── Матчинг тегов: протаскиваем is_override ────────────────────────────────
DROP VIEW IF EXISTS commerce.lead_attribution CASCADE;
DROP VIEW IF EXISTS commerce.lead_tags_matched CASCADE;

CREATE VIEW commerce.lead_tags_matched AS
SELECT DISTINCT ON (lt.lead_id, lt.tag_id)
       lt.lead_id,
       lt.tag_id,
       lt.tag_name,
       d.dimension,
       d.value,
       d.priority,
       d.is_override,
       te.added_at
  FROM stg.lead_tags lt
  JOIN commerce.tag_dict d
    ON (d.match_op = 'equals' AND lt.tag_name = d.match_value)
    OR (d.match_op = 'prefix' AND lt.tag_name LIKE d.match_value || '%')
  LEFT JOIN stg.tag_events te
    ON te.lead_id = lt.lead_id AND te.tag_name = lt.tag_name
 ORDER BY lt.lead_id, lt.tag_id,
          (d.match_op = 'equals') DESC, d.priority, length(d.match_value) DESC;

-- ── Атрибуция: override важнее first-touch ─────────────────────────────────
CREATE VIEW commerce.lead_attribution AS
WITH channel_pick AS (
    -- Единственное отличие от прочих измерений: сначала override, и только
    -- потом время появления тега.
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
  'Тег-модель: канал (лид-форма перебивает WhatsApp, органика уточняется '
  'со-тегом, рассылка наследует канал контакта), таргетолог, цель, продукт, креатив.';
