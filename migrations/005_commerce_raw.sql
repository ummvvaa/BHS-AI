-- ============================================================================
-- 005 — COMMERCE: RAW (landing zone) для amoCRM и Meta Ads
-- ----------------------------------------------------------------------------
-- Перенос migrations/002_raw.sql + 015_meta_raw.sql + 020_tag_events.sql боевой
-- системы. Идиома raw: payload JSONB «как отдал API» + несколько плоских колонок
-- под быстрый фильтр и водяной знак. Руками не редактируется — всегда можно
-- перепроецировать в stg, не дёргая источник.
--
-- Имена: конвенция BHS — префикс источника (raw.amocrm_* / raw.meta_*), как у
-- raw.wazzup_message из 001_init.
--
-- Даты amoCRM приходят unix-секундами (BIGINT) — их и храним; приведение к
-- timestamptz делает etl.to_ts() на перепроекции в stg.
-- ============================================================================

-- ── amoCRM: факты (инкремент по updated_at) ─────────────────────────────────

-- Сделки. В amoCRM «сделка» = lead (эндпоинт /api/v4/leads).
CREATE TABLE IF NOT EXISTS raw.amocrm_leads (
    id           bigint PRIMARY KEY,
    updated_at   bigint,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS raw_amocrm_leads_updated_idx ON raw.amocrm_leads (updated_at DESC);

CREATE TABLE IF NOT EXISTS raw.amocrm_contacts (
    id           bigint PRIMARY KEY,
    updated_at   bigint,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS raw_amocrm_contacts_updated_idx ON raw.amocrm_contacts (updated_at DESC);

CREATE TABLE IF NOT EXISTS raw.amocrm_tasks (
    id           bigint PRIMARY KEY,
    updated_at   bigint,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS raw_amocrm_tasks_updated_idx ON raw.amocrm_tasks (updated_at DESC);

-- Смены статуса сделок (журнал событий, type = lead_status_changed).
-- id события в amoCRM — строка-ULID ("01ktv1wbf30ezsq7p3qmye8jpb"), НЕ число:
-- в боевой системе это чинилось миграцией 006 post-factum, здесь сразу text.
CREATE TABLE IF NOT EXISTS raw.amocrm_stage_changes (
    event_id     text PRIMARY KEY,
    lead_id      bigint,
    changed_at   bigint,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS raw_amocrm_stage_changes_lead_idx ON raw.amocrm_stage_changes (lead_id);
CREATE INDEX IF NOT EXISTS raw_amocrm_stage_changes_at_idx   ON raw.amocrm_stage_changes (changed_at DESC);

-- События добавления тега к сделке (entity_tag_added) — ОСНОВА first-touch
-- атрибуции: какой source-тег появился на сделке раньше остальных.
-- Инкремент по created_at (событие неизменяемо, updated_at у него нет).
CREATE TABLE IF NOT EXISTS raw.amocrm_tag_events (
    event_id     text PRIMARY KEY,
    lead_id      bigint,
    tag_name     text,
    added_at     bigint,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS raw_amocrm_tag_events_lead_idx ON raw.amocrm_tag_events (lead_id);
CREATE INDEX IF NOT EXISTS raw_amocrm_tag_events_at_idx   ON raw.amocrm_tag_events (added_at DESC);

-- ── amoCRM: словари (перезаливаются целиком каждый прогон) ──────────────────

CREATE TABLE IF NOT EXISTS raw.amocrm_users (
    id           bigint PRIMARY KEY,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);

-- Воронки; статусы лежат внутри payload->_embedded->statuses и раскладываются
-- в stg.amocrm_statuses на перепроекции.
CREATE TABLE IF NOT EXISTS raw.amocrm_pipelines (
    id           bigint PRIMARY KEY,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.amocrm_loss_reasons (
    id           bigint PRIMARY KEY,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now()
);

-- ── Meta Ads ────────────────────────────────────────────────────────────────

-- Итог по РЕКЛАМНОМУ КАБИНЕТУ за день (USD). Это авторитетная сумма расхода:
-- инвариант «Σ разнесённого по каналам + нераспределённое = итог кабинета»
-- проверяется от неё.
CREATE TABLE IF NOT EXISTS raw.meta_insights (
    account_id   text NOT NULL,
    day          date NOT NULL,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, day)
);
CREATE INDEX IF NOT EXISTS raw_meta_insights_day_idx ON raw.meta_insights (day DESC);

-- Разрез по объявлениям (level=ad). Нужен, чтобы разнести расход по каналам
-- (click-to-WhatsApp против лендинга) и по креативам: у аккаунт-итога такой
-- информации нет. Правила разнесения — commerce.spend_rules (008).
CREATE TABLE IF NOT EXISTS raw.meta_ad_insights (
    account_id     text NOT NULL,
    day            date NOT NULL,
    ad_id          text NOT NULL,
    ad_name        text NOT NULL DEFAULT '',
    campaign_name  text NOT NULL DEFAULT '',
    payload        jsonb       NOT NULL,
    ingested_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, day, ad_id)
);
CREATE INDEX IF NOT EXISTS raw_meta_ad_insights_day_idx ON raw.meta_ad_insights (day DESC);

-- Курс USD→KZT на дату. Нет курса на день → расход в тенге НЕ выдумывается
-- (см. слой метрик: spend_kzt/roas/cpl = NULL + fx_note).
CREATE TABLE IF NOT EXISTS raw.fx_rates (
    rate_date    date NOT NULL,
    base         text NOT NULL,                    -- 'USD'
    quote        text NOT NULL,                    -- 'KZT'
    rate         numeric(18,6) NOT NULL,
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (rate_date, base, quote)
);
