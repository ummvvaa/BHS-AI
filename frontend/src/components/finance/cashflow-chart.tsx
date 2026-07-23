import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { ChartCard } from '@/components/dashboard/chart-card'
import { chartAxisStyle, chartColors } from '@/components/dashboard/chart-theme'
import type { WidgetStateProps } from '@/components/dashboard/widget-card'
import { formatDecimal, formatMoney, formatShortDate } from '@/lib/format'
import type { CashflowPoint } from '@/types/api'

const seriesLabels: Record<string, string> = {
  inflow: 'Приход',
  outflow: 'Расход',
  balance: 'Баланс',
}

interface CashflowChartProps extends WidgetStateProps {
  data?: readonly CashflowPoint[] | null
}

export function CashflowChart({
  data,
  isLoading,
  isError,
  onRetry,
  emptyMessage,
}: CashflowChartProps) {
  return (
    <ChartCard
      title="Кэшфлоу"
      description="Приход, расход и баланс во времени"
      isLoading={isLoading}
      isError={isError}
      isEmpty={!data?.length}
      onRetry={onRetry}
      emptyMessage={emptyMessage}
      height={280}
    >
      <AreaChart
        data={data ? [...data] : []}
        margin={{ top: 12, right: 4, left: 4, bottom: 0 }}
        accessibilityLayer
      >
        <defs>
          <linearGradient id="finance-balance-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={chartColors.ink} stopOpacity={0.16} />
            <stop
              offset="100%"
              stopColor={chartColors.ink}
              stopOpacity={0.01}
            />
          </linearGradient>
        </defs>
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
          formatter={(value, name) => [
            formatMoney(Number(value ?? 0)),
            seriesLabels[String(name)] ?? String(name),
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
          formatter={(value) => seriesLabels[value] ?? value}
          wrapperStyle={{ paddingBottom: 12, color: chartColors.muted }}
        />
        <Area
          type="monotone"
          dataKey="balance"
          stroke={chartColors.ink}
          strokeWidth={2.5}
          fill="url(#finance-balance-fill)"
          dot={{ r: 3, fill: chartColors.ink, strokeWidth: 0 }}
          activeDot={{ r: 5 }}
          isAnimationActive={false}
        />
        <Line
          type="monotone"
          dataKey="inflow"
          stroke="#2F8F5B"
          strokeWidth={2}
          dot={{ r: 3, fill: '#2F8F5B', strokeWidth: 0 }}
          activeDot={{ r: 5 }}
          isAnimationActive={false}
        />
        <Line
          type="monotone"
          dataKey="outflow"
          stroke="#C0392B"
          strokeWidth={2}
          dot={{ r: 3, fill: '#C0392B', strokeWidth: 0 }}
          activeDot={{ r: 5 }}
          isAnimationActive={false}
        />
      </AreaChart>
    </ChartCard>
  )
}
