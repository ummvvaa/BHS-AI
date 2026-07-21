-- ============================================================================
-- BHS AI — Data Warehouse, schema v1 (PostgreSQL 15+)
-- ----------------------------------------------------------------------------
-- Слои:
--   raw   — landing zone. Джобы синхронизации складывают данные источников
--           «как есть» (JSONB). Руками не редактируется; всегда можно
--           перепроцессить, не дёргая источник заново.
--   core  — модельная звёздная схема. API и дашборды читают ТОЛЬКО отсюда.
--   app   — внутренности платформы: пользователи, роли, аудит.
--   legal — Этап 3 (договоры/согласия/лицензии). Пока тонкий каркас.
--
-- Ключ связывания между всеми системами: нормализованный телефон (E.164)
--   → core.dim_contact. Meta Ads не имеет данных по человеку (приватность) —
--   связывается на уровне кампании через UTM-метки на сделке.
--
-- PII несовершеннолетних и родителей (ФИО, телефоны, тексты сообщений)
--   помечен комментариями. Доступ по ролям — на уровне API (маскирование);
--   позже можно ужесточить через RLS / column grants.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS app;
CREATE SCHEMA IF NOT EXISTS legal;

-- ============================================================================
-- RAW — landing zone
-- ============================================================================

-- Каждый запуск синхронизации логируется («лог синхронизации» из ТЗ).
CREATE TABLE raw.sync_run (
    id             bigserial   PRIMARY KEY,
    source         text        NOT NULL,          -- amocrm | wazzup | meta | finance | soniox
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    status         text        NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running','success','error')),
    rows_read      integer     NOT NULL DEFAULT 0,
    error_message  text
);

-- По одной landing-таблице на источник. external_id = id записи в источнике.
CREATE TABLE raw.amocrm_deal (
    external_id  bigint      PRIMARY KEY,
    payload      jsonb       NOT NULL,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id)
);

CREATE TABLE raw.amocrm_contact (
    external_id  bigint      PRIMARY KEY,
    payload      jsonb       NOT NULL,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id)
);

CREATE TABLE raw.wazzup_message (
    external_id  text        PRIMARY KEY,         -- id сообщения Wazzup (строка)
    payload      jsonb       NOT NULL,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id)
);

CREATE TABLE raw.meta_insight (
    -- Meta отдаёт дневные строки по кампании; естественного id нет — композит.
    campaign_id  text        NOT NULL,
    date_day     date        NOT NULL,
    payload      jsonb       NOT NULL,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id),
    PRIMARY KEY (campaign_id, date_day)
);

CREATE TABLE raw.finance_row (
    -- Финансы из Excel/1С. row_hash = хэш исходной строки, чтобы дедуплицировать
    -- повторные импорты одного файла.
    row_hash     text        PRIMARY KEY,
    payload      jsonb       NOT NULL,
    source_file  text,
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id)
);

CREATE TABLE raw.soniox_transcript (
    external_id  text        PRIMARY KEY,
    payload      jsonb       NOT NULL,            -- полный транскрипт + сегменты
    loaded_at    timestamptz NOT NULL DEFAULT now(),
    sync_run_id  bigint      REFERENCES raw.sync_run(id)
);

-- ============================================================================
-- CORE — измерения (dimensions)
-- ============================================================================

CREATE TABLE core.dim_date (
    date_day      date     PRIMARY KEY,
    year          smallint NOT NULL,
    quarter       smallint NOT NULL,
    month         smallint NOT NULL,
    day           smallint NOT NULL,
    week          smallint NOT NULL,
    weekday       smallint NOT NULL,              -- 1=Пн .. 7=Вс (isodow)
    is_weekend    boolean  NOT NULL,
    academic_year text     NOT NULL               -- '2026-2027', перекат 1 сентября
);

-- Единый человек (родитель / лид). Центр разрешения сущностей.
CREATE TABLE core.dim_contact (
    id                bigserial   PRIMARY KEY,
    phone_normalized  text        UNIQUE,         -- E.164, напр. +77025481105. Ключ связывания.
    full_name         text,                       -- PII — маскировать для непривилегированных ролей
    email             text,
    first_seen_at     timestamptz NOT NULL DEFAULT now(),
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

-- Маппинг контакта на его id в каждой системе-источнике.
CREATE TABLE core.contact_external_id (
    source       text   NOT NULL,                 -- amocrm | wazzup
    external_id  text   NOT NULL,
    contact_id   bigint NOT NULL REFERENCES core.dim_contact(id),
    PRIMARY KEY (source, external_id)
);

-- Класс = «слот». 8/9/10/11 × (kaz|rus), по 100 мест — 800 всего.
CREATE TABLE core.dim_class (
    id            serial   PRIMARY KEY,
    grade         smallint NOT NULL CHECK (grade IN (8,9,10,11)),
    stream        text     NOT NULL CHECK (stream IN ('kaz','rus')),
    academic_year text     NOT NULL,
    capacity      integer  NOT NULL DEFAULT 100,
    UNIQUE (grade, stream, academic_year)
);

-- Ученик. PII здесь — под контролем доступа.
CREATE TABLE core.dim_student (
    id                bigserial   PRIMARY KEY,
    full_name         text,                       -- PII
    parent_contact_id bigint      REFERENCES core.dim_contact(id),
    class_id          integer     REFERENCES core.dim_class(id),
    academic_year     text,
    status            text        NOT NULL DEFAULT 'applicant'
                      CHECK (status IN ('applicant','enrolled','left')),
    enrolled_at       date,
    left_at           date,
    created_at        timestamptz NOT NULL DEFAULT now()
);

-- Менеджеры продаж (владельцы сделок в AmoCRM).
CREATE TABLE core.dim_manager (
    id         bigserial PRIMARY KEY,
    amocrm_id  bigint    UNIQUE,
    full_name  text      NOT NULL,
    is_active  boolean   NOT NULL DEFAULT true
);

-- Каналы привлечения. Meta / 2ГИС / сарафан / инстаграм-органика.
CREATE TABLE core.dim_channel (
    id       serial  PRIMARY KEY,
    code     text    UNIQUE NOT NULL,             -- meta | 2gis | referral | instagram_organic | other
    title    text    NOT NULL,
    is_paid  boolean NOT NULL DEFAULT false
);

-- Рекламные кампании (Meta). Связь со сделками через UTM.
CREATE TABLE core.dim_campaign (
    id           bigserial PRIMARY KEY,
    channel_id   integer   REFERENCES core.dim_channel(id),
    external_id  text,                            -- id кампании в Meta
    name         text,
    utm_source   text,
    utm_medium   text,
    utm_campaign text,
    UNIQUE (channel_id, external_id)
);

-- Этапы воронки — наполняются из воронки AmoCRM, поэтому неизвестные/
-- переименованные этапы НЕ требуют изменения схемы. sort_order = порядок воронки.
CREATE TABLE core.dim_stage (
    id          serial  PRIMARY KEY,
    amocrm_id   bigint  UNIQUE,
    name        text    NOT NULL,
    sort_order  integer NOT NULL DEFAULT 0,
    is_won      boolean NOT NULL DEFAULT false,
    is_lost     boolean NOT NULL DEFAULT false
);

-- ============================================================================
-- CORE — факты (facts)
-- ============================================================================

-- Сделки из AmoCRM. Хребет, к которому крепится всё остальное.
CREATE TABLE core.fct_deal (
    id           bigserial     PRIMARY KEY,
    amocrm_id    bigint        UNIQUE NOT NULL,
    contact_id   bigint        REFERENCES core.dim_contact(id),
    student_id   bigint        REFERENCES core.dim_student(id),
    manager_id   bigint        REFERENCES core.dim_manager(id),
    channel_id   integer       REFERENCES core.dim_channel(id),
    campaign_id  bigint        REFERENCES core.dim_campaign(id),
    stage_id     integer       REFERENCES core.dim_stage(id),
    status       text          NOT NULL DEFAULT 'open'
                 CHECK (status IN ('open','won','lost')),
    amount       numeric(14,2) DEFAULT 0,         -- сумма сделки, ₸
    loss_reason  text,                            -- тег на проигранной сделке
    created_at   timestamptz   NOT NULL,
    closed_at    timestamptz,
    updated_at   timestamptz   NOT NULL DEFAULT now()
);
CREATE INDEX ON core.fct_deal (created_at);
CREATE INDEX ON core.fct_deal (stage_id);
CREATE INDEX ON core.fct_deal (channel_id);

-- Переходы по этапам — скорость воронки и «узкие места».
CREATE TABLE core.fct_stage_change (
    id            bigserial   PRIMARY KEY,
    deal_id       bigint      NOT NULL REFERENCES core.fct_deal(id),
    from_stage_id integer     REFERENCES core.dim_stage(id),
    to_stage_id   integer     REFERENCES core.dim_stage(id),
    changed_at    timestamptz NOT NULL
);
CREATE INDEX ON core.fct_stage_change (deal_id);

-- Сообщения из Wazzup — скорость первого ответа и вовлечённость.
CREATE TABLE core.fct_message (
    id          bigserial   PRIMARY KEY,
    external_id text        UNIQUE,
    contact_id  bigint      REFERENCES core.dim_contact(id),
    deal_id     bigint      REFERENCES core.fct_deal(id),
    manager_id  bigint      REFERENCES core.dim_manager(id),
    direction   text        NOT NULL CHECK (direction IN ('in','out')),
    sent_at     timestamptz NOT NULL,
    body        text        -- PII/чувствительное: хранить, но ограничить по роли.
                            -- Можно держать в core только метаданные, а текст — в raw.
);
CREATE INDEX ON core.fct_message (contact_id, sent_at);

-- Дневной рекламный расход по кампании (Meta).
CREATE TABLE core.fct_ad_spend (
    id          bigserial     PRIMARY KEY,
    campaign_id bigint        REFERENCES core.dim_campaign(id),
    date_day    date          NOT NULL REFERENCES core.dim_date(date_day),
    spend       numeric(14,2) NOT NULL DEFAULT 0,
    impressions bigint        DEFAULT 0,
    clicks      bigint        DEFAULT 0,
    leads       integer       DEFAULT 0,
    UNIQUE (campaign_id, date_day)
);

-- Фактически полученные оплаты (из син-файла / 1С). method включает Kaspi,
-- хоть у Kaspi нет API — заносится через импорт финансов.
CREATE TABLE core.fct_payment (
    id           bigserial     PRIMARY KEY,
    student_id   bigint        REFERENCES core.dim_student(id),
    contact_id   bigint        REFERENCES core.dim_contact(id),
    paid_at      date          NOT NULL,
    amount       numeric(14,2) NOT NULL,
    method       text,                            -- kaspi_qr | kaspi_transfer | installment | cash | other
    period_label text                             -- напр. '2026-09' или '2026-2027' — за что оплата
);
CREATE INDEX ON core.fct_payment (paid_at);

-- Ожидаемые оплаты (график) — основа дебиторки. Поддерживает смешанную
-- модель (помесячно + за год вперёд).
CREATE TABLE core.fct_payment_schedule (
    id               bigserial     PRIMARY KEY,
    student_id       bigint        NOT NULL REFERENCES core.dim_student(id),
    due_date         date          NOT NULL,
    amount_due       numeric(14,2) NOT NULL,
    amount_paid      numeric(14,2) NOT NULL DEFAULT 0,
    status           text          NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','paid','overdue','partial')),
    reminder_sent_at timestamptz
);
CREATE INDEX ON core.fct_payment_schedule (due_date, status);

-- Проводки для PnL / ДДС (kірдіс/шығыс по категориям).
CREATE TABLE core.fct_finance_entry (
    id         bigserial     PRIMARY KEY,
    entry_date date          NOT NULL,
    direction  text          NOT NULL CHECK (direction IN ('income','expense')),
    category   text          NOT NULL,            -- ФОТ, аренда, реклама, ...
    amount     numeric(14,2) NOT NULL,
    class_id   integer       REFERENCES core.dim_class(id),  -- если распределяемо — P&L по классам
    note       text
);
CREATE INDEX ON core.fct_finance_entry (entry_date);

-- Транскрипты Soniox (обогащение, Этап 2+). Вектор для RAG добавляется позже
-- (см. заметки внизу).
CREATE TABLE core.fct_transcript (
    id              bigserial   PRIMARY KEY,
    external_id     text        UNIQUE,
    contact_id      bigint      REFERENCES core.dim_contact(id),
    deal_id         bigint      REFERENCES core.fct_deal(id),
    recorded_at     timestamptz,
    duration_sec    integer,
    transcript_text text
);

-- ============================================================================
-- APP — внутренности платформы
-- ============================================================================

CREATE TABLE app.app_user (
    id            bigserial   PRIMARY KEY,
    login         text        UNIQUE NOT NULL,    -- отдельные логины (без Google SSO)
    password_hash text        NOT NULL,
    full_name     text,
    role          text        NOT NULL
                  CHECK (role IN ('owner','commercial','finance','legal')),
    is_active     boolean     NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Аудит-лог — кто что делал в платформе (для MVP «на чтение»; детально — Этап 3).
CREATE TABLE app.audit_log (
    id      bigserial   PRIMARY KEY,
    user_id bigint      REFERENCES app.app_user(id),
    action  text        NOT NULL,                 -- login | view | export | ...
    entity  text,
    at      timestamptz NOT NULL DEFAULT now(),
    meta    jsonb
);

-- ============================================================================
-- LEGAL — каркас Этапа 3 (тонко; расширяется позже)
-- ============================================================================

CREATE TABLE legal.contract (
    id          bigserial PRIMARY KEY,
    student_id  bigint    REFERENCES core.dim_student(id),
    status      text      CHECK (status IN ('draft','signing','signed','terminated')),
    signed_at   date,
    valid_until date,
    auto_renew  boolean   DEFAULT false
);

CREATE TABLE legal.consent (
    id         bigserial PRIMARY KEY,
    student_id bigint    REFERENCES core.dim_student(id),
    kind       text,                              -- pdn | photo_video
    granted    boolean   DEFAULT false,
    granted_at date
);

CREATE TABLE legal.license (
    id          bigserial PRIMARY KEY,
    title       text      NOT NULL,               -- образовательная | санпид | пожарная
    number      text,
    valid_until date,
    responsible text
);

-- ============================================================================
-- ЗАМЕТКИ
-- ----------------------------------------------------------------------------
-- 1) dim_date и dim_class сидируются один раз — см. seeds/ в README.
--
-- 2) Наполненность школы (главная метрика) считается так:
--      SELECT c.grade, c.stream, count(s.id) AS enrolled, c.capacity
--      FROM core.dim_class c
--      LEFT JOIN core.dim_student s
--             ON s.class_id = c.id AND s.status = 'enrolled'
--      WHERE c.academic_year = '2026-2027'
--      GROUP BY c.id, c.grade, c.stream, c.capacity;
--
-- 3) Дебиторка = строки fct_payment_schedule, где due_date < today и не оплачено.
--
-- 4) Атрибуция Meta: связь идёт кампания→сделка через UTM. Это работает ТОЛЬКО
--    если AmoCRM пишет utm_* в лид при создании. Проверить на стороне AmoCRM.
--
-- 5) Этап 4 (ИИ / семантический поиск по перепискам и транскриптам):
--      CREATE EXTENSION IF NOT EXISTS vector;
--      ALTER TABLE core.fct_message    ADD COLUMN embedding vector(1536);
--      ALTER TABLE core.fct_transcript ADD COLUMN embedding vector(1536);
--    Поиск (RAG) делается ВНУТРИ БД; наружу в ИИ-сервис по ТЗ уходят только
--    неперсональные данные — т.е. агрегаты/обезличенные фрагменты, не сырьё PII.
-- ============================================================================
