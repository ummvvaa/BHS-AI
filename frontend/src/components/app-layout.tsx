import { useState, type ReactNode } from 'react'
import { LogOut, Menu, Sparkles, X } from 'lucide-react'
import { NavLink, useLocation } from 'react-router'

import { getNavigationItem, navigationItems } from '@/app/navigation'
import { BhsLogo } from '@/components/bhs-logo'
import { DateRangeFilter } from '@/components/date-range-filter'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import type { Module, User, UserRole } from '@/types/api'

const roleTitles: Record<UserRole, string> = {
  owner: 'Собственник / Управляющий',
  commercial: 'Руководитель коммерции',
  finance: 'Финансист',
  legal: 'Юрист / СБ',
}

interface AppLayoutProps {
  user: User
  allowedModules: readonly Module[]
  onLogout: () => void
  isLoggingOut: boolean
  children: ReactNode
}

interface NavigationProps {
  allowedModules: readonly Module[]
  onNavigate?: () => void
}

function AppNavigation({ allowedModules, onNavigate }: NavigationProps) {
  return (
    <nav className="flex flex-col gap-1" aria-label="Основная навигация">
      {navigationItems
        .filter((item) => allowedModules.includes(item.module))
        .map((item) => {
          const Icon = item.icon

          return (
            <NavLink
              key={item.module}
              to={item.path}
              onClick={onNavigate}
              className={({ isActive }) =>
                cn(
                  'focus-visible:ring-brand-500/40 flex min-h-11 items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors outline-none focus-visible:ring-3',
                  isActive
                    ? 'bg-brand-50 text-brand-700'
                    : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                )
              }
            >
              <Icon className="size-5" aria-hidden="true" />
              <span>{item.title}</span>
            </NavLink>
          )
        })}
    </nav>
  )
}

interface UserPanelProps {
  user: User
  onLogout: () => void
  isLoggingOut: boolean
}

function UserPanel({ user, onLogout, isLoggingOut }: UserPanelProps) {
  return (
    <div className="border-border border-t pt-4">
      <div className="mb-3 min-w-0 px-2">
        <p className="truncate text-sm font-semibold">{user.full_name}</p>
        <p className="text-muted-foreground mt-0.5 truncate text-xs">
          {roleTitles[user.role]}
        </p>
      </div>
      <Button
        type="button"
        variant="ghost"
        className="text-muted-foreground hover:text-foreground w-full justify-start"
        onClick={onLogout}
        disabled={isLoggingOut}
      >
        <LogOut aria-hidden="true" />
        {isLoggingOut ? 'Выходим…' : 'Выйти'}
      </Button>
    </div>
  )
}

export function AppLayout({
  user,
  allowedModules,
  onLogout,
  isLoggingOut,
  children,
}: AppLayoutProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const location = useLocation()
  const currentItem = getNavigationItem(location.pathname)
  const isAssistant = location.pathname.startsWith('/assistant')
  const title = isAssistant
    ? 'Ассистент'
    : (currentItem?.title ?? 'Страница не найдена')
  const showDateSlot = Boolean(
    currentItem && currentItem.module !== 'settings' && !isAssistant,
  )

  return (
    <div className="bg-canvas min-h-screen md:grid md:grid-cols-[17rem_minmax(0,1fr)]">
      <a
        href="#main-content"
        className="bg-surface text-foreground focus-visible:ring-ring shadow-soft sr-only fixed top-3 left-3 z-50 rounded-md px-3 py-2 text-sm font-semibold focus:not-sr-only focus-visible:ring-3"
      >
        Перейти к содержимому
      </a>
      <aside className="border-sidebar-border bg-sidebar sticky top-0 hidden h-screen flex-col border-r px-4 py-6 md:flex">
        <BhsLogo className="px-2" />
        <div className="mt-8 flex-1">
          <AppNavigation allowedModules={allowedModules} />
        </div>
        <UserPanel
          user={user}
          onLogout={onLogout}
          isLoggingOut={isLoggingOut}
        />
      </aside>

      <div className="min-w-0">
        <header className="border-border bg-surface sticky top-0 z-20 border-b md:hidden">
          <div className="flex h-16 items-center justify-between px-4">
            <BhsLogo />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={mobileMenuOpen ? 'Закрыть меню' : 'Открыть меню'}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-navigation"
              onClick={() => setMobileMenuOpen((open) => !open)}
            >
              {mobileMenuOpen ? <X /> : <Menu />}
            </Button>
          </div>
          {mobileMenuOpen && (
            <div
              id="mobile-navigation"
              className="border-border border-t px-4 pt-3 pb-4"
            >
              <AppNavigation
                allowedModules={allowedModules}
                onNavigate={() => setMobileMenuOpen(false)}
              />
              <div className="mt-4">
                <UserPanel
                  user={user}
                  onLogout={onLogout}
                  isLoggingOut={isLoggingOut}
                />
              </div>
            </div>
          )}
        </header>

        <header className="border-border bg-surface/95 flex min-h-18 flex-row flex-wrap items-center gap-3 border-b px-4 py-4 backdrop-blur sm:gap-4 sm:px-6 lg:px-8">
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">
            {title}
          </h1>
          {user.role === 'owner' && (
            <Button
              asChild
              variant={isAssistant ? 'secondary' : 'outline'}
              size="sm"
              className="ml-auto"
            >
              <NavLink to="/assistant">
                <Sparkles aria-hidden="true" />
                Ассистент
              </NavLink>
            </Button>
          )}
          {showDateSlot && (
            <DateRangeFilter
              id="date-filter-slot"
              className="order-last w-full sm:order-none sm:w-auto"
            />
          )}
        </header>

        <main
          id="main-content"
          tabIndex={-1}
          className="focus-visible:ring-ring rounded-md px-4 py-6 focus-visible:ring-2 focus-visible:outline-none sm:px-6 sm:py-8 lg:px-8"
        >
          {children}
        </main>
      </div>
    </div>
  )
}
