-- ============================================================================
-- 003 — COMMERCE: снос наивного слоя сделок (Промпт 01 v3, решение блока 0 №5)
-- ----------------------------------------------------------------------------
-- Наивные commerce-таблицы из 001_init (fct_deal и спутники) писались под
-- «AmoCRM с нуля» (Промпт 01 v2). v3 переносит боевой пайплайн amoCRM+Meta,
-- где место этих таблиц занимают слои stg (типизированная перепроекция) и
-- mart (витрины). Держать два конкурирующих определения сделки в одной схеме —
-- гарантированный источник расхождений: finance/legal рано или поздно
-- присоединились бы не к той таблице.
--
-- В core остаётся ТОЛЬКО кросс-доменное: dim_date, dim_class, dim_student,
-- dim_contact, contact_external_id, dim_manager, факты финансов/сообщений/
-- транскриптов.
--
-- ВАЖНО про ссылки: core.fct_message.deal_id и core.fct_transcript.deal_id
-- ссылались на core.fct_deal(id) — это зоны финансов/юр., их ломать нельзя.
-- Переводим на lead_id (нативный id сделки в amoCRM) БЕЗ внешнего ключа:
-- сделки теперь живут в stg.leads, которая полностью перестраивается каждым
-- прогоном ETL (shadow-swap) — FK на неё был бы и некорректен, и вреден.
--
-- Идемпотентно: всё через IF EXISTS / IF NOT EXISTS.
-- ============================================================================

-- ── 1. Перевесить ссылки на lead_id (amoCRM id), сохранив данные ────────────

ALTER TABLE core.fct_message    ADD COLUMN IF NOT EXISTS lead_id bigint;
ALTER TABLE core.fct_transcript ADD COLUMN IF NOT EXISTS lead_id bigint;

COMMENT ON COLUMN core.fct_message.lead_id IS
  'id сделки в amoCRM (stg.leads.lead_id). Без FK: stg.leads пересобирается ETL.';
COMMENT ON COLUMN core.fct_transcript.lead_id IS
  'id сделки в amoCRM (stg.leads.lead_id). Без FK: stg.leads пересобирается ETL.';

-- Перенос значений: суррогатный fct_deal.id → натуральный amocrm_id.
-- Блок целиком под IF EXISTS — на чистой базе (после --reset) fct_deal уже нет.
DO $$
BEGIN
  IF to_regclass('core.fct_deal') IS NOT NULL THEN
    IF EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'core' AND table_name = 'fct_message'
                  AND column_name = 'deal_id') THEN
      UPDATE core.fct_message m
         SET lead_id = d.amocrm_id
        FROM core.fct_deal d
       WHERE d.id = m.deal_id AND m.lead_id IS NULL;
    END IF;

    IF EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'core' AND table_name = 'fct_transcript'
                  AND column_name = 'deal_id') THEN
      UPDATE core.fct_transcript t
         SET lead_id = d.amocrm_id
        FROM core.fct_deal d
       WHERE d.id = t.deal_id AND t.lead_id IS NULL;
    END IF;
  END IF;
END $$;

ALTER TABLE core.fct_message    DROP COLUMN IF EXISTS deal_id;
ALTER TABLE core.fct_transcript DROP COLUMN IF EXISTS deal_id;

CREATE INDEX IF NOT EXISTS fct_message_lead_idx    ON core.fct_message (lead_id);
CREATE INDEX IF NOT EXISTS fct_transcript_lead_idx ON core.fct_transcript (lead_id);

-- ── 2. Снести наивные commerce-таблицы core ─────────────────────────────────
-- Порядок: сначала зависимые (fct_stage_change → fct_deal), затем справочники.
-- CASCADE снимает индексы/ограничения, оставшиеся от 001_init.

DROP TABLE IF EXISTS core.fct_stage_change CASCADE;
DROP TABLE IF EXISTS core.fct_ad_spend     CASCADE;
DROP TABLE IF EXISTS core.fct_deal         CASCADE;
DROP TABLE IF EXISTS core.dim_stage        CASCADE;
DROP TABLE IF EXISTS core.dim_campaign     CASCADE;
DROP TABLE IF EXISTS core.dim_channel      CASCADE;

-- ── 3. Снести наивные raw-таблицы amoCRM/Meta ───────────────────────────────
-- Их заменяют raw.amocrm_* / raw.meta_* из 005 (JSONB + плоские id/updated_at
-- под водяные знаки). raw.wazzup_message / finance_row / soniox_transcript /
-- sync_run остаются: Wazzup заморожен до после-MVP, остальные — чужие зоны.

DROP TABLE IF EXISTS raw.amocrm_deal    CASCADE;
DROP TABLE IF EXISTS raw.amocrm_contact CASCADE;
DROP TABLE IF EXISTS raw.meta_insight   CASCADE;
