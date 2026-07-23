import { createContext, useContext } from 'react'

import type { DateRangeParams } from '@/types/api'

export type PeriodPreset = 'month' | 'quarter' | 'year'

export interface PeriodContextValue {
  period: DateRangeParams
  activePreset: PeriodPreset | null
  applyPreset: (preset: PeriodPreset) => void
  setFrom: (from: string) => void
  setTo: (to: string) => void
}

interface CalendarDate {
  year: number
  month: number
  day: number
}

const almatyTimeZone = 'Asia/Almaty'
const isoDatePattern = /^\d{4}-\d{2}-\d{2}$/

export const PeriodContext = createContext<PeriodContextValue | null>(null)

function getAlmatyToday(): CalendarDate {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: almatyTimeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date())

  const values = Object.fromEntries(
    parts
      .filter((part) => part.type !== 'literal')
      .map((part) => [part.type, Number(part.value)]),
  ) as Record<'year' | 'month' | 'day', number>

  return values
}

function toIsoDate(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

function getDaysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

export function isIsoDate(value: string): boolean {
  return isoDatePattern.test(value)
}

export function getPresetPeriod(preset: PeriodPreset): DateRangeParams {
  const today = getAlmatyToday()
  let startMonth = today.month
  let endMonth = today.month

  if (preset === 'quarter') {
    startMonth = Math.floor((today.month - 1) / 3) * 3 + 1
    endMonth = startMonth + 2
  }

  if (preset === 'year') {
    startMonth = 1
    endMonth = 12
  }

  return {
    from: toIsoDate(today.year, startMonth, 1),
    to: toIsoDate(today.year, endMonth, getDaysInMonth(today.year, endMonth)),
  }
}

export function usePeriod(): PeriodContextValue {
  const context = useContext(PeriodContext)

  if (!context) {
    throw new Error('usePeriod должен использоваться внутри PeriodProvider')
  }

  return context
}

/** Готовые параметры для data-запросов: apiRequest('/dashboard', { params }). */
export function usePeriodParams(): DateRangeParams {
  return usePeriod().period
}
