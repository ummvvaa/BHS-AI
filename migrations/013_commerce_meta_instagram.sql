-- ============================================================================
-- 013 — COMMERCE: разделение расхода Meta на школу и лагерь по инстаграм-странице
-- ----------------------------------------------------------------------------
-- В кабинете «Beta School Zhanat New» крутится и школа, и лагерь. Различаются они
-- НЕ именем кампании, а инстаграм-страницей объявления (разведка 2026-07-21):
--     17841403116586828  @bhs.edu.kz         → школа (313 объявлений)
--     17841400285878025  @bakhnur_ziyabekov  → лагерь (19 объявлений)
--
-- В ad-level insights страницы нет — её отдаёт только креатив объявления
-- (`creative{instagram_user_id}`). Поэтому появляется отдельная выгрузка
-- «объявления кабинета» и таблица соответствия ad_id → страница.
--
-- Зачем это вообще: лагерный расход, поделённый на школьные договоры, завышает
-- CAC школы. Но и выбрасывать его молча нельзя — выписка рекламного кабинета
-- перестанет сходиться с дашбордом. Поэтому лагерный расход остаётся ВИДИМОЙ
-- строкой в блоке инварианта, просто не участвует в CAC/ROAS школы.
-- ============================================================================

-- ── raw: объявления кабинета (не по дням — карточка объявления) ─────────────
CREATE TABLE IF NOT EXISTS raw.meta_ads (
    account_id   text NOT NULL,
    ad_id        text NOT NULL,
    ad_name      text NOT NULL DEFAULT '',
    payload      jsonb       NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, ad_id)
);

-- ── stg: соответствие объявление → инстаграм-страница ──────────────────────
CREATE TABLE IF NOT EXISTS stg.meta_ads (
    account_id         text NOT NULL,
    ad_id              text NOT NULL,
    ad_name            text NOT NULL DEFAULT '',
    instagram_user_id  text NOT NULL DEFAULT '',
    PRIMARY KEY (account_id, ad_id)
);
CREATE INDEX IF NOT EXISTS stg_meta_ads_ig_idx ON stg.meta_ads (instagram_user_id);

-- Дневной расход по объявлению получает страницу — чтобы фильтровать одним
-- условием, без джойна в каждом запросе слоя метрик.
ALTER TABLE stg.meta_creative_daily
    ADD COLUMN IF NOT EXISTS instagram_user_id text NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS stg_meta_creative_daily_ig_idx
    ON stg.meta_creative_daily (instagram_user_id);

-- ── Конфиг владельца: какая страница школьная ──────────────────────────────
-- Появится третья страница — добавляется строкой, без правки кода. Пока страница
-- не классифицирована, её расход считается НЕ школьным, но виден отдельно:
-- приписать чужие деньги школе хуже, чем показать «не разобрано».
CREATE TABLE IF NOT EXISTS commerce.instagram_accounts (
    instagram_user_id  text PRIMARY KEY,
    username           text    NOT NULL DEFAULT '',
    is_school          boolean NOT NULL DEFAULT false,
    note               text    NOT NULL DEFAULT ''
);

COMMENT ON TABLE commerce.instagram_accounts IS
  'Инстаграм-страницы рекламных кабинетов: какая из них школьная (для CAC/ROAS школы).';
