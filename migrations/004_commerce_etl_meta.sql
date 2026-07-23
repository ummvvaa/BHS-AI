-- ============================================================================
-- 004 — COMMERCE: служебный слой ETL (водяные знаки, health, безопасные касты)
-- ----------------------------------------------------------------------------
-- Перенос migrations/001_etl_meta.sql + 012_safe_casts.sql + 013_schema_migrations.sql
-- боевой системы amoCRM (см. память: amocrm-legacy-system), адаптировано под BHS.
--
-- Отличия от оригинала — сознательные:
--  1. Журнала etl.sync_runs НЕТ: в BHS лента прогонов — raw.sync_run (её читает
--     GET /api/sync/status по контракту). Дублировать журнал = два источника
--     правды о том, когда синк падал. Здесь остаются только водяные знаки.
--  2. SLA в etl.health — колонка sla_minutes на сущности, а не захардкоженный
--     список имён в теле вью: новая сущность не требует миграции.
--
-- Идемпотентно (CREATE ... IF NOT EXISTS / OR REPLACE).
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS etl;       -- служебное: водяные знаки, касты, учёт миграций
CREATE SCHEMA IF NOT EXISTS stg;       -- типизированная перепроекция raw
CREATE SCHEMA IF NOT EXISTS mart;      -- витрины (материализованные представления)
CREATE SCHEMA IF NOT EXISTS commerce;  -- owner-конфиг модуля (словарь тегов)

-- ── Учёт применённых миграций ───────────────────────────────────────────────
-- До 003 в BHS был захардкоженный список файлов в scripts/init_db.py с прямой
-- пометкой «появится 003 — заводим таблицу учёта». Появился.
-- scripts/migrate.py сам бутстрапит этот DDL, поэтому на чистой базе миграция
-- ниже — no-op.

CREATE TABLE IF NOT EXISTS etl.schema_migrations (
    filename    text PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);

-- ── Водяные знаки: докуда синхронизирована каждая сущность ──────────────────

CREATE TABLE IF NOT EXISTS etl.sync_state (
    entity             text PRIMARY KEY,
    last_watermark_ts  timestamptz,
    last_watermark_id  bigint,
    last_run_at        timestamptz NOT NULL DEFAULT now(),
    last_run_status    text        NOT NULL DEFAULT 'pending'
                       CHECK (last_run_status IN ('pending','running','success','failed','skipped')),
    rows_added         bigint      NOT NULL DEFAULT 0,
    rows_updated       bigint      NOT NULL DEFAULT 0,
    -- Порог «данные протухли» для etl.health. Часовые сущности — 90 мин,
    -- суточные словари — 26 часов (сутки + запас на дрейф расписания).
    sla_minutes        int         NOT NULL DEFAULT 90,
    error              text
);

COMMENT ON TABLE etl.sync_state IS
  'Водяной знак по сущности. Лента прогонов — raw.sync_run (контракт /api/sync/status).';

-- ── Толерантные касты: одна битая запись не роняет весь батч ────────────────
-- amoCRM отдаёт даты unix-секундами (BIGINT), 0/NULL = «нет даты» (а не 1970).
-- Строковые кастомные поля бывают пустыми или мусорными — дохлое значение
-- становится NULL, но строка грузится (dead-letter на уровне поля).

CREATE OR REPLACE FUNCTION etl.to_ts(epoch bigint) RETURNS timestamptz AS $$
BEGIN
  IF epoch IS NULL OR epoch = 0 THEN
    RETURN NULL;
  END IF;
  RETURN to_timestamp(epoch);
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION etl.to_numeric(txt text) RETURNS numeric AS $$
BEGIN
  IF txt IS NULL OR btrim(txt) = '' THEN
    RETURN NULL;
  END IF;
  RETURN txt::numeric;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

CREATE OR REPLACE FUNCTION etl.to_bigint(txt text) RETURNS bigint AS $$
BEGIN
  IF txt IS NULL OR btrim(txt) = '' THEN
    RETURN NULL;
  END IF;
  RETURN txt::bigint;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;

-- ── Health: SLA по каждой сущности (футер «Данные на ЧЧ:ММ» и мониторинг) ───

CREATE OR REPLACE VIEW etl.health AS
SELECT
    s.entity,
    s.last_run_at,
    s.last_run_status,
    s.last_watermark_ts,
    round((EXTRACT(EPOCH FROM (now() - s.last_run_at)) / 60)::numeric, 1)
        AS minutes_since_last_run,
    s.sla_minutes,
    s.rows_added,
    s.rows_updated,
    s.error,
    CASE
        WHEN s.last_run_status = 'failed'                                  THEN 'FAILED'
        WHEN now() - s.last_run_at > make_interval(mins => s.sla_minutes)  THEN 'STALE'
        ELSE 'OK'
    END AS health
FROM etl.sync_state s;

COMMENT ON VIEW etl.health IS
  'SLA-статус синхронизации. FAILED — последний прогон упал; STALE — просрочен sla_minutes.';
