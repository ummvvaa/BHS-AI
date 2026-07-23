import {
  WidgetCard,
  type WidgetStateProps,
} from '@/components/dashboard/widget-card'
import { StatusBadge } from '@/components/status-badge'
import { formatMoney, formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { CommerceSalesClosed } from '@/types/api'

interface SalesClosedProps extends WidgetStateProps {
  data?: CommerceSalesClosed | null
}

interface SalesBasketProps {
  title: string
  deals: number
  revenue: number
  className?: string
  children?: ReactNode
}

function SalesBasket({
  title,
  deals,
  revenue,
  className,
  children,
}: SalesBasketProps) {
  return (
    <section
      className={cn('min-w-0 px-3 py-1 first:pl-0 last:pr-0', className)}
    >
      <h4 className="text-[13px] leading-4 font-semibold">{title}</h4>
      <p className="numeric mt-2 text-[22px] leading-none font-semibold">
        {formatNumber(deals)}
        <span className="text-muted-foreground ml-1.5 text-xs font-medium">
          сделок
        </span>
      </p>
      <p className="numeric mt-2 text-[13px] font-semibold">
        {formatMoney(revenue)}
      </p>
      {children}
    </section>
  )
}

export function SalesClosed({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
}: SalesClosedProps) {
  return (
    <WidgetCard
      title="Продажи периода"
      description="По дате закрытия сделки, отдельно от когорты трафика"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
    >
      {data && (
        <div className="divide-border grid gap-y-4 divide-y sm:grid-cols-3 sm:gap-y-0 sm:divide-x sm:divide-y-0">
          <SalesBasket
            title="Школа"
            deals={data.school.deals}
            revenue={data.school.revenue}
          />

          <SalesBasket
            title="Другие продукты"
            deals={data.other_products.deals}
            revenue={data.other_products.revenue}
          >
            {data.other_products.by_product.length ? (
              <ul className="text-muted-foreground mt-2 space-y-1 border-t pt-2 text-xs leading-4">
                {data.other_products.by_product.map((product) => (
                  <li key={product.product}>
                    <span className="text-foreground font-medium">
                      {product.product}
                    </span>
                    <span className="numeric block">
                      {formatNumber(product.deals)} ·{' '}
                      {formatMoney(product.revenue)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-muted-foreground mt-2 text-xs">
                Нет продаж других продуктов
              </p>
            )}
          </SalesBasket>

          <SalesBasket
            title="Не классифицировано"
            deals={data.unclassified.deals}
            revenue={data.unclassified.revenue}
          >
            <div className="mt-2">
              <StatusBadge
                status={data.unclassified.deals === 0 ? 'ok' : 'warning'}
                className="px-2 py-0.5 text-[11px]"
              >
                {data.unclassified.deals === 0
                  ? 'Нет неразобранных'
                  : 'Требует разбора'}
              </StatusBadge>
            </div>
            <p className="text-muted-foreground mt-2 text-xs leading-4">
              Выиграно, но продукт или класс не заполнены
            </p>
          </SalesBasket>
        </div>
      )}
    </WidgetCard>
  )
}
import type { ReactNode } from 'react'
