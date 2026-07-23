-- ============================================================================
-- 006 — COMMERCE: STG (silver) — типизированная перепроекция raw
-- ----------------------------------------------------------------------------
-- Перенос migrations/003_stg_dims.sql + 004_stg_facts.sql + 009_stg_lead_tags.sql
-- + 010_deals_snapshot.sql + 016_meta_stg.sql + 019_stg_leads_qual.sql + 020 боевой
-- системы, собранный в один файл (в оригинале это нарастало итерациями).
--
-- Про имена: в raw — префикс источника (конвенция BHS из 001_init), в stg —
-- имена как в боевой системе (stg.leads, stg.tag_events, ...). Это сознательно:
-- слой метрик переносится дословно (1495 строк SQL), и переименование каждой
-- ссылки — чистый риск опечатки без выигрыша. Если finance заведёт свои stg-
-- таблицы, он префиксует свои.
--
-- Слой строится ПОЛНОЙ перепроекцией из raw (не инкрементом): raw — источник
-- правды, stg всегда можно пересобрать, не дёргая API.
-- ============================================================================

-- ── Словари ─────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS stg.users (
    user_id  bigint PRIMARY KEY,
    name     text    NOT NULL DEFAULT '',
    email    text    NOT NULL DEFAULT '',   -- PII сотрудника: наружу не отдаётся
    active   boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS stg.pipelines (
    pipeline_id  bigint PRIMARY KEY,
    name         text    NOT NULL DEFAULT '',
    is_main      boolean NOT NULL DEFAULT false,
    is_archive   boolean NOT NULL DEFAULT false,
    sort         int     NOT NULL DEFAULT 0
);

-- Статусы воронок. В amoCRM состояние сделки — status_id; системные 142
-- (успех) и 143 (отказ) есть во всех воронках.
CREATE TABLE IF NOT EXISTS stg.statuses (
    status_id    bigint  NOT NULL,
    pipeline_id  bigint  NOT NULL,
    name         text    NOT NULL DEFAULT '',
    sort         int     NOT NULL DEFAULT 0,
    is_won       boolean NOT NULL DEFAULT false,
    is_lost      boolean NOT NULL DEFAULT false,
    PRIMARY KEY (pipeline_id, status_id)
);
CREATE INDEX IF NOT EXISTS stg_statuses_pipeline_idx ON stg.statuses (pipeline_id, sort);

CREATE TABLE IF NOT EXISTS stg.loss_reasons (
    loss_reason_id  bigint PRIMARY KEY,
    name            text   NOT NULL DEFAULT ''
);

-- ── Факты ───────────────────────────────────────────────────────────────────

-- Центральная таблица аналитики. Пересобирается shadow-swap'ом (stg.leads_new
-- → RENAME), поэтому FK на неё из других схем не вешаем.
CREATE TABLE IF NOT EXISTS stg.leads (
    lead_id              bigint PRIMARY KEY,
    name                 text          NOT NULL DEFAULT '',
    price                numeric(18,2) NOT NULL DEFAULT 0,
    pipeline_id          bigint        NOT NULL DEFAULT 0,
    status_id            bigint        NOT NULL DEFAULT 0,
    status_name          text          NOT NULL DEFAULT '',
    responsible_user_id  bigint,
    manager_name         text          NOT NULL DEFAULT '',
    is_closed            boolean       NOT NULL DEFAULT false,  -- 142 или 143
    is_won               boolean       NOT NULL DEFAULT false,  -- 142
    is_lost              boolean       NOT NULL DEFAULT false,  -- 143
    created_at           timestamptz,
    updated_at           timestamptz,
    closed_at            timestamptz,
    loss_reason_id       bigint,
    loss_reason          text          NOT NULL DEFAULT '',
    main_contact_id      bigint,
    -- Квалификация из кастомного поля amoCRM (radiobutton): 'квал' / 'не квал',
    -- пусто = ещё не оценён. Процент по нему НЕ считаем (см. слой метрик).
    qual_status          text          NOT NULL DEFAULT '',
    -- UTM тащим как АТРИБУТЫ сделки. Ключ атрибуции — тег (решение блока 0 №2);
    -- utm_content отдельно нужен как имя креатива для канала «Таргет/Лендинг».
    utm_source           text          NOT NULL DEFAULT '',
    utm_medium           text          NOT NULL DEFAULT '',
    utm_campaign         text          NOT NULL DEFAULT '',
    utm_content          text          NOT NULL DEFAULT '',
    utm_term             text          NOT NULL DEFAULT '',
    referrer             text          NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS stg_leads_pipeline_idx ON stg.leads (pipeline_id);
CREATE INDEX IF NOT EXISTS stg_leads_status_idx   ON stg.leads (status_id);
CREATE INDEX IF NOT EXISTS stg_leads_resp_idx     ON stg.leads (responsible_user_id);
CREATE INDEX IF NOT EXISTS stg_leads_created_idx  ON stg.leads (created_at DESC);
CREATE INDEX IF NOT EXISTS stg_leads_closed_idx   ON stg.leads (closed_at DESC);

CREATE TABLE IF NOT EXISTS stg.contacts (
    contact_id           bigint PRIMARY KEY,
    name                 text NOT NULL DEFAULT '',        -- PII
    phone_e164           text NOT NULL DEFAULT '',        -- PII; сквозной ключ BHS
    responsible_user_id  bigint,
    created_at           timestamptz,
    updated_at           timestamptz
);
CREATE INDEX IF NOT EXISTS stg_contacts_created_idx ON stg.contacts (created_at DESC);
CREATE INDEX IF NOT EXISTS stg_contacts_phone_idx   ON stg.contacts (phone_e164);

-- Задачи. Просрочка = complete_till в прошлом И не завершена.
CREATE TABLE IF NOT EXISTS stg.tasks (
    task_id              bigint PRIMARY KEY,
    text                 text    NOT NULL DEFAULT '',
    entity_type          text    NOT NULL DEFAULT '',     -- leads / contacts / ...
    entity_id            bigint,
    responsible_user_id  bigint,
    manager_name         text    NOT NULL DEFAULT '',
    complete_till        timestamptz,
    is_completed         boolean NOT NULL DEFAULT false,
    is_overdue           boolean NOT NULL DEFAULT false,
    created_at           timestamptz,
    updated_at           timestamptz
);
CREATE INDEX IF NOT EXISTS stg_tasks_resp_idx ON stg.tasks (responsible_user_id);

CREATE TABLE IF NOT EXISTS stg.stage_changes (
    event_id        text PRIMARY KEY,
    lead_id         bigint NOT NULL,
    pipeline_id     bigint,
    status_before   bigint,
    status_after    bigint,
    changed_at      timestamptz,
    changed_by      bigint
);
CREATE INDEX IF NOT EXISTS stg_stage_changes_lead_idx ON stg.stage_changes (lead_id);
CREATE INDEX IF NOT EXISTS stg_stage_changes_at_idx   ON stg.stage_changes (changed_at DESC);

-- ── Теги ────────────────────────────────────────────────────────────────────

-- Текущий набор тегов сделки (проекция payload._embedded.tags).
CREATE TABLE IF NOT EXISTS stg.lead_tags (
    lead_id   bigint NOT NULL,
    tag_id    bigint NOT NULL,
    tag_name  text   NOT NULL,
    PRIMARY KEY (lead_id, tag_id)
);
CREATE INDEX IF NOT EXISTS stg_lead_tags_name_idx ON stg.lead_tags (tag_name);

-- Когда тег появился на сделке (MIN added_at по паре lead+tag) — first-touch.
CREATE TABLE IF NOT EXISTS stg.tag_events (
    lead_id   bigint NOT NULL,
    tag_name  text   NOT NULL,
    added_at  timestamptz,
    PRIMARY KEY (lead_id, tag_name)
);
CREATE INDEX IF NOT EXISTS stg_tag_events_lead_idx ON stg.tag_events (lead_id);

-- ── Снапшот открытых сделок ─────────────────────────────────────────────────
-- Один срез на дату (snapshot-only, не SCD2): ретро-правки в amoCRM не должны
-- переписывать историю бюджета/ответственного.
CREATE TABLE IF NOT EXISTS stg.deals_snapshot (
    snapshot_date        date   NOT NULL,
    lead_id              bigint NOT NULL,
    price                numeric(18,2) NOT NULL DEFAULT 0,
    pipeline_id          bigint,
    status_id            bigint,
    responsible_user_id  bigint,
    snapshot_at          timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (snapshot_date, lead_id)
);
CREATE INDEX IF NOT EXISTS stg_deals_snapshot_lead_idx ON stg.deals_snapshot (lead_id);

-- ── Meta Ads ────────────────────────────────────────────────────────────────

-- Итог по кабинету за день (USD) — авторитетная сумма расхода.
CREATE TABLE IF NOT EXISTS stg.meta_ad_daily (
    account_id   text NOT NULL,
    day          date NOT NULL,
    spend_usd    numeric(18,2) NOT NULL DEFAULT 0,
    impressions  bigint        NOT NULL DEFAULT 0,
    clicks       bigint        NOT NULL DEFAULT 0,
    reach        bigint        NOT NULL DEFAULT 0,
    link_clicks  bigint        NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, day)
);
CREATE INDEX IF NOT EXISTS stg_meta_ad_daily_day_idx ON stg.meta_ad_daily (day DESC);

-- Разрез по объявлениям — вход для разнесения расхода по каналам/креативам.
CREATE TABLE IF NOT EXISTS stg.meta_creative_daily (
    account_id     text NOT NULL,
    day            date NOT NULL,
    ad_id          text NOT NULL,
    ad_name        text NOT NULL DEFAULT '',
    campaign_name  text NOT NULL DEFAULT '',
    spend_usd      numeric(18,2) NOT NULL DEFAULT 0,
    impressions    bigint        NOT NULL DEFAULT 0,
    clicks         bigint        NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, day, ad_id)
);
CREATE INDEX IF NOT EXISTS stg_meta_creative_daily_day_idx ON stg.meta_creative_daily (day DESC);

-- Курс USD→KZT по дням. Пропуск дня закрывается carry-forward в слое метрик;
-- если курса нет вовсе — тенговые метрики NULL, а не выдуманные.
CREATE TABLE IF NOT EXISTS stg.fx_rates (
    rate_date  date PRIMARY KEY,
    usd_kzt    numeric(18,6) NOT NULL
);
