export const chartColors = {
  brand: '#E8621A',
  brandSoft: '#F9C3A0',
  ink: '#475569',
  inkSoft: '#CBD5E1',
  grid: '#E2E8F0',
  muted: '#64748B',
} as const

export const chartAxisStyle = {
  axisLine: false,
  tickLine: false,
  tick: { fill: chartColors.muted, fontSize: 12 },
} as const
