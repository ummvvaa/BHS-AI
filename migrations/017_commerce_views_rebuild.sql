-- ============================================================================
-- 017 — COMMERCE: пересоздание вью, снесённых каскадом в 015
-- ----------------------------------------------------------------------------
-- DROP ... CASCADE в 015 снёс не только mart.traffic (её вернула 016), но и всё,
-- что зависело от commerce.lead_attribution / lead_tags_matched:
--     commerce.school_won_leads  — источник учеников и occupancy
--     commerce.unknown_tags      — список тегов вне словаря
-- Определения не изменились, восстанавливаем как были.
--
-- Урок на будущее (записан и в 016): пересборка lead_attribution через CASCADE
-- обязана сопровождаться восстановлением ВСЕХ зависимых объектов. Проверка:
--     SELECT viewname FROM pg_views WHERE schemaname = 'commerce';
--     SELECT matviewname FROM pg_matviews WHERE schemaname = 'mart';
-- ============================================================================

CREATE OR REPLACE VIEW commerce.unknown_tags AS
SELECT lt.tag_name,
       count(*)          AS leads,
       min(l.created_at) AS first_seen,
       max(l.created_at) AS last_seen
  FROM stg.lead_tags lt
  JOIN stg.leads l ON l.lead_id = lt.lead_id
 WHERE NOT EXISTS (SELECT 1 FROM commerce.lead_tags_matched m
                    WHERE m.lead_id = lt.lead_id AND m.tag_id = lt.tag_id)
 GROUP BY lt.tag_name
 ORDER BY count(*) DESC;

-- Кто считается поступившим в школу: воронки школы + правило по «Продукту».
-- Пустой продукт засчитывается при школьном теге ИЛИ заполненном классе.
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
