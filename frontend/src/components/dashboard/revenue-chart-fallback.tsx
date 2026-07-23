import { WidgetCard } from '@/components/dashboard/widget-card'
import { Skeleton } from '@/components/ui/skeleton'

interface RevenueChartFallbackProps {
  isLoading?: boolean
}

/** Статический fallback: позволяет не загружать Recharts вместе с оболочкой. */
export function RevenueChartFallback({
  isLoading = true,
}: RevenueChartFallbackProps) {
  return (
    <WidgetCard
      title="Выручка: план и факт"
      description="Поступления по неделям выбранного периода"
      isLoading={isLoading}
      loadingFallback={<Skeleton className="h-62.5 w-full" />}
    >
      <div />
    </WidgetCard>
  )
}
