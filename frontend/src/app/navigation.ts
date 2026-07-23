import {
  ChartNoAxesCombined,
  LayoutDashboard,
  Scale,
  Settings,
  WalletCards,
  type LucideIcon,
} from 'lucide-react'

import type { Module, UserRole } from '@/types/api'

export interface NavigationItem {
  module: Module
  title: string
  path: string
  icon: LucideIcon
}

export const navigationItems: readonly NavigationItem[] = [
  {
    module: 'dashboard',
    title: 'Дашборд',
    path: '/dashboard',
    icon: LayoutDashboard,
  },
  {
    module: 'commerce',
    title: 'Коммерция',
    path: '/commerce',
    icon: ChartNoAxesCombined,
  },
  {
    module: 'finance',
    title: 'Финансы',
    path: '/finance',
    icon: WalletCards,
  },
  {
    module: 'legal',
    title: 'Юр и безопасность',
    path: '/legal',
    icon: Scale,
  },
  {
    module: 'settings',
    title: 'Настройки',
    path: '/settings',
    icon: Settings,
  },
]

export const roleModules: Readonly<Record<UserRole, readonly Module[]>> = {
  owner: ['dashboard', 'commerce', 'finance', 'legal', 'settings'],
  commercial: ['dashboard', 'commerce'],
  finance: ['dashboard', 'finance'],
  legal: ['dashboard', 'legal'],
}

export function getNavigationItem(
  pathname: string,
): NavigationItem | undefined {
  return navigationItems.find(
    (item) => pathname === item.path || pathname.startsWith(`${item.path}/`),
  )
}
