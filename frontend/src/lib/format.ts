const locale = 'ru-RU'

const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 0 })
const decimal = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 })
const ratio = new Intl.NumberFormat(locale, { maximumFractionDigits: 2 })
const money = new Intl.NumberFormat(locale, {
  style: 'currency',
  currency: 'KZT',
  currencyDisplay: 'narrowSymbol',
  maximumFractionDigits: 0,
})
const usd = new Intl.NumberFormat(locale, {
  style: 'currency',
  currency: 'USD',
  currencyDisplay: 'narrowSymbol',
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
})
const percent = new Intl.NumberFormat(locale, {
  style: 'percent',
  maximumFractionDigits: 1,
})
const delta = new Intl.NumberFormat(locale, {
  style: 'percent',
  maximumFractionDigits: 1,
  signDisplay: 'always',
})
const date = new Intl.DateTimeFormat(locale, {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
})
const shortDate = new Intl.DateTimeFormat(locale, {
  day: '2-digit',
  month: 'short',
})
const dateTime = new Intl.DateTimeFormat(locale, {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export const formatNumber = (value: number): string => number.format(value)

export const formatNullable = (
  value: number | null | undefined,
  formatter: (number: number) => string = formatNumber,
): string => (value == null ? '—' : formatter(value))

export const formatDecimal = (value: number): string => decimal.format(value)

export const formatRatio = (value: number): string => ratio.format(value)

export const formatMoney = (value: number): string => money.format(value)

export const formatUsd = (value: number): string => usd.format(value)

export const formatPercent = (value: number): string =>
  percent.format(value / 100)

export const formatDelta = (value: number): string =>
  delta.format(value / 100).replace('-', '−')

export const formatDate = (value: string | Date): string => {
  const parsed =
    typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
      ? new Date(`${value}T00:00:00`)
      : new Date(value)

  return date.format(parsed)
}

export const formatShortDate = (value: string | Date): string => {
  const parsed =
    typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
      ? new Date(`${value}T00:00:00`)
      : new Date(value)

  return shortDate.format(parsed).replace('.', '')
}

export const formatDateTime = (value: string | Date): string =>
  dateTime.format(new Date(value))

const moneyFieldPattern =
  /(amount|revenue|income|expense|cost|spend|debt|profit|выруч|сумм|долг|затрат)/i

export const formatStructuredValue = (value: unknown, field = ''): string => {
  if (value == null) return '—'

  if (typeof value === 'number') {
    if (moneyFieldPattern.test(field)) return formatMoney(value)
    return Number.isInteger(value) ? formatNumber(value) : formatDecimal(value)
  }

  if (typeof value === 'boolean') return value ? 'Да' : 'Нет'

  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return formatDate(value)
    if (/^\d{4}-\d{2}-\d{2}T/.test(value)) return formatDateTime(value)
    return value
  }

  return JSON.stringify(value)
}
