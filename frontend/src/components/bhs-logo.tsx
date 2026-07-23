import { cn } from '@/lib/utils'

interface BhsLogoProps {
  className?: string
  compact?: boolean
}

export function BhsLogo({ className, compact = false }: BhsLogoProps) {
  return (
    <div className={cn('flex items-center gap-3', className)}>
      <span className="bg-brand-500 grid size-10 place-items-center rounded-xl text-sm font-bold tracking-tight text-white shadow-sm">
        BHS
      </span>
      {!compact && (
        <span className="leading-tight">
          <span className="block text-base font-semibold">BHS AI</span>
          <span className="text-muted-foreground block text-xs">
            Управление школой
          </span>
        </span>
      )}
    </div>
  )
}
