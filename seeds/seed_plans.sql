-- ============================================================================
-- seed_plans.sql — помесячные планы income/expense.
-- ⚠️ ЦИФРЫ НИЖЕ — ЗАГЛУШКА. Заменить на реальные планы от финансиста.
-- Учебный год 2026-2027: сентябрь 2026 — июнь 2027.
-- Планы по школе целиком (class_id = NULL). Пер-классовые планы — опционально позже.
-- ============================================================================

-- NB: NULL для class_id приведён к integer явно (NULL::integer). Без каста
-- нетипизированный NULL в UNION резолвится Postgres'ом в text → DatatypeMismatch
-- с integer-колонкой. (Правка к файлу напарника — согласовать.)
INSERT INTO core.fct_plan (period_month, metric, class_id, amount)
SELECT m::date, 'income', NULL::integer, 45000000        -- ← заменить
FROM generate_series('2026-09-01'::date, '2027-06-01'::date, interval '1 month') m
UNION ALL
SELECT m::date, 'expense', NULL::integer, 30000000       -- ← заменить
FROM generate_series('2026-09-01'::date, '2027-06-01'::date, interval '1 month') m
ON CONFLICT DO NOTHING;
