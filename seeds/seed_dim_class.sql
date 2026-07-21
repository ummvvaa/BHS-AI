-- seeds/seed_dim_class.sql — 8 классов: 8/9/10/11 × (kaz|rus) × 100 мест = 800.
-- Идемпотентно: UNIQUE (grade, stream, academic_year) → ON CONFLICT DO NOTHING.
INSERT INTO core.dim_class (grade, stream, academic_year, capacity)
SELECT g, s, '2026-2027', 100
FROM (VALUES (8),(9),(10),(11)) AS grades(g),
     (VALUES ('kaz'),('rus'))   AS streams(s)
ON CONFLICT (grade, stream, academic_year) DO NOTHING;
