-- ============================================================================
-- 007 — COMMERCE: тег-атрибуция (словарь + каналы + разнесение расхода)
-- ----------------------------------------------------------------------------
-- Решение блока 0 №2/№3 (Промпт 01 v3): ключ атрибуции — ТЕГ amoCRM, не UTM.
-- Модель МНОГОМЕРНАЯ: на одной сделке несколько тегов, каждый про своё.
--
--   channel      канал: WZ (77064489431)→Таргет/WhatsApp, tilda→Таргет/Лендинг,
--                WZ (77477778664)→органика, Дайрект BHS→Директ
--   organic_sub  уточнение органики: «БИО инста»→био-Инста, тег 2ГИС→2ГИС,
--                со-тега нет → сарафан
--   targetolog   fb_zhanat / fb_lara / fb_edyge / fb_nurken
--   goal         цель закрытия: «Экскурсия» / «ДОД<дата>»
--   ignore       служебные и легаси-теги («Школа», «merged», ...) — в атрибуции
--                НЕ участвуют и креативом НЕ считаются
--
-- Креатив: канал WhatsApp — тег, которого НЕТ в словаре; канал Лендинг —
-- stg.leads.utm_content. Поэтому стоп-лист обязателен: без него «Школа» (41 лид
-- в боевом сэмпле) и «merged» (21) немедленно стали бы «креативами».
--
-- Матчинг тега — equals ИЛИ prefix. Prefix нужен для семейств с датой в имени
-- («ДОД21.07», «ДОД28.07», ...): при точном словаре следующий такой тег уехал бы
-- в креативы. Точное совпадение бьёт префиксное.
--
-- Словарь правится сидом/админкой БЕЗ деплоя — атрибуция в школе меняется
-- быстрее, чем выкатывается код.
-- ============================================================================

-- ── Канонический список каналов (то, что видит дашборд) ─────────────────────
-- Это НЕ воскрешение core.dim_channel: справочник принадлежит модулю commerce,
-- в core (кросс-доменный слой) ему места нет.
CREATE TABLE IF NOT EXISTS commerce.channels (
    code     text PRIMARY KEY,
    title    text    NOT NULL,
    is_paid  boolean NOT NULL DEFAULT false,   -- есть ли расход → считать CAC/ROAS
    sort     int     NOT NULL DEFAULT 100
);

-- ── Словарь тегов: тег → измерение + значение ───────────────────────────────
CREATE TABLE IF NOT EXISTS commerce.tag_dict (
    id          bigserial PRIMARY KEY,
    match_op    text NOT NULL DEFAULT 'equals' CHECK (match_op IN ('equals','prefix')),
    match_value text NOT NULL,
    dimension   text NOT NULL
                CHECK (dimension IN ('channel','organic_sub','targetolog','goal','ignore')),
    -- Значение измерения: для channel — код из commerce.channels (плюс
    -- служебное 'organic', которое доуточняется organic_sub); для organic_sub —
    -- тоже код канала; для targetolog/goal — человекочитаемое имя;
    -- для ignore — не используется.
    value       text NOT NULL DEFAULT '',
    -- Тай-брейк, когда на сделке несколько тегов одного измерения И у них нет
    -- событий добавления (fallback к first-touch). Меньше = важнее.
    priority    int  NOT NULL DEFAULT 100,
    note        text NOT NULL DEFAULT '',
    UNIQUE (match_op, match_value)
);
CREATE INDEX IF NOT EXISTS commerce_tag_dict_dim_idx ON commerce.tag_dict (dimension);

-- ── Правила разнесения Meta-расхода по каналам ──────────────────────────────
-- У аккаунт-итога Meta нет разреза «WhatsApp против лендинга», поэтому расход
-- разносится по объявлениям (stg.meta_creative_daily) правилами владельца:
-- совпадение по имени кампании или объявления → канал. Что не совпало —
-- остаётся нераспределённым и показывается отдельной строкой: инвариант
-- «Σ по каналам + нераспределённое = итог кабинета» должен сходиться ТОЧНО.
CREATE TABLE IF NOT EXISTS commerce.spend_rules (
    id            bigserial PRIMARY KEY,
    priority      int     NOT NULL DEFAULT 100,      -- меньше = раньше проверяется
    match_field   text    NOT NULL CHECK (match_field IN ('campaign_name','ad_name')),
    match_op      text    NOT NULL DEFAULT 'contains' CHECK (match_op IN ('contains','equals')),
    match_value   text    NOT NULL,
    channel_code  text    NOT NULL REFERENCES commerce.channels(code),
    enabled       boolean NOT NULL DEFAULT true,
    note          text    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS commerce_spend_rules_prio_idx ON commerce.spend_rules (priority)
    WHERE enabled;

-- ── Шаг 1: сопоставление тегов сделок со словарём ───────────────────────────
-- Одна вью на весь матчинг, чтобы equals/prefix-логика не размножалась.
-- На тег берём ЛУЧШЕЕ правило: точное совпадение важнее префиксного, затем
-- priority, затем длина шаблона (более специфичный префикс выигрывает).
CREATE OR REPLACE VIEW commerce.lead_tags_matched AS
SELECT DISTINCT ON (lt.lead_id, lt.tag_id)
       lt.lead_id,
       lt.tag_id,
       lt.tag_name,
       d.dimension,
       d.value,
       d.priority,
       te.added_at
  FROM stg.lead_tags lt
  JOIN commerce.tag_dict d
    ON (d.match_op = 'equals' AND lt.tag_name = d.match_value)
    OR (d.match_op = 'prefix' AND lt.tag_name LIKE d.match_value || '%')
  LEFT JOIN stg.tag_events te
    ON te.lead_id = lt.lead_id AND te.tag_name = lt.tag_name
 ORDER BY lt.lead_id, lt.tag_id,
          (d.match_op = 'equals') DESC, d.priority, length(d.match_value) DESC;

-- ── Шаг 2: атрибуция сделки — разрешение всех измерений ─────────────────────
-- Вью, а не материализация: правка словаря видна сразу, без прогона ETL.
-- Объём (десятки тысяч сделок) это спокойно выдерживает.
CREATE OR REPLACE VIEW commerce.lead_attribution AS
WITH
-- First-touch: побеждает тег, появившийся раньше. Событий нет (историю тегов
-- amoCRM отдаёт не всегда) → NULLS LAST и тай-брейк по priority.
channel_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS channel_raw, tag_name AS channel_tag
      FROM commerce.lead_tags_matched WHERE dimension = 'channel'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
organic_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS organic_channel
      FROM commerce.lead_tags_matched WHERE dimension = 'organic_sub'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
targetolog_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS targetolog
      FROM commerce.lead_tags_matched WHERE dimension = 'targetolog'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
goal_pick AS (
    SELECT DISTINCT ON (lead_id) lead_id, value AS goal
      FROM commerce.lead_tags_matched WHERE dimension = 'goal'
     ORDER BY lead_id, added_at NULLS LAST, priority, tag_name
),
-- Кандидат в креативы: тег, не опознанный словарём. Стоп-лист работает тем,
-- что служебные теги В словаре (dimension='ignore') и сюда не попадают.
creative_tag AS (
    SELECT DISTINCT ON (lt.lead_id) lt.lead_id, lt.tag_name AS creative_from_tag
      FROM stg.lead_tags lt
     WHERE NOT EXISTS (SELECT 1 FROM commerce.lead_tags_matched m
                        WHERE m.lead_id = lt.lead_id AND m.tag_id = lt.tag_id)
     ORDER BY lt.lead_id, lt.tag_name
)
SELECT
    l.lead_id,
    -- Органика уточняется со-тегом; со-тега нет → сарафан (это и есть его
    -- определение: пришёл на органический номер без опознанного источника).
    CASE
        WHEN c.channel_raw IS NULL     THEN 'untagged'
        WHEN c.channel_raw = 'organic' THEN COALESCE(o.organic_channel, 'referral')
        ELSE c.channel_raw
    END                                      AS channel,
    c.channel_tag,
    t.targetolog,
    g.goal,
    -- Креатив: на WhatsApp — из тега, на лендинге — из utm_content.
    CASE
        WHEN c.channel_raw = 'target_whatsapp' THEN NULLIF(cr.creative_from_tag, '')
        WHEN c.channel_raw = 'target_landing'  THEN NULLIF(btrim(l.utm_content), '')
        ELSE NULL
    END                                      AS creative
FROM stg.leads l
LEFT JOIN channel_pick     c  ON c.lead_id  = l.lead_id
LEFT JOIN organic_pick     o  ON o.lead_id  = l.lead_id
LEFT JOIN targetolog_pick  t  ON t.lead_id  = l.lead_id
LEFT JOIN goal_pick        g  ON g.lead_id  = l.lead_id
LEFT JOIN creative_tag     cr ON cr.lead_id = l.lead_id;

COMMENT ON VIEW commerce.lead_attribution IS
  'Разрешение тег-модели: канал (с уточнением органики), таргетолог, цель, креатив.';

-- ── Неопознанные теги: вход для владельца, чем пополнить словарь ────────────
-- Растущий список здесь = дрейф разметки в amoCRM (или новый креатив).
CREATE OR REPLACE VIEW commerce.unknown_tags AS
SELECT lt.tag_name,
       count(*)          AS leads,
       min(l.created_at) AS first_seen,
       max(l.created_at) AS last_seen
  FROM stg.lead_tags lt
  JOIN stg.leads l ON l.lead_id = lt.lead_id
 WHERE NOT EXISTS (SELECT 1 FROM commerce.lead_tags_matched m
                    WHERE m.lead_id = lt.lead_id AND m.tag_id = lt.tag_id)
 GROUP BY lt.tag_name
 ORDER BY count(*) DESC;
