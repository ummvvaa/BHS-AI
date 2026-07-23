import { WidgetCard } from '@/components/dashboard/widget-card'
import { formatMoney } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { CategoryAmount } from '@/types/api'

interface CategoryListProps {
  title: string
  items: readonly CategoryAmount[]
  tone: 'dark' | 'soft'
}

function CategoryList({ title, items, tone }: CategoryListProps) {
  const maximum = Math.max(...items.map((item) => item.amount), 1)

  return (
    <div className="min-w-0">
      <h3 className="text-muted-foreground mb-3 text-xs font-semibold tracking-wide uppercase">
        {title}
      </h3>
      <div className="space-y-3">
        {items.map((item) => (
          <div key={item.category}>
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px]">
              <span className="min-w-0 truncate font-medium">
                {item.category}
              </span>
              <span className="numeric shrink-0 font-semibold">
                {formatMoney(item.amount)}
              </span>
            </div>
            <div className="bg-muted h-1.5 overflow-hidden rounded-full">
              <div
                className={cn(
                  'h-full rounded-full',
                  tone === 'dark' ? 'bg-slate-600' : 'bg-slate-300',
                )}
                style={{ width: `${(item.amount / maximum) * 100}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

interface CategoryBreakdownProps {
  income?: readonly CategoryAmount[] | null
  expense?: readonly CategoryAmount[] | null
}

export function CategoryBreakdown({ income, expense }: CategoryBreakdownProps) {
  const hasIncome = Boolean(income?.length)
  const hasExpense = Boolean(expense?.length)

  return (
    <WidgetCard
      title="Структура доходов и расходов"
      description="Фактические суммы по категориям за выбранный период"
      isEmpty={!hasIncome && !hasExpense}
      emptyMessage="Нет разбивки по категориям за выбранный период"
    >
      <div className="grid gap-6 lg:grid-cols-2 lg:gap-8">
        {hasIncome && (
          <CategoryList title="Доходы" items={income ?? []} tone="dark" />
        )}
        {hasExpense && (
          <CategoryList title="Расходы" items={expense ?? []} tone="soft" />
        )}
      </div>
    </WidgetCard>
  )
}
