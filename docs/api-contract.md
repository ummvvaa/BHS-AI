# BHS AI — API-контракт (v1.1)

Это **договор** между Человеком A (бэкенд) и Человеком B (фронтенд). Если оба его
уважают, склейка в конце тривиальна. Меняете формат ответа эндпоинта — сразу
предупреждаете напарника.

> **Приоритет:** при расхождении с `docs/decisions.md` побеждает decisions.md.
> **История:** v1.1 — ролевой дашборд (реш. 2), enum интеграций `finance`/`soniox`
> (реш. 4), маскирование PII (реш. 5), формат ошибок, источник plan-полей (реш. 1).
> Согласовано с версией напарника v1.1 (помечено ► ниже).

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
| `alerts` | все | `cold_lead` | `overdue_payment` | `contract_signing`, `license` |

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

### `GET /api/commerce/funnel?from=&to=`
```json
{ "stages": [
  { "stage": "Лид", "count": 132, "conv_pct": 100, "avg_days_in_stage": 0 },
  { "stage": "Квалификация", "count": 86, "conv_pct": 65, "avg_days_in_stage": 1.2 }
] }
```

### `GET /api/commerce/channels?from=&to=`
```json
{ "channels": [
  { "code": "meta",              "title": "Meta Ads",            "leads": 68, "contracts": 12, "conversion_pct": 17.6, "spend": 2100000, "cac": 175000, "verdict": "expensive" },
  { "code": "2gis",              "title": "2ГИС",                "leads": 24, "contracts": 6,  "conversion_pct": 25.0, "spend": 150000,  "cac": 25000,  "verdict": "effective" },
  { "code": "referral",          "title": "Сарафан",             "leads": 31, "contracts": 11, "conversion_pct": 35.5, "spend": 0,       "cac": 0,      "verdict": "free" },
  { "code": "instagram_organic", "title": "Instagram (органика)","leads": 9,  "contracts": 2,  "conversion_pct": 22.2, "spend": 0,       "cac": 0,      "verdict": "free" }
] }
```

### `GET /api/commerce/loss-reasons?from=&to=`
```json
{ "reasons": [
  { "reason": "Дорого",           "count": 18, "pct": 31 },
  { "reason": "Выбрали другую",   "count": 12, "pct": 21 },
  { "reason": "Передумали ехать", "count": 9,  "pct": 16 }
] }
```

### `GET /api/commerce/managers?from=&to=`
```json
{ "managers": [
  { "name": "Айгерім", "deals": 42, "won": 12, "conversion_pct": 28.6, "avg_response_min": 14 },
  { "name": "Дана",    "deals": 38, "won": 9,  "conversion_pct": 23.7, "avg_response_min": 31 }
] }
```

### `GET /api/commerce/response-time?from=&to=`
Скорость первого ответа на лид (из Wazzup) — прямо влияет на конверсию.
```json
{
  "avg_first_response_min": 22,
  "worst": [ { "contact": "+7702•••••05", "minutes": 240 } ],
  "by_manager": [ { "name": "Айгерім", "avg_min": 14 }, { "name": "Дана", "avg_min": 31 } ]
}
```
► Телефоны здесь маскированы для всех, кроме `owner` (решение №5).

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
