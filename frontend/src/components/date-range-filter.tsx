import { CalendarDays } from 'lucide-react'

import { usePeriod, type PeriodPreset } from '@/period/period-store'
import { formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Button } from './ui/button'
import { Input } from './ui/input'

const presets: readonly { value: PeriodPreset; title: string }[] = [
  { value: 'month', title: 'Месяц' },
  { value: 'quarter', title: 'Квартал' },
  { value: 'year', title: 'Год' },
]

interface DateRangeFilterProps {
  id?: string
  className?: string
}

interface DateFieldProps {
  label: 'От' | 'До'
  value: string
  min?: string
  max?: string
  onChange: (value: string) => void
}

function DateField({ label, value, min, max, onChange }: DateFieldProps) {
  const formattedValue = formatDate(value)

  return (
    <label className="focus-within:ring-ring relative flex h-full min-w-[8.25rem] cursor-pointer items-center gap-1.5 rounded-md px-2 focus-within:ring-2">
      <CalendarDays
        className="text-muted-foreground size-3.5 shrink-0"
        aria-hidden="true"
      />
      <span className="text-muted-foreground text-xs">{label}</span>
      <span className="numeric text-xs whitespace-nowrap">
        {formattedValue}
      </span>
      <Input
        type="date"
        lang="ru-RU"
        value={value}
        min={min}
        max={max}
        title={formattedValue}
        aria-label={`${label}: ${formattedValue}`}
        className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
        onChange={(event) => onChange(event.target.value)}
        onClick={(event) => {
          try {
            event.currentTarget.showPicker()
          } catch {
            // showPicker недоступен — останется нативное поведение
          }
        }}
      />
    </label>
  )
}

export function DateRangeFilter({ id, className }: DateRangeFilterProps) {
  const { period, activePreset, applyPreset, setFrom, setTo } = usePeriod()

  return (
    <div
      id={id}
      className={cn('flex flex-wrap items-center gap-2', className)}
      aria-label="Фильтр по датам"
    >
      <div className="border-border bg-background rounded-control flex h-9 items-center border px-1 shadow-xs">
        <DateField
          label="От"
          value={period.from}
          max={period.to}
          onChange={setFrom}
        />
        <span className="text-border px-1 text-sm" aria-hidden="true">
          —
        </span>
        <DateField
          label="До"
          value={period.to}
          min={period.from}
          onChange={setTo}
        />
      </div>

      <div
        className="border-border bg-background rounded-control flex h-9 items-center border p-0.5 shadow-xs"
        role="group"
        aria-label="Быстрый выбор периода"
      >
        {presets.map((preset) => (
          <Button
            key={preset.value}
            type="button"
            size="xs"
            variant={activePreset === preset.value ? 'default' : 'ghost'}
            aria-pressed={activePreset === preset.value}
            onClick={() => applyPreset(preset.value)}
          >
            {preset.title}
          </Button>
        ))}
      </div>
    </div>
  )
}
