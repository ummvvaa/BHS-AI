# BHS AI — платформа управления школой

Пастомная внутренняя платформа: **DWH на PostgreSQL** + дашборды (5 разделов) +
ИИ-ассистент по данным. Одна школа (Алматы), ~20 пользователей, 4 роли.
Это **не** система обучения — только коммерция, финансы, юр/безопасность, аналитика.

Данные еженочно стекаются из источников в единое хранилище; платформа их только
**читает** (в источниках ничего не меняет).

| Источник   | Что берём                        |
|------------|----------------------------------|
| AmoCRM     | сделки, продажи, атрибуция        |
| Wazzup     | переписки — скорость ответа       |
| Meta Ads   | кампании, расход                 |
| Excel / 1С | финансы (kірдіс/шығыс, ДДС, PnL)  |
| Soniox     | транскрибация звонков/голосовых    |

> **Приоритет документов:** `docs/decisions.md` → `docs/api-contract.md` → остальное.

---

## Стек

| Слой          | Выбор                                  | Статус     |
|---------------|----------------------------------------|------------|
| БД            | PostgreSQL 15+                          | ✅ решено  |
| Бэкенд        | **Python 3.12 + FastAPI + SQLAlchemy Core (sync) + psycopg3** | ✅ решено |
| Фронтенд      | React + Vite + TypeScript + Tailwind    | ✅         |
| Синхронизация | APScheduler / cron-контейнер, еженочно  | ⬜ Этап 1+  |

Без Alembic: миграции — `.sql` в `migrations/`, применяются `scripts/init_db.py`.

---

## Структура репозитория (актуально)

```
bhs-ai/
├── docker-compose.yml          # PostgreSQL для локальной разработки
├── .env.example
├── migrations/
│   ├── 001_init.sql            # схема DWH (raw/core/app/legal)
│   └── 002_fct_plan.sql        # core.fct_plan (планы, решение №1)
├── seeds/
│   ├── seed_dim_date.sql       # календарь 2024–2028
│   ├── seed_dim_class.sql      # 8/9/10/11 × kaz/rus × 100
│   └── seed_plans.sql          # планы income/expense (шаблон-заглушка)
├── docs/
│   ├── decisions.md            # реестр решений (источник правды)
│   ├── api-contract.md         # договор FE ↔ BE
│   └── frontend-spec.md        # ⚠️ заглушка — приносит Человек B
├── backend/                    # ← Человек A (данные)
│   ├── pyproject.toml
│   ├── scripts/init_db.py      # применить миграции+сиды+демо-юзеров
│   └── app/
│       ├── main.py             # FastAPI: обработчики, CORS, монтаж роутеров
│       ├── config.py           # настройки из .env
│       ├── core/               # db, security, deps, errors, schemas, sync,
│       │                       #   masking, dashboard (оболочка)
│       ├── api/                # кросс-сквозные ручки ЯДРА: auth, settings,
│       │                       #   sync, dashboard, health
│       └── modules/            # модули отделов + _template/ (конвенция)
│           └── __init__.py     # реестр модулей (MODULE_NAMES)
└── frontend/                   # ← Человек B (продукт)
```

---

## Как поднять локально

**1. База.** Вариант A — docker:
```bash
docker compose up -d db
```
Вариант B — уже есть локальный PostgreSQL 15+: создайте роль/БД `bhs`/`bhs` и укажите
их в `DATABASE_URL` (`.env`).

**2. Бэкенд:**
```bash
cd backend
cp ../.env.example ../.env        # при желании поправьте секреты
uv venv --python 3.12 && uv pip install -e .   # или: python3.12 -m venv .venv && pip install -e .
python -m scripts.init_db --reset  # схема + сиды + демо-пользователи
uvicorn app.main:app --reload
```
Проверка: `curl localhost:8000/health` → `{"status":"ok","db":true}`.

Демо-пользователи: логины `owner` / `commercial` / `finance` / `legal`,
пароль — из `SEED_PASSWORD` (`.env`, по умолчанию `bhs12345`).
```bash
curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"login":"owner","password":"bhs12345"}'
```

**3. Фронт — стартует без бэка:** `VITE_USE_MOCKS=true` → рендерит на моках из
`api-contract.md`. Человек B строит весь интерфейс, не дожидаясь интеграций.

---

## Как добавить модуль отдела (конвенция)

Ядро автоматически монтирует роутеры из реестра `backend/app/modules/__init__.py`.
Чтобы добавить, например, `commerce`:

1. Скопировать `app/modules/_template/` → `app/modules/commerce/`.
2. В `commerce/router.py`: `router = APIRouter(prefix="/commerce")`, ручки по
   `api-contract.md`, доступ через `require_role(...)`, период — `Depends(get_period)`.
3. Вся математика — в `commerce/service.py` (чистые функции `(conn, period) -> ...`),
   читающие ТОЛЬКО из схемы `core`.
4. Добавить `"commerce"` в `MODULE_NAMES` (реестр).
5. (Опц.) экспортировать `dashboard_kpis/funnel/revenue_chart/alerts` в `service.py` —
   ядро подхватит их в `/api/dashboard` вместо заглушек (см. `core/dashboard.py`).

Ядро держит `/api/settings/*`, `/api/auth/*`, `/api/sync/*`, `/api/dashboard` за собой —
отдельного модуля `settings` нет.

---

## Как делимся (2 человека)

- **Один репозиторий** с первого дня. Никакой «большой склейки» в конце.
- **Шов — FE ↔ BE.** A трогает `/backend`, B — `/frontend`. Пересечения только в общих
  файлах (схема, контракт, decisions) — предупреждаете друг друга.
- **Контракт = договор.** Меняете форму ответа — сразу говорите напарнику.
- Ветка `main` + feature-ветки; мелкие PR в `main` каждый день.

**Человек A (данные):** таблицы + миграции → интеграции (AmoCRM → Wazzup → Meta →
финансы) → еженочные джобы → эндпоинты API. Позже — бэк ИИ-ассистента.
**Человек B (продукт):** прототип → приложение с роутингом по 5 разделам →
подключение экранов к API (сначала моки) → логин и роли → фильтр по датам →
уведомления через WhatsApp (WABA). Позже — чат ассистента.

---

## Порядок работ внутри Этапа 1

**Не хватайте все 4 источника сразу.** Сначала проведите **AmoCRM насквозь**:
`источник → raw.amocrm_* → core.fct_deal/dim_* → GET /api/dashboard → экран на живых
данных`. Убедитесь, что весь шов работает целиком — и только потом добивайте
Wazzup / Meta / финансы.

---

## Статус ядра (Промпт 00)

Собрано и проверено сквозным прогоном (docker/локальный PG → init_db → uvicorn → curl):
`/health`, `/api/auth/login` + `/auth/me`, `require_role` (403 для чужой роли),
`/api/settings/{integrations,roles}`, `/api/sync/status`, `/api/dashboard` (форма по
контракту, ролевая фильтрация, occupancy считает ядро, части отделов — заглушки с
TODO-хуками). Конвенция модулей — `app/modules/_template/`.
