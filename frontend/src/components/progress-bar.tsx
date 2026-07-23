import { Progress } from '@/components/ui/progress'
import { formatNumber, formatPercent } from '@/lib/format'
import { cn } from '@/lib/utils'

type ProgressTone = 'brand' | 'success' | 'warning' | 'danger' | 'neutral'

const toneClasses: Record<ProgressTone, string> = {
  brand: '[&_[data-slot=progress-indicator]]:bg-brand-500',
  success: '[&_[data-slot=progress-indicator]]:bg-success',
  warning: '[&_[data-slot=progress-indicator]]:bg-warning',
  danger: '[&_[data-slot=progress-indicator]]:bg-danger',
  neutral: '[&_[data-slot=progress-indicator]]:bg-slate-500',
}

interface ProgressBarProps {
  value: number
  max: number
  label?: string
  valueLabel?: string
  remainderLabel?: string
  tone?: ProgressTone
}

export function ProgressBar({
  value,
  max,
  label = 'Заполненность',
  valueLabel = 'Занято',
  remainderLabel = 'Свободно',
  tone = 'brand',
}: ProgressBarProps) {
  const percent = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-4 text-[13px] leading-4">
        <span className="font-medium">{label}</span>
        <span className="numeric text-muted-foreground">
          {formatPercent(percent)}
        </span>
      </div>
      <Progress
        value={percent}
        max={100}
        className={cn(toneClasses[tone])}
        aria-label={label}
        aria-valuetext={`${value} из ${max}`}
      />
      <div className="text-muted-foreground numeric flex justify-between text-xs leading-4">
        <span>
          {valueLabel}: {formatNumber(value)}
        </span>
        <span>
          {remainderLabel}: {formatNumber(Math.max(0, max - value))}
        </span>
      </div>
    </div>
  )
}
