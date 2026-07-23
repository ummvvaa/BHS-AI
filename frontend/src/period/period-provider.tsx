import { useCallback, useMemo, useState, type ReactNode } from 'react'

import type { DateRangeParams } from '@/types/api'
import {
  getPresetPeriod,
  isIsoDate,
  PeriodContext,
  type PeriodPreset,
} from './period-store'

export function PeriodProvider({ children }: { children: ReactNode }) {
  const [period, setPeriod] = useState<DateRangeParams>(() =>
    getPresetPeriod('month'),
  )
  const [activePreset, setActivePreset] = useState<PeriodPreset | null>('month')

  const applyPreset = useCallback((preset: PeriodPreset) => {
    setPeriod(getPresetPeriod(preset))
    setActivePreset(preset)
  }, [])

  const setFrom = useCallback((from: string) => {
    if (!isIsoDate(from)) return

    setPeriod((current) => ({
      from,
      to: from > current.to ? from : current.to,
    }))
    setActivePreset(null)
  }, [])

  const setTo = useCallback((to: string) => {
    if (!isIsoDate(to)) return

    setPeriod((current) => ({
      from: to < current.from ? to : current.from,
      to,
    }))
    setActivePreset(null)
  }, [])

  const value = useMemo(
    () => ({ period, activePreset, applyPreset, setFrom, setTo }),
    [activePreset, applyPreset, period, setFrom, setTo],
  )

  return (
    <PeriodContext.Provider value={value}>{children}</PeriodContext.Provider>
  )
}
