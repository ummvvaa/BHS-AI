-- ============================================================================
-- Migration 002 — core.fct_plan
-- Планы income/expense для план/факт на дашборде и в модуле «Финансы».
-- Решение №1 в docs/decisions.md.
-- Применяется после 001_init.sql.
-- ============================================================================

CREATE TABLE core.fct_plan (
    id           bigserial     PRIMARY KEY,
    period_month date          NOT NULL,          -- первый день месяца, к которому относится план
    metric       text          NOT NULL CHECK (metric IN ('income','expense')),
    class_id     integer       REFERENCES core.dim_class(id),  -- NULL = план по школе целиком
    amount       numeric(14,2) NOT NULL
);

-- Уникальность с учётом NULL в class_id (в Postgres NULL-ы в UNIQUE считаются
-- различными, поэтому COALESCE): один план на (месяц, метрику, класс|школа).
CREATE UNIQUE INDEX ux_fct_plan_period_metric_class
    ON core.fct_plan (period_month, metric, COALESCE(class_id, 0));

-- Пояснение по использованию:
--   kpis.income.plan  = SUM(amount) WHERE metric='income' и месяц(ы) периода.
--   kpis.expense.plan = SUM(amount) WHERE metric='expense'.
--   revenue_chart[].plan = месячный income-план / число недель периода (недельные корзины).
--   occupancy.target НЕ отсюда — это SUM(core.dim_class.capacity) = 800.
