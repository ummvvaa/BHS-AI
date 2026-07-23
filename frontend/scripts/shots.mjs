import { spawn } from 'node:child_process'
import { mkdir } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import process from 'node:process'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const rootDir = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const outputDir = resolve(rootDir, 'shots')
const npmCommand = process.platform === 'win32' ? 'npm.cmd' : 'npm'

const roles = ['owner', 'commercial', 'finance', 'legal']
const screens = {
  dashboard: { path: '/dashboard', roles },
  commerce: { path: '/commerce', roles: ['owner', 'commercial'] },
  finance: { path: '/finance', roles: ['owner', 'finance'] },
  legal: { path: '/legal', roles: ['owner', 'legal'] },
  settings: { path: '/settings', roles: ['owner'] },
  assistant: { path: '/assistant', roles: ['owner'] },
}
const navigationTitles = {
  dashboard: 'Дашборд',
  commerce: 'Коммерция',
  finance: 'Финансы',
  legal: 'Юр и безопасность',
  settings: 'Настройки',
}
const dashboardBlocks = {
  owner: [
    'Приход',
    'Дебиторка',
    'Новые лиды',
    'Конверсия',
    'Реклама',
    'Воронка поступления',
    'Выручка: план и факт',
    'Активные уведомления',
  ],
  commercial: [
    'Новые лиды',
    'Конверсия',
    'Реклама',
    'Воронка поступления',
    'Активные уведомления',
  ],
  finance: [
    'Приход',
    'Дебиторка',
    'Выручка: план и факт',
    'Активные уведомления',
  ],
  legal: ['Активные уведомления'],
}
const dashboardAlerts = {
  owner: ['Просрочка оплаты', 'Лид без ответа', 'Подписание договора'],
  commercial: ['Лид без ответа'],
  finance: ['Просрочка оплаты'],
  legal: ['Подписание договора'],
}
const viewports = [
  { name: '1440', width: 1440, height: 1100 },
  { name: '375', width: 375, height: 812 },
]

function printHelp() {
  console.log(`Usage: npm run shots -- [options]

Options:
  --roles <list>    Roles: owner, commercial, finance, legal, or all (default: owner)
  --role <role>     Alias for --roles with one role
  --screens <list>  Screens: dashboard, commerce, finance, legal, settings, assistant,
                    or all
                    (default: all)
  --help            Show this help

Examples:
  npm run shots
  npm run shots -- --roles owner,commercial,finance,legal --screens all
  npm run shots -- --role finance --screens dashboard,finance`)
}

function readOption(name) {
  const index = process.argv.indexOf(name)
  if (index === -1) return undefined
  const value = process.argv[index + 1]
  if (!value || value.startsWith('--')) {
    throw new Error(`Для ${name} нужно указать значение.`)
  }
  return value
}

function parseList(value, allowed, option, fallback) {
  if (!value) return fallback
  const values = value
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
  if (values.includes('all')) {
    if (values.length !== 1)
      throw new Error(`Значение all нельзя смешивать в ${option}.`)
    return [...allowed]
  }

  const unknown = values.filter((item) => !allowed.includes(item))
  if (unknown.length > 0 || values.length === 0) {
    throw new Error(
      `Неизвестное значение ${option}: ${unknown.join(', ') || value}`,
    )
  }

  return [...new Set(values)]
}

function run(command, args, options = {}) {
  return new Promise((resolvePromise, reject) => {
    const child = spawn(command, args, {
      cwd: rootDir,
      stdio: 'inherit',
      ...options,
    })

    child.once('error', reject)
    child.once('exit', (code, signal) => {
      if (code === 0) resolvePromise()
      else
        reject(
          new Error(
            `${command} ${args.join(' ')} завершился (${signal ?? code}).`,
          ),
        )
    })
  })
}

async function waitForPreview(url) {
  const timeoutAt = Date.now() + 20_000

  while (Date.now() < timeoutAt) {
    try {
      const response = await fetch(url)
      if (response.ok) return
    } catch {
      // Preview is still starting.
    }
    await new Promise((resolvePromise) => setTimeout(resolvePromise, 250))
  }

  throw new Error(`Preview не запустился за 20 секунд: ${url}`)
}

async function login(page, baseUrl, role) {
  await page.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
  await page.getByRole('textbox', { name: 'Логин' }).fill(role)
  await page.getByRole('textbox', { name: 'Пароль' }).fill('visual-check')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await page.waitForURL(`${baseUrl}/dashboard`)
  await page.waitForLoadState('networkidle')
  await page
    .getByRole('link', { name: 'Дашборд', exact: true })
    .waitFor({ state: 'attached' })
}

async function assertRoleNavigation(page, role) {
  for (const [screen, title] of Object.entries(navigationTitles)) {
    const expected = screens[screen].roles.includes(role) ? 1 : 0
    const actual = await page
      .getByRole('link', { name: title, exact: true })
      .count()
    if (actual !== expected) {
      throw new Error(
        `Навигация роли ${role}: ссылка «${title}» ожидалась ${expected}, получено ${actual}.`,
      )
    }
  }

  const assistantLinks = await page
    .getByRole('link', { name: 'Ассистент', exact: true })
    .count()
  const expectedAssistantLinks = role === 'owner' ? 1 : 0
  if (assistantLinks !== expectedAssistantLinks) {
    throw new Error(
      `Навигация роли ${role}: ссылка «Ассистент» ожидалась ${expectedAssistantLinks}, получено ${assistantLinks}.`,
    )
  }
}

async function assertDashboardAccess(page, role) {
  const allBlocks = dashboardBlocks.owner
  for (const title of allBlocks) {
    const expected = dashboardBlocks[role].includes(title) ? 1 : 0
    const actual = await page
      .getByRole('heading', { name: title, exact: true })
      .count()
    if (actual !== expected) {
      throw new Error(
        `Дашборд роли ${role}: блок «${title}» ожидался ${expected}, получено ${actual}.`,
      )
    }
  }

  for (const alert of dashboardAlerts.owner) {
    const expected = dashboardAlerts[role].includes(alert) ? 1 : 0
    const actual = await page.getByText(alert, { exact: true }).count()
    if (actual !== expected) {
      throw new Error(
        `Дашборд роли ${role}: уведомление «${alert}» ожидалось ${expected}, получено ${actual}.`,
      )
    }
  }
}

async function captureRole(browser, baseUrl, role, selectedScreens) {
  const context = await browser.newContext({
    viewport: { width: viewports[0].width, height: viewports[0].height },
    deviceScaleFactor: 1,
    colorScheme: 'light',
    locale: 'ru-RU',
    timezoneId: 'Asia/Almaty',
  })
  const page = await context.newPage()
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await login(page, baseUrl, role)
  await assertRoleNavigation(page, role)

  for (const screen of selectedScreens) {
    const hasAccess = screens[screen].roles.includes(role)

    for (const viewport of viewports) {
      await page.setViewportSize({
        width: viewport.width,
        height: viewport.height,
      })
      await page.goto(`${baseUrl}${screens[screen].path}`, {
        waitUntil: 'networkidle',
      })
      await page.locator('main').first().waitFor({ state: 'visible' })
      if (!hasAccess) {
        await page
          .getByRole('heading', { name: 'Нет доступа к разделу' })
          .waitFor()
      } else if (screen === 'assistant') {
        await page
          .getByRole('textbox', { name: 'Вопрос ассистенту' })
          .fill('Покажи должников в 8-х классах')
        await page.getByRole('button', { name: 'Отправить' }).click()
        await page.locator('[data-assistant-response]').waitFor()
      } else if (screen === 'dashboard') {
        await assertDashboardAccess(page, role)
      }
      await page.evaluate(() => window.scrollTo(0, 0))
      await page.mouse.move(0, 0)
      await page.screenshot({
        path: resolve(outputDir, `${role}-${screen}-${viewport.name}.png`),
        fullPage: true,
      })
      console.log(
        `Сохранён shots/${role}-${screen}-${viewport.name}.png${hasAccess ? '' : ' (нет доступа)'}`,
      )
    }
  }

  await context.close()
}

async function main() {
  if (process.argv.includes('--help')) {
    printHelp()
    return
  }

  const requestedRoles = readOption('--roles') ?? readOption('--role')
  const selectedRoles = parseList(requestedRoles, roles, '--roles', ['owner'])
  const selectedScreens = parseList(
    readOption('--screens'),
    Object.keys(screens),
    '--screens',
    Object.keys(screens),
  )
  const port = Number(process.env.SHOTS_PORT ?? 4173)

  if (!Number.isInteger(port) || port < 1 || port > 65_535) {
    throw new Error('SHOTS_PORT должен быть номером порта от 1 до 65535.')
  }

  await mkdir(outputDir, { recursive: true })
  await run(npmCommand, ['run', 'build'], {
    env: { ...process.env, VITE_USE_MOCKS: 'true' },
  })

  const preview = spawn(
    process.execPath,
    [
      resolve(rootDir, 'node_modules/vite/bin/vite.js'),
      'preview',
      '--host',
      '127.0.0.1',
      '--port',
      String(port),
      '--strictPort',
    ],
    { cwd: rootDir, stdio: 'inherit' },
  )
  const baseUrl = `http://127.0.0.1:${port}`
  let browser

  try {
    await waitForPreview(baseUrl)
    browser = await chromium.launch()
    for (const role of selectedRoles) {
      await captureRole(browser, baseUrl, role, selectedScreens)
    }
  } finally {
    await browser?.close()
    preview.kill('SIGTERM')
  }
}

main().catch((error) => {
  const message = error instanceof Error ? error.message : String(error)
  console.error(`Не удалось снять скриншоты: ${message}`)
  if (/executable doesn't exist|browserType\.launch/i.test(message)) {
    console.error(
      'Установите Chromium один раз: npx playwright install chromium',
    )
  }
  process.exitCode = 1
})
