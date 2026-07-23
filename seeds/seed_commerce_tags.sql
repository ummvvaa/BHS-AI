-- ============================================================================
-- СИД: тег-модель атрибуции коммерции (конфиг владельца)
-- ----------------------------------------------------------------------------
-- Подтверждено владельцем 2026-07-21 (блок 0 Промпта 01 v3). Это НЕ код —
-- разметку в amoCRM меняют быстрее, чем катят релизы: правится этим сидом или
-- админкой, без деплоя.
--
-- Идемпотентно: ON CONFLICT DO UPDATE (сид можно гонять поверх живой базы).
-- ============================================================================

-- ── Скоуп воронок: аналитика школы считается только по ним ──────────────────
-- В аккаунте 27 воронок, остальные — другие продукты (Зарубежные Лагеря,
-- BHS Sport, Вакансия МОП…). Пустая таблица = скоуп не задан, идут все воронки.
INSERT INTO commerce.pipeline_scope (pipeline_id, title, note) VALUES
    (10838130, 'Отдел продаж', 'основная воронка школы'),
    (11031482, 'ДОД',          'день открытых дверей'),
    (11076614, 'ДОД 11.07',    'день открытых дверей'),
    (11097630, 'ДОД 21.07',    'день открытых дверей'),
    (11089514, 'ОП Анелия',    'отдельный отдел продаж')
ON CONFLICT (pipeline_id) DO UPDATE
    SET title = EXCLUDED.title, note = EXCLUDED.note, enabled = true;

-- ── Инстаграм-страницы: чей расход считается школьным ──────────────────────
-- В кабинете «Beta School Zhanat New» школа и лагерь крутятся вместе и
-- различаются только страницей (разведка 2026-07-21: 313 объявлений школы
-- против 19 лагерных). Незнакомая страница школьной НЕ считается.
INSERT INTO commerce.instagram_accounts (instagram_user_id, username, is_school, note) VALUES
    ('17841403116586828', 'bhs.edu.kz',        true,  'школа'),
    ('17841400285878025', 'bakhnur_ziyabekov', false, 'лагерь')
ON CONFLICT (instagram_user_id) DO UPDATE
    SET username = EXCLUDED.username, is_school = EXCLUDED.is_school, note = EXCLUDED.note;

-- ── Каналы: 7 боевых + «Без тегов», чтобы Σ по каналам сходилась с итогом ───
INSERT INTO commerce.channels (code, title, is_paid, sort) VALUES
    ('target_whatsapp', 'Таргет / WhatsApp',   true,  10),
    ('target_landing',  'Таргет / Лендинг',    true,  20),
    ('insta_bio',       'Instagram (био)',     false, 30),
    ('2gis',            '2ГИС',                false, 40),
    ('referral',        'Сарафан',             false, 50),
    -- Один канал: тег `direct` ставится не на все платные сделки, поэтому
    -- «нет тега → органика» неверно и занижало бы CAC. Здесь и таргет, и органика.
    ('direct',          'Инстаграм',           true,  60),
    ('tiktok',          'TikTok',              false, 65),
    ('krisha',          'Крыша',               false, 66),
    -- Рассылка по существующей базе. Отдельный канал, но НЕ перебивает реальный
    -- источник: если у контакта есть сделка с настоящим каналом, лид наследует его.
    ('newsletter',      'Рассылка',            false, 70),
    -- Лид-форма Meta: человек заполняет форму, попадает в WhatsApp и только
    -- потом появляется в amoCRM с тегом линии. По факту источник — форма.
    ('leadform',        'Лид-форма',           true,  25),
    ('untagged',        'Без тегов',           false, 90)
ON CONFLICT (code) DO UPDATE
    SET title = EXCLUDED.title, is_paid = EXCLUDED.is_paid, sort = EXCLUDED.sort;

-- ── Словарь тегов ───────────────────────────────────────────────────────────
INSERT INTO commerce.tag_dict (match_op, match_value, dimension, value, priority, note, is_override) VALUES
    -- Единственное правило с is_override: у таких сделок ЕСТЬ и тег линии
    -- WhatsApp, и он обычно появляется раньше — но лид пришёл из формы.
    ('equals', 'лид-форма', 'channel', 'leadform', 5, 'лид-форма Meta; перебивает тег линии WhatsApp', true),
    -- Канал. Номер WhatsApp в имени тега — это НЕ PII клиента, а идентификатор
    -- линии трафика (решение боевой системы: такие теги выносятся как есть).
    ('equals', 'WZ (77064489431)', 'channel', 'target_whatsapp', 10, 'таргет на WhatsApp', false),
    ('equals', 'tilda',            'channel', 'target_landing',  11, 'таргет на сайт (лендинг Tilda)', false),
    ('equals', 'land',             'channel', 'target_landing',  11, 'копия тега tilda — тот же лендинг', false),
    -- Рассылка: priority намеренно высокий (= низкая важность). Если на сделке
    -- есть настоящий source-тег, first-touch и тай-брейк отдадут канал ему.
    ('prefix', 'рассылка',         'channel', 'newsletter',      90, 'рассылка по базе', false),
    ('prefix', 'Рассылка',         'channel', 'newsletter',      90, 'рассылка по базе', false),
    -- Тег `direct` = таргет на Директ. Ставится вместе с тегами таргетолога и
    -- цели, а тег линии может появиться раньше → нужен override.
    ('equals', 'direct',      'channel', 'direct',     6,  'таргет на Директ', true),
    -- «instagram» = человек написал в Директ. Без со-тега `direct` это органика.
    ('equals', 'instagram',   'channel', 'direct',     50, 'написал в Директ (таргет или органика)', false),
    ('equals', 'Дайрект BHS', 'channel', 'direct',     30, 'написали в Директ; ставится вручную', false),
    ('equals', 'WZ (77477778664)', 'channel', 'organic',         40, 'органический номер; канал уточняется organic_sub', false),

    -- Уточнение органики. Со-тега нет → сарафан (см. вью lead_attribution).
    ('equals', 'БИО инста', 'organic_sub', 'insta_bio', 10, 'ссылка в шапке профиля', false),
    -- Точное написание тега 2ГИС НЕ подтверждено (в боевом сэмпле за июнь его
    -- нет — завели в июле). Держим три вероятных написания: лишние строки
    -- безвредны, просто никогда не совпадут. Свериться на первом живом прогоне
    -- через вью commerce.unknown_tags.
    ('equals', '2гис', 'organic_sub', '2gis', 20, 'написание не подтверждено — сверить на живых данных', false),
    ('equals', '2ГИС', 'organic_sub', '2gis', 20, 'написание не подтверждено — сверить на живых данных', false),
    ('equals', '2gis', 'organic_sub', '2gis', 20, 'написание не подтверждено — сверить на живых данных', false),

    -- Таргетологи (разрез внутри платных каналов).
    ('equals', 'fb_zhanat', 'targetolog', 'Жанат', 10, '', false),
    ('equals', 'fb_lara',   'targetolog', 'Лара',  10, '', false),
    ('equals', 'fb_edyge',  'targetolog', 'Едыге', 10, '', false),
    ('equals', 'fb_nurken', 'targetolog', 'Нуркен', 20, 'встречается в старых сделках', false),

    -- Цель, на которую менеджер закрывает сделку.
    ('equals', 'Экскурсия', 'goal', 'Экскурсия', 10, 'продажа встречи в школе', false),
    -- Префикс: «ДОД21.07», «ДОД28.07», ... — семейство с датой в имени.
    -- Без prefix-правила следующий такой тег уехал бы в «креативы».
    ('prefix', 'ДОД',       'goal', 'ДОД',       10, 'день открытых дверей; дата в хвосте тега', false),
    ('prefix', 'дод',       'goal', 'ДОД',       10, 'то же строчными («дод2»)', false),

    -- Продукт: отделяет школу от лагерей там, где поле «Продукт» не заполнено
    -- (его ставят при закрытии сделки, у открытых оно пустое).
    ('equals', 'Школа',  'product', 'school', 10, 'школьный лид', false),
    ('prefix', 'Лагерь', 'product', 'camp',   10, 'лагерь — не школа, в occupancy не идёт', false),

    -- Стоп-лист: в атрибуции не участвуют И креативом не считаются.
    ('equals', 'merged', 'ignore', '', 100, 'служебный тег amoCRM при слиянии сделок', false),
    ('equals', 'вакансия',  'ignore', '', 100, 'найм, не лид школы', false),
    ('equals', '111',       'ignore', '', 100, 'мусорный тег', false),
    ('prefix', '#',         'ignore', '', 100, 'служебные хэштеги менеджеров (#застой и т.п.)', false),

    -- Легаси-source-теги боевой системы (до июля 2026). НЕ атрибутируем: их
    -- маппинг на новые 6 каналов — догадка, а MVP считает только с июля.
    -- Здесь они затем, чтобы не попасть в «креативы» на WhatsApp-канале.
    ('equals', 'Instatarget',           'ignore', '', 200, 'легаси до 07.2026', false),
    ('equals', 'Insta',                 'ignore', '', 200, 'легаси до 07.2026', false),
    ('equals', 'БМинста',               'ignore', '', 200, 'легаси до 07.2026', false),
    ('equals', 'ватсап таргет',         'ignore', '', 200, 'легаси до 07.2026', false),
    ('equals', 'таргет БМ',             'ignore', '', 200, 'легаси до 07.2026', false),
    ('prefix', 'meta_',                 'ignore', '', 200, 'легаси до 07.2026 (meta_shkola, meta_lagerAI, ...)', false),
    ('prefix', 'fb2',                   'ignore', '', 200, 'легаси до 07.2026 (числовые fb-теги)', false),
    ('prefix', 'fb3',                   'ignore', '', 200, 'легаси до 07.2026 (числовые fb-теги)', false),
    ('prefix', 'Whatsapp ',             'ignore', '', 200, 'легаси до 07.2026 (Whatsapp Лара/Жанат/Нуркен)', false),
    ('prefix', 'Лендинг ',              'ignore', '', 200, 'легаси до 07.2026 (Лендинг Жанат/Нуркен)', false),
    ('prefix', 'WZ (7777',              'ignore', '', 200, 'легаси до 07.2026 (прочие линии WhatsApp)', false),
    ('prefix', 'WZ (7700',              'ignore', '', 200, 'легаси до 07.2026 (прочие линии WhatsApp)', false),
    ('prefix', 'WZ (7778',              'ignore', '', 200, 'легаси до 07.2026 (прочие линии WhatsApp)', false),
    ('prefix', '[WA] ',                 'ignore', '', 200, 'легаси до 07.2026', false)
ON CONFLICT (match_op, match_value) DO UPDATE
    SET dimension = EXCLUDED.dimension,
        value     = EXCLUDED.value,
        priority  = EXCLUDED.priority,
        note      = EXCLUDED.note,
        is_override = EXCLUDED.is_override;

-- ── Назначение группы объявлений → канал ────────────────────────────────────
-- База разнесения расхода. Заполнены только однозначные сочетания; всё
-- остальное (например ON_AD + LEAD_GENERATION — лид-формы) остаётся
-- нераспределённым и видно отдельной строкой, а не приписывается наугад.
INSERT INTO commerce.destination_channels (destination_type, optimization_goal, channel_code, note) VALUES
    ('WHATSAPP',         '',                    'target_whatsapp', 'переписки в WhatsApp'),
    ('INSTAGRAM_DIRECT', '',                    'direct',          'таргет на переписки в Директ'),
    ('WEBSITE',          '',                    'target_landing',  'трафик на сайт'),
    -- Назначение не задано, но цель — конверсии вне Meta: это трафик на сайт.
    ('UNDEFINED',        'OFFSITE_CONVERSIONS', 'target_landing',  'конверсии на сайте'),
    ('ON_AD',            '',                    'leadform',        'лид-формы внутри Meta')
ON CONFLICT (destination_type, optimization_goal) DO UPDATE
    SET channel_code = EXCLUDED.channel_code, note = EXCLUDED.note;

-- ── Правила разнесения Meta-расхода ─────────────────────────────────────────
-- Имя кампании взято из боевых данных старой системы («BHS — ДОД Переписки WA
-- 9431» = click-to-WhatsApp). Всё, что не совпало ни с одним правилом, честно
-- показывается строкой «нераспределённый расход» — деньги не исчезают и не
-- размазываются наугад.
-- Правила по именам кампаний ВЫКЛЮЧЕНЫ: базой стало назначение группы
-- объявлений (миграция 014). По именам ловилось 49% расхода — таргетологи
-- называют кампании кто во что горазд. Таблица остаётся механизмом ручного
-- исключения: включённое правило имеет приоритет над назначением.
UPDATE commerce.spend_rules SET enabled = false
 WHERE match_value IN ('Переписки WA', 'Лендинг');

-- ── Исключения расхода: лагерные кампании со ШКОЛЬНОЙ инстаграм-страницы ────
-- Страницей их не отделить (крутятся с @bhs.edu.kz), поэтому — по имени.
INSERT INTO commerce.spend_exclusions (match_field, match_value, note) VALUES
    ('campaign_name', 'BHS лагерь', 'лагерь, а не школа'),
    ('campaign_name', 'Америка',    'лагерь США, а не школа')
ON CONFLICT (match_field, match_value) DO UPDATE
    SET enabled = true, note = EXCLUDED.note;

-- ── Поле «Источник» → канал (запасной путь для сделок без тегов) ────────────
-- Заполняется менеджером вручную. Закрывает 94 из 162 бестеговых лидов за июль.
-- «Таргет» без уточнения площадки трактуем как WhatsApp — туда идёт основной
-- поток таргетологов (то же допущение, что и в правиле по тегу таргетолога).
INSERT INTO commerce.source_field_channels (source_value, channel_code, note) VALUES
    ('Дайрект',           'direct',          'написали в Директ'),
    ('Сарафанка/Ораника', 'referral',        'сарафан/органика'),
    ('Таргет',            'target_whatsapp', 'площадка не указана — считаем WhatsApp'),
    ('Тикток',            'tiktok',          ''),
    ('Тильда',            'target_landing',  'лендинг'),
    ('Крыша',             'krisha',          'krisha.kz'),
    ('W''pp органика',    'referral',        'органическая линия WhatsApp'),
    ('2 гис',             '2gis',            '')
ON CONFLICT (source_value) DO UPDATE
    SET channel_code = EXCLUDED.channel_code, note = EXCLUDED.note;

-- ── Уборка каналов, выведенных из модели ────────────────────────────────────
-- Сид только вставляет и обновляет, поэтому отменённый канал остаётся в
-- справочнике и торчит в ответе API пустой строкой. Удаляем — но лишь если на
-- него никто не ссылается: молча снести канал с настроенными правилами нельзя.
DELETE FROM commerce.channels c
 WHERE c.code = 'direct_ads'
   AND NOT EXISTS (SELECT 1 FROM commerce.tag_dict            WHERE value = c.code)
   AND NOT EXISTS (SELECT 1 FROM commerce.destination_channels WHERE channel_code = c.code)
   AND NOT EXISTS (SELECT 1 FROM commerce.spend_rules          WHERE channel_code = c.code)
   AND NOT EXISTS (SELECT 1 FROM commerce.source_field_channels WHERE channel_code = c.code);
