import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { ChartCard } from '@/components/dashboard/chart-card'
import { chartAxisStyle, chartColors } from '@/components/dashboard/chart-theme'
import type { WidgetStateProps } from '@/components/dashboard/widget-card'
import { formatDecimal, formatMoney, formatShortDate } from '@/lib/format'
import type { RevenuePoint } from '@/types/api'

interface RevenueChartProps extends WidgetStateProps {
  data?: readonly RevenuePoint[] | null
  className?: string
}

export function RevenueChart({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
  className,
}: RevenueChartProps) {
  return (
    <ChartCard
      title="Выручка: план и факт"
      description="Поступления по неделям выбранного периода"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data?.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      className={className}
    >
      <BarChart
        data={data ? [...data] : []}
        margin={{ top: 12, right: 4, left: 4, bottom: 0 }}
        accessibilityLayer
      >
        <CartesianGrid
          stroke={chartColors.grid}
          strokeDasharray="3 4"
          vertical={false}
        />
        <XAxis
          dataKey="date"
          tickFormatter={(value: string) => formatShortDate(value)}
          minTickGap={16}
          {...chartAxisStyle}
        />
        <YAxis
          width={52}
          tickFormatter={(value: number) => formatDecimal(value / 1_000_000)}
          label={{
            value: 'млн ₸',
            angle: -90,
            position: 'insideLeft',
            fill: chartColors.muted,
            fontSize: 11,
          }}
          {...chartAxisStyle}
        />
        <Tooltip
          cursor={{ fill: '#F1F5F9' }}
          formatter={(value, name) => [
            formatMoney(Number(value ?? 0)),
            name === 'plan' ? 'План' : 'Факт',
          ]}
          labelFormatter={(label) => formatShortDate(String(label))}
          contentStyle={{
            border: `1px solid ${chartColors.grid}`,
            borderRadius: 8,
            boxShadow:
              '0 1px 2px rgba(15,23,42,.04), 0 6px 20px rgba(15,23,42,.08)',
          }}
          labelStyle={{ color: '#1B2A32', fontWeight: 600 }}
        />
        <Legend
          verticalAlign="top"
          align="right"
          iconType="circle"
          iconSize={8}
          formatter={(value) => (value === 'plan' ? 'План' : 'Факт')}
          wrapperStyle={{ paddingBottom: 12, color: chartColors.muted }}
        />
        <Bar
          dataKey="plan"
          fill={chartColors.inkSoft}
          radius={[4, 4, 0, 0]}
          maxBarSize={44}
          isAnimationActive={false}
        />
        <Bar
          dataKey="fact"
          fill={chartColors.ink}
          radius={[4, 4, 0, 0]}
          maxBarSize={44}
          isAnimationActive={false}
        />
      </BarChart>
    </ChartCard>
  )
}
