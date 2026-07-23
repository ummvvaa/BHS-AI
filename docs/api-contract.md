# BHS AI — API-контракт (v1.5)

Это **договор** между Человеком A (бэкенд) и Человеком B (фронтенд). Если оба его
уважают, склейка в конце тривиальна. Меняете формат ответа эндпоинта — сразу
предупреждаете напарника.

> **Приоритет:** при расхождении с `docs/decisions.md` побеждает decisions.md.
> **История:** v1.1 — ролевой дашборд (реш. 2), enum интеграций `finance`/`soniox`
> (реш. 4), маскирование PII (реш. 5), формат ошибок, источник plan-полей (реш. 1).
> Согласовано с версией напарника v1.1 (помечено ► ниже).
> **v1.4 — раздел «Коммерция»** переписан по БОЕВЫМ данным (Промпт 01 v3: перенос
> пайплайна amoCRM + Meta). Изменения **аддитивные** — ни одно поле v1.1 не удалено
> и не переименовано, но **моки по коммерции надо переделать**: коды каналов другие.
>
> Что нужно знать фронтенду:
> 1. **Каналы — по тегам amoCRM, не по UTM.** Коды: `target_whatsapp`,
>    `target_landing`, `leadform`, `insta_bio`, `2gis`, `referral`, `direct`,
>    `tiktok`, `krisha`, `newsletter`, `untagged`. Коды из мока v1.1 (`meta`,
>    `instagram_organic`) **не встречаются**. Список приходит из справочника и
>    может пополняться — в enum на фронте его зашивать нельзя.
> 2. **Две базы расчёта живут в одной строке канала.** `contracts`/`revenue_cohort` —
>    когорта созданных в периоде; `deals_won_closed`/`revenue_closed` — закрытые в
>    периоде. Числа не совпадают и не должны: за июль когорта дала 20 договоров,
>    закрыто 54. Это разные вопросы бизнеса.
> 3. **Честные `null`.** `spend`, `cac`, `roas`, `avg_response_min` бывают `null` —
>    рисовать «—», не `0`. Вердикт `no_data` ≠ `free`.
> 4. **`sales_closed`** — продажи периода по дате закрытия: школа, другие продукты
>    (лагеря) и «не классифицировано» отдельными корзинами.
> 5. **`spend_invariant`** — сходимость с выпиской рекламного кабинета. Полезно
>    показать хотя бы `unallocated_usd`: его рост означает, что разнесение расхода
>    отстало от настроек кампаний.
> 6. **`/response-time` пока без источника** (`source_connected: false`): Wazzup
>    подключается вебхуком после MVP. Показывать «нет данных», а не нули.

**Примеры ответов ниже = готовые моки.** Человек B кладёт их в
`frontend/src/mocks/{name}.json` и включает `VITE_USE_MOCKS=true` — фронт работает,
не дожидаясь реальных интеграций.

**Общие правила**
- База: `/api`
- Все data-эндпоинты принимают `?from=YYYY-MM-DD&to=YYYY-MM-DD` (период фильтра).
  Дефолт — текущий месяц (по таймзоне `Asia/Almaty`). `from > to` → 422.
- Авторизация: заголовок `Authorization: Bearer <token>`.
- Валюта — тенге (`KZT`), суммы — числа без форматирования (форматирует фронт).
- Роли: `owner` видит всё; `commercial` — Коммерцию; `finance` — Финансы;
  `legal` — Юр/безопасность. Бэкенд отдаёт 403, если роль не имеет доступа к разделу.

---

## Формат ошибок ► (внесён по дефолту разработчика)

Все ошибки (401/403/404/422/500) — единая форма:
```json
{ "error": { "code": "forbidden", "message": "Недостаточно прав", "details": null } }
```
- `code` — машиночитаемый слаг: `unauthorized` (401) | `forbidden` (403) |
  `not_found` (404) | `validation_error` (422, `details` — список полей) |
  `server_error` (500) | (кастомные из модулей).
- `message` — человекочитаемо (RU).
- `details` — опционально: напр. список проблем валидации; иначе `null`.

---

## Auth

### `POST /api/auth/login`
Тело: `{ "login": "...", "password": "..." }`
```json
{ "token": "jwt...", "user": { "id": 1, "full_name": "Иван Бекұлы", "role": "owner" } }
```
Неверный логин/пароль → 401 (единое сообщение, существование логина не палим).

### `GET /api/auth/me`
```json
{ "id": 1, "full_name": "Иван Бекұлы", "role": "owner" }
```

---

## Дашборд

### `GET /api/dashboard?from=&to=`

► **Ролевой (решение №2).** Блоки приходят ТОЛЬКО тем ролям, которым разрешены;
остальные ключи в ответе отсутствуют — фронт готов к их отсутствию. Пример ниже —
максимальный (роль `owner`).

| Блок | owner | commercial | finance | legal |
|---|:-:|:-:|:-:|:-:|
| `occupancy` | ✓ | ✓ | ✓ | ✓ |
| `kpis.income`, `kpis.receivables` | ✓ | — | ✓ | — |
| `kpis.new_leads`, `kpis.conversion`, `kpis.ad_spend` | ✓ | ✓ | — | — |
| `funnel` | ✓ | ✓ | — | — |
| `revenue_chart` | ✓ | — | ✓ | — |
| `alerts` | все | `cold_lead`, `incomplete_deal` | `overdue_payment` | `contract_signing`, `license` |

► `occupancy.target` = `sum(dim_class.capacity) = 800` — это **НЕ план** (решение №1).
`occupancy` считает ядро (решение №3); `kpis`/`funnel`/`revenue_chart`/`alerts` — модули.

```json
{
  "period": { "from": "2026-07-01", "to": "2026-07-31" },
  "occupancy": {
    "enrolled": 620, "capacity": 800, "percent": 77.5, "target": 800,
    "matrix": [
      { "grade": 8,  "stream": "kaz", "enrolled": 95, "capacity": 100 },
      { "grade": 8,  "stream": "rus", "enrolled": 88, "capacity": 100 },
      { "grade": 9,  "stream": "kaz", "enrolled": 92, "capacity": 100 },
      { "grade": 9,  "stream": "rus", "enrolled": 80, "capacity": 100 },
      { "grade": 10, "stream": "kaz", "enrolled": 90, "capacity": 100 },
      { "grade": 10, "stream": "rus", "enrolled": 60, "capacity": 100 },
      { "grade": 11, "stream": "kaz", "enrolled": 60, "capacity": 100 },
      { "grade": 11, "stream": "rus", "enrolled": 55, "capacity": 100 }
    ]
  },
  "kpis": {
    "income":       { "plan": 45000000, "fact": 38200000, "currency": "KZT" },
    "receivables":  { "amount": 6400000, "families": 14 },
    "new_leads":    { "count": 132, "delta_pct": 12.5 },
    "conversion":   { "lead_to_contract_pct": 18.2 },
    "ad_spend":     { "amount": 2100000, "cac": 47000 }
  },
  "funnel": [
    { "stage": "Лид",          "count": 132, "conv_pct": 100 },
    { "stage": "Квалификация", "count": 86,  "conv_pct": 65 },
    { "stage": "Встреча",      "count": 54,  "conv_pct": 63 },
    { "stage": "Договор",      "count": 31,  "conv_pct": 57 },
    { "stage": "Оплата",       "count": 24,  "conv_pct": 77 }
  ],
  "revenue_chart": [
    { "date": "2026-07-01", "plan": 1500000, "fact": 1200000 },
    { "date": "2026-07-08", "plan": 1500000, "fact": 1650000 }
  ],
  "alerts": [
    { "type": "overdue_payment",  "severity": "high",   "title": "3 семьи с просрочкой > 7 дней", "count": 3 },
    { "type": "cold_lead",        "severity": "medium", "title": "5 лидов без ответа > 4ч",        "count": 5 },
    { "type": "contract_signing", "severity": "low",    "title": "2 договора на подписи",          "count": 2 }
  ]
}
```
> Остаток на счетах намеренно отсутствует: Kaspi без API, банк убран — единственный
> источник строй цифры 1С, а по ней пока «не знаем». Появится 1С — добавляется 6-я KPI-плашка.

---

## Коммерция  (роли: `commercial`, `owner`)

> **Проверено на боевых данных** (amoCRM `betaschoolkz`, Meta — 3 кабинета,
> июль 2026). Примеры ниже — реальные формы ответов, а не выдуманные: имена
> сотрудников и телефоны заменены, структура и типы — как в жизни.

### Каналы: коды и смысл

Атрибуция — по **тегам amoCRM** (не по UTM). Коды каналов:

| Код | Название | Платный | Откуда берётся |
|---|---|---|---|
| `target_whatsapp` | Таргет / WhatsApp | да | тег линии WhatsApp |
| `target_landing` | Таргет / Лендинг | да | теги `tilda`, `land` |
| `leadform` | Лид-форма | да | тег `лид-форма` (перебивает тег WhatsApp) |
| `insta_bio` | Instagram (био) | нет | `WZ (орг.)` + тег «БИО инста» |
| `2gis` | 2ГИС | нет | `WZ (орг.)` + тег 2ГИС |
| `referral` | Сарафан | нет | `WZ (орг.)` без уточняющего со-тега |
| `direct` | Инстаграм | да | теги `direct`, `instagram`, «Дайрект BHS» |
| `tiktok` | TikTok | нет | поле «Источник» |
| `krisha` | Крыша | нет | поле «Источник» |
| `newsletter` | Рассылка | нет | теги `рассылка*` |
| `untagged` | Без тегов | нет | источник неизвестен |

Порядок разрешения канала: тег → поле «Источник» в сделке → «есть таргетолог, но
нет канала → WhatsApp» → `untagged`. Список каналов **не фиксирован в коде** —
он приходит из справочника, фронт не должен зашивать его в enum.

### `GET /api/commerce/funnel?from=&to=`
`count` — сколько сделок **вошло** в этап за период (не сколько стоит сейчас,
это `current_count`). `conv_pct` — доля от первого непустого этапа.
> **`conv_pct` может расти к концу воронки — это не баг.** Часть сделок заводят
> сразу в середине воронки, минуя первые шаги; немонотонность корректна.
```json
{
  "stages": [
    { "stage": "Новая заявка",   "count": 1628, "conv_pct": 100.0, "avg_days_in_stage": 0.4, "current_count": 312, "is_won": false, "is_lost": false },
    { "stage": "Квалифицирован", "count": 454,  "conv_pct": 27.9,  "avg_days_in_stage": 6.2, "current_count": 88,  "is_won": false, "is_lost": false }
  ],
  "basis": "entered",
  "period": { "from": "2026-07-01", "to": "2026-07-22" }
}
```

### `GET /api/commerce/channels?from=&to=`
Самый насыщенный ответ. `channels[]` — **когорта созданных** в периоде сделок
(`basis: "created_cohort"`): только так лиды и продажи соотносятся с расходом
этого же периода.
```json
{
  "channels": [
    {
      "code": "target_whatsapp", "title": "Таргет / WhatsApp",
      "leads": 1347, "contracts": 7, "conversion_pct": 0.5,
      "spend": 2924081.9, "cac": 417725.99, "verdict": "expensive",
      "spend_usd": 6210.36, "qual": 189, "disqual": 115, "other_product": 1,
      "revenue_cohort": 1655000.0, "roas": 0.57,
      "deals_closed": 1460, "deals_won_closed": 16, "revenue_closed": 11341000.0
    }
  ],
  "basis": "created_cohort",
  "sales_closed": {
    "basis": "closed",
    "school":         { "deals": 54, "revenue": 40044000.0 },
    "other_products": { "deals": 5, "revenue": 790001.0,
                        "by_product": [ { "product": "Лагерь BHS: английский", "deals": 5, "revenue": 790001.0 } ] },
    "unclassified":   { "deals": 0, "revenue": 0 },
    "period": { "from": "2026-07-01", "to": "2026-07-22" }
  },
  "spend_invariant": {
    "total_usd": 12113.31, "total_kzt": 5706216.35,
    "allocated_usd": 12113.31, "allocated_kzt": 5706216.36,
    "unallocated_usd": 0.0, "unallocated_kzt": 0.0,
    "camp_usd": 784.84, "unclassified_usd": 0.0,
    "account_total_usd": 12898.07, "reconciliation_diff_usd": -0.08,
    "impressions": 1729455, "clicks": 46161
  },
  "fx_note": null,
  "period": { "from": "2026-07-01", "to": "2026-07-22" }
}
```

**Что важно нарисовать правильно:**

* `verdict` ∈ `free` · `effective` · `expensive` · **`no_data`**. `no_data` —
  расход неизвестен (нет курса ₸ или нет выгрузки Meta). Показывать его как
  «бесплатно» **нельзя**: это разные вещи.
* `spend`, `cac`, `roas` могут быть **`null`**. Рисовать «—», а не `0`.
* **Две базы в одной строке.** `contracts` / `revenue_cohort` — из когорты
  (сделки, созданные в периоде). `deals_won_closed` / `revenue_closed` — из
  закрытых в периоде. Числа НЕ совпадают и совпадать не должны: за июль когорта
  дала 20 договоров, а закрыто было 54. Это разные вопросы — «что принёс трафик
  месяца» и «сколько продали за месяц».
* `other_product` — сколько лидов канала купили НЕ школу (лагерь и т.п.). Их
  расход в канале остался, а продажа в школьные метрики не пошла.
* `sales_closed` — продажи периода **по дате закрытия**, разложенные на школу,
  другие продукты и «не классифицировано» (выиграно, но продукт и класс не
  заполнены). Третья корзина обязана быть видимой: каждая такая сделка — либо
  потерянный школьный договор, либо чужая продажа.
* `spend_invariant` — сходимость с выпиской рекламного кабинета:
  `allocated + unallocated = total` (школьный расход), а
  `total + camp + unclassified ≈ account_total` с точностью до округлений Meta
  (`reconciliation_diff_usd`). Растущий `unallocated_usd` = правила разнесения
  отстали от настроек кампаний.

### `GET /api/commerce/loss-reasons?from=&to=`
База — сделки, **закрытые** в периоде. Сделки другого продукта исключены.
```json
{
  "reasons": [
    { "reason": "Недозвон (больше 5 дней)", "count": 689, "pct": 20.1, "revenue_lost": 0.0 },
    { "reason": "Дорого",                   "count": 420, "pct": 12.3, "revenue_lost": 1250000.0 }
  ],
  "basis": "closed",
  "period": { "from": "2026-07-01", "to": "2026-07-22" }
}
```

### `GET /api/commerce/managers?from=&to=`
База — **когорта созданных** сделок: вклад менеджера в трафик периода, а не хвост
старых сделок, случайно закрытых в этом месяце. `won` считает только школьные продажи.
```json
{
  "managers": [
    { "name": "Менеджер А", "deals": 394, "won": 4, "conversion_pct": 1.0, "avg_response_min": null, "lost": 118, "revenue": 2900000.0 }
  ],
  "basis": "created_cohort",
  "period": { "from": "2026-07-01", "to": "2026-07-22" }
}
```
► `avg_response_min` = `null` до подключения Wazzup (см. ниже).

### `GET /api/commerce/data-quality?from=&to=`
Оплаченные школьные сделки с пустыми ОБЯЗАТЕЛЬНЫМИ полами (класс 8–11, язык
обучения, ФИО ученика). Список для **коммерческого директора**: по нему он
раздаёт поручения заполнить карточки. Список ЖИВОЙ — часовой синк убирает
исправленную сделку сам, отдельной проверки не нужно (`checked_at` = время
последнего успешного синка). Период — по дате закрытия.
```json
{
  "incomplete_won": [
    { "lead_id": 24167579, "url": "https://<subdomain>.amocrm.ru/leads/detail/24167579",
      "pipeline": "ДОД 29.06", "amount": 350000, "manager": "Балнур",
      "closed_at": "2026-06-29", "missing": ["ФИО ученика"] }
  ],
  "count": 7,
  "checked_at": "2026-07-23T12:35:39Z",
  "period": { "from": "2026-06-01", "to": "2026-07-31" }
}
```
► `missing[]` — какие поля пусты: «класс» · «язык обучения» · «ФИО ученика».
► Тот же счётчик приходит в `/dashboard` алёртом типа `incomplete_deal` (роль
`commercial`), чтобы комдир видел проблему сразу на дашборде; детали — здесь.

### `GET /api/commerce/response-time?from=&to=`
Скорость первого ответа на лид (из Wazzup). **В MVP источник не подключён:**
Wazzup заводится вебхуком после демо, поэтому ручка отдаёт форму контракта с
пустыми значениями и признаком `source_connected`. Фронт должен показать
«нет данных», а не нули.
```json
{
  "avg_first_response_min": null,
  "worst": [],
  "by_manager": [],
  "source_connected": false,
  "source_note": "Wazzup подключается вебхуком после MVP — данных пока нет",
  "period": { "from": "2026-07-01", "to": "2026-07-22" }
}
```
► Телефоны в `worst[].contact` маскированы для всех, кроме `owner` (решение №5).

---

## Финансы  (роли: `finance`, `owner`)

### `GET /api/finance/summary?from=&to=`
► `plan` берётся из `core.fct_plan` (решение №1), `fact` — из `fct_finance_entry`.
```json
{
  "income":  { "plan": 45000000, "fact": 38200000 },
  "expense": { "plan": 30000000, "fact": 28900000 },
  "profit":  9300000,
  "receivables": { "amount": 6400000, "families": 14 },
  "by_category": {
    "income":  [ { "category": "Оплата обучения", "amount": 36000000 }, { "category": "Вступ. взнос", "amount": 2200000 } ],
    "expense": [ { "category": "ФОТ", "amount": 15000000 }, { "category": "Аренда", "amount": 6000000 }, { "category": "Реклама", "amount": 2100000 } ]
  }
}
```

### `GET /api/finance/cashflow?from=&to=`
```json
{ "series": [
  { "date": "2026-07-01", "inflow": 4200000, "outflow": 3100000, "balance": 8600000 },
  { "date": "2026-07-08", "inflow": 3800000, "outflow": 2400000, "balance": 10000000 }
] }
```

### `GET /api/finance/debts`
► Дебиторка — законные данные finance: PII (`student`, `parent`) **раскрыт** для
`finance` и `owner` (кого дожимать), иначе маскируется (решение №5).
```json
{ "debts": [
  { "student": "Ученик А.", "parent": "+77021234505", "amount": 380000, "days_overdue": 12, "reminder_status": "sent" },
  { "student": "Ученик В.", "parent": "+77017654344", "amount": 760000, "days_overdue": 3,  "reminder_status": "pending" }
] }
```

### `GET /api/finance/profitability?from=&to=`
```json
{ "classes": [
  { "grade": 8,  "stream": "kaz", "revenue": 4200000, "allocated_cost": 3100000, "margin": 1100000,  "margin_pct": 26.2 },
  { "grade": 11, "stream": "rus", "revenue": 1900000, "allocated_cost": 2400000, "margin": -500000,  "margin_pct": -26.3 }
] }
```
> Инсайт из прототипа: 11 «Рус» в минусе из-за недобора — недозаполненный класс
> не окупает расходы. Распределение затрат по классам (`fct_finance_entry.class_id`)
> для MVP приблизительное; выручка по классу считается точно (оплаты → ученик → класс).

---

## Юр и безопасность  (роли: `legal`, `owner`) — Этап 3, каркас

### `GET /api/legal/contracts`
```json
{ "contracts": [ { "student": "Ученик А.", "status": "signed", "valid_until": "2027-06-30", "auto_renew": true } ] }
```

### `GET /api/legal/licenses`
```json
{ "licenses": [
  { "title": "Санпид", "valid_until": "2026-08-03", "days_left": 14, "status": "expiring" },
  { "title": "Образовательная", "valid_until": "2028-01-01", "days_left": 530, "status": "ok" }
] }
```

### `GET /api/legal/consents`
```json
{ "summary": { "pdn_pct": 92, "photo_video_pct": 74 } }
```

---

## Настройки  (роль: `owner`)

### `GET /api/settings/integrations`
► Канон источников `amocrm, wazzup, meta, finance, soniox` (решение №4; `1c`→`finance`,
добавлен `soniox`). Статус выводится из `raw.sync_run`: был запуск → `connected` +
`last_sync`, иначе `not_configured` + `null`. Фронт сам подписывает `finance` как
«Финансы (Excel/1С)».
```json
{ "integrations": [
  { "source": "amocrm",  "status": "connected",      "last_sync": "2026-07-20T09:00:00Z" },
  { "source": "wazzup",  "status": "connected",      "last_sync": "2026-07-20T09:00:00Z" },
  { "source": "meta",    "status": "connected",      "last_sync": "2026-07-20T06:00:00Z" },
  { "source": "finance", "status": "not_configured", "last_sync": null },
  { "source": "soniox",  "status": "not_configured", "last_sync": null }
] }
```

### `GET /api/settings/roles`
```json
{ "roles": [
  { "role": "owner",      "modules": ["dashboard","commerce","finance","legal","settings"] },
  { "role": "commercial", "modules": ["dashboard","commerce"] },
  { "role": "finance",    "modules": ["dashboard","finance"] },
  { "role": "legal",      "modules": ["dashboard","legal"] }
] }
```

---

## Синхронизация

### `GET /api/sync/status`  (роль: `owner`)
Лента запусков синхронизации (из `raw.sync_run`).
```json
{ "runs": [
  { "source": "amocrm", "status": "success", "finished_at": "2026-07-20T09:00:12Z", "rows_read": 143 },
  { "source": "meta",   "status": "error",   "finished_at": "2026-07-20T06:00:05Z", "rows_read": 0 }
] }
```

---

## ИИ-ассистент  (Этап 4, эскиз — чтобы контракт был полным)

### `POST /api/ai/ask`
Тело: `{ "question": "покажи должников в 8-х классах" }`
```json
{
  "answer": "В 8-х классах 3 семьи с задолженностью на 1 140 000 ₸.",
  "data": { "type": "table", "rows": [ /* агрегаты из core */ ] },
  "sources": ["core.fct_payment_schedule", "core.dim_student"]
}
```
> По ТЗ наружу в ИИ-сервис уходят только НЕперсональные данные. Практически:
> text-to-SQL по звёздной схеме + семантический поиск (pgvector) выполняются
> локально; в LLM передаются агрегаты/обезличенные фрагменты, не сырьё PII.
