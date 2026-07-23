# BHS AI — Frontend

SPA внутренней платформы управления частной школой.

## Запуск с моками

```bash
npm install
cp .env.example .env
npm run dev
```

В примере окружения уже включён `VITE_USE_MOCKS=true`: HTTP-клиент использует
JSON-моки из `src/mocks`, логин — одна из ролей `owner`, `commercial`, `finance`
или `legal`, пароль — любой непустой.

## Запуск с API

Для реального режима измените `.env`:

```dotenv
VITE_USE_MOCKS=false
# Необязательно для локальной разработки: пустое значение использует Vite proxy /api → :8099.
VITE_API_URL=
```

`VITE_API_URL` задаёт базовый URL API без завершающего `/`, например
`https://api.example.kz`. Клиент всегда обращается к `/api/*` и передаёт
cookie-сессию (`credentials: include`); удалённый API должен разрешать credentials
и настроить cookie/CORS для домена приложения.

## Проверки

```bash
npm run format:check
npm run lint
npm run typecheck
npm run build
```

## Визуальная проверка

`npm run shots` принудительно собирает production-preview с моками, входит как
`owner` и сохраняет полностраничные скриншоты всех доступных экранов в `shots/` на
ширинах 1440 и 375 px. Каталог результатов намеренно не попадает в git.

```bash
# Все экраны для всех ролей одним прогоном
npm run shots -- --roles owner,commercial,finance,legal --screens all

# Только доступные finance экраны
npm run shots -- --role finance --screens dashboard,finance

# Контрольный прогон owner
npm run shots -- --role owner --screens all
```

Доступные роли: `owner`, `commercial`, `finance`, `legal`; экраны: `dashboard`,
`commerce`, `finance`, `legal`, `settings`, `assistant` (можно указать `all`). Для
mock-preview логин равен названию роли, пароль может быть любым непустым. Недоступные
роли экраны скрипт явно пропускает. При первом запуске Playwright может потребовать
браузер:

```bash
npx playwright install chromium
```
