-- ============================================================================
-- 010 — COMMERCE: класс и язык обучения в stg.leads (для occupancy)
-- ----------------------------------------------------------------------------
-- Менеджер заполняет класс в карточке сделки после квалификации. На живом
-- аккаунте (разведка 2026-07-21, scripts/discover_fields.py) это поля:
--   742681  select  «Класс»          → 1..12, «колледж»
--   827716  select  «Язык обучения»  → Казахский | Русский
-- Их проекция нужна, чтобы core.dim_student получил class_id, а occupancy —
-- главная метрика школы — перестал показывать нули.
--
-- Храним СЫРЫЕ значения как есть (текстом): нормализация в grade/stream —
-- задача моста в core, и она может меняться (появится «колледж» отдельным
-- классом, добавится смена). Сырое значение позволяет пересобрать связь без
-- повторной выгрузки из API.
-- ============================================================================

ALTER TABLE stg.leads ADD COLUMN IF NOT EXISTS class_raw    text NOT NULL DEFAULT '';
ALTER TABLE stg.leads ADD COLUMN IF NOT EXISTS language_raw text NOT NULL DEFAULT '';
-- «Продукт» (Школа BHS / Лагерь …): в occupancy должны попадать только те, кто
-- поступает в ШКОЛУ, иначе покупатели лагеря завысят наполненность классов.
ALTER TABLE stg.leads ADD COLUMN IF NOT EXISTS product_raw  text NOT NULL DEFAULT '';

COMMENT ON COLUMN stg.leads.class_raw IS
  'Кастомное поле amoCRM «Класс» как есть (1..12, «колледж»). Нормализация — в bridge.';
COMMENT ON COLUMN stg.leads.language_raw IS
  'Кастомное поле amoCRM «Язык обучения» (Казахский/Русский) → stream kaz/rus.';
COMMENT ON COLUMN stg.leads.product_raw IS
  'Кастомное поле amoCRM «Продукт» — отделяет школу от лагерей.';
