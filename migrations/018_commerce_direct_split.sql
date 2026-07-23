-- ============================================================================
-- 018 — COMMERCE: Директ делится на платный и органический + добор по таргетологу
-- ----------------------------------------------------------------------------
-- Уточнения владельца (2026-07-21) по разбору «Без тегов»:
--
-- 1. Тег `instagram` — это «человек написал в Директ». Там и таргет, и органика,
--    различаются со-тегом `direct`: он есть → таргет на Директ (платный), нет →
--    органика. Поэтому канал «Instagram Direct» расщепляется на два: у платного
--    есть расход и CAC, у органического их быть не может.
--
-- 2. Тег `direct` — платный Директ. На таких сделках всегда есть ещё теги
--    таргетолога и цели, и тег линии может появиться раньше — поэтому правило
--    получает is_override, как у лид-формы.
--
-- 3. Сделка, у которой из значащих тегов только тег ТАРГЕТОЛОГА (`fb_nurken` и
--    подобные), — это WhatsApp. Правило обобщено: «канал не определён, но
--    таргетолог известен → трафик таргетолога, то есть WhatsApp». Обобщение
--    сознательное: если у сделки есть канальный тег, он и так победит (у
--    `fb_lara`, например, канал проставлен всегда), а без обобщения каждый новый
--    таргетолог заново уходил бы в «Без тегов».
--
-- Состав колонок вью не меняется → CREATE OR REPLACE без DROP CASCADE, и
-- зависимые объекты (mart.traffic, school_won_leads, unknown_tags) не страдают.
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
               -- Канала нет, но известен таргетолог → это его трафик, WhatsApp.
               WHEN c.channel_raw IS NULL AND t.targetolog IS NOT NULL
                                             THEN 'target_whatsapp'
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
