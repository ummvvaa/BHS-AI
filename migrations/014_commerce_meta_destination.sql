-- ============================================================================
-- 014 — COMMERCE: расход разносится по НАЗНАЧЕНИЮ группы объявлений
-- ----------------------------------------------------------------------------
-- Решение владельца (2026-07-21): креативы и сверку по UTM пока не делаем —
-- метки не сходятся. Дневной расход относим к трём каналам (WhatsApp, Лендинг,
-- Instagram Direct) по `destination_type` группы объявлений.
--
-- Почему это лучше правил по именам кампаний: назначение выбирается при
-- настройке кампании и хранится в самой Meta, а имя пишется руками и у каждого
-- таргетолога своё. Правила по именам ловили 49% расхода; назначение известно
-- у 100% групп.
--
-- Найденные на живых кабинетах сочетания (разведка 2026-07-21):
--     WHATSAPP          + CONVERSATIONS/LEAD_GENERATION  → WhatsApp
--     WEBSITE           + OFFSITE_CONVERSIONS            → Лендинг
--     UNDEFINED         + OFFSITE_CONVERSIONS            → Лендинг (конверсии на сайт)
--     INSTAGRAM_DIRECT  + CONVERSATIONS                  → Instagram Direct
--     ON_AD             + LEAD_GENERATION                → лид-формы, канал не задан
--
-- `commerce.spend_rules` (правила по именам) остаются как РУЧНОЕ ИСКЛЮЧЕНИЕ и
-- имеют приоритет над назначением: бывает, что кампания настроена одним
-- способом, а по смыслу относится к другому каналу. Но базой служит назначение.
-- ============================================================================

-- ── raw / stg: группы объявлений ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS raw.meta_adsets (
    account_id   text NOT NULL,
    adset_id     text NOT NULL,
    name         text NOT NULL DEFAULT '',
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, adset_id)
);

CREATE TABLE IF NOT EXISTS stg.meta_adsets (
    account_id         text NOT NULL,
    adset_id           text NOT NULL,
    name               text NOT NULL DEFAULT '',
    destination_type   text NOT NULL DEFAULT '',
    optimization_goal  text NOT NULL DEFAULT '',
    PRIMARY KEY (account_id, adset_id)
);
CREATE INDEX IF NOT EXISTS stg_meta_adsets_dest_idx
    ON stg.meta_adsets (destination_type, optimization_goal);

-- Дневной расход получает назначение — чтобы фильтр был одним условием.
ALTER TABLE stg.meta_creative_daily ADD COLUMN IF NOT EXISTS adset_id          text NOT NULL DEFAULT '';
ALTER TABLE stg.meta_creative_daily ADD COLUMN IF NOT EXISTS destination_type  text NOT NULL DEFAULT '';
ALTER TABLE stg.meta_creative_daily ADD COLUMN IF NOT EXISTS optimization_goal text NOT NULL DEFAULT '';

-- ── Конфиг: назначение → канал ──────────────────────────────────────────────
-- optimization_goal = '' означает «любая цель». Точное совпадение по паре
-- (назначение, цель) важнее, чем совпадение только по назначению.
CREATE TABLE IF NOT EXISTS commerce.destination_channels (
    destination_type   text NOT NULL,
    optimization_goal  text NOT NULL DEFAULT '',
    channel_code       text NOT NULL REFERENCES commerce.channels(code),
    note               text NOT NULL DEFAULT '',
    PRIMARY KEY (destination_type, optimization_goal)
);

COMMENT ON TABLE commerce.destination_channels IS
  'Назначение группы объявлений Meta → канал дашборда. Незаданное сочетание = расход не разнесён (виден отдельной строкой).';
