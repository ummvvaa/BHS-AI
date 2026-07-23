import { useEffect, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useOutletContext,
} from 'react-router'

import {
  ApiError,
  apiRequest,
  subscribeToForbidden,
  subscribeToUnauthorized,
} from '@/api'
import { getNavigationItem, roleModules } from '@/app/navigation'
import { authQueryKey } from '@/auth/session'
import { AccessDenied } from '@/components/access-denied'
import { AppLayout } from '@/components/app-layout'
import { ErrorState } from '@/components/error-state'
import { Card, CardContent } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { LoginPage } from '@/pages/LoginPage'
import { AssistantPage } from '@/pages/AssistantPage'
import { CommercePage } from '@/pages/CommercePage'
import { DashboardPage } from '@/pages/DashboardPage'
import { FinancePage } from '@/pages/FinancePage'
import { LegalPage } from '@/pages/LegalPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { SettingsPage } from '@/pages/SettingsPage'
import type { LogoutResponse, MeResponse, Module, User } from '@/types/api'

interface AccessContext {
  allowedModules: readonly Module[]
  serverAccessDenied: boolean
  user: User
}

function DocumentTitle() {
  const location = useLocation()
  const navigationItem = getNavigationItem(location.pathname)
  const sectionTitle =
    location.pathname === '/login'
      ? 'Вход'
      : location.pathname.startsWith('/assistant')
        ? 'Ассистент'
        : (navigationItem?.title ?? 'Страница не найдена')

  useEffect(() => {
    document.title = `${sectionTitle} — BHS AI`
  }, [sectionTitle])

  return null
}

function AppLoading() {
  return (
    <div className="bg-canvas min-h-screen md:grid md:grid-cols-[17rem_minmax(0,1fr)]">
      <div className="border-border bg-surface hidden border-r p-6 md:block">
        <Skeleton className="h-10 w-40" />
        <div className="mt-10 space-y-3">
          {Array.from({ length: 5 }, (_, index) => (
            <Skeleton key={index} className="h-11 w-full" />
          ))}
        </div>
      </div>
      <div
        className="p-4 sm:p-6 lg:p-8"
        role="status"
        aria-label="Загрузка приложения"
      >
        <Skeleton className="h-9 w-48" />
        <Skeleton className="mt-10 h-72 w-full rounded-xl" />
      </div>
    </div>
  )
}

function ProtectedApp({ user }: { user: User }) {
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [serverDeniedPath, setServerDeniedPath] = useState<string | null>(null)
  const logout = useMutation({
    mutationFn: () =>
      apiRequest<LogoutResponse>('/auth/logout', { method: 'POST' }),
    onSuccess: () => {
      queryClient.setQueryData<MeResponse | null>(authQueryKey, null)
      void navigate('/login', { replace: true })
    },
  })

  useEffect(() => {
    const currentModule = getNavigationItem(location.pathname)?.module
    const requestPrefix = currentModule
      ? `/api/${currentModule}`
      : location.pathname.startsWith('/assistant')
        ? '/api/ai'
        : null
    if (!requestPrefix) return

    return subscribeToForbidden((requestPath) => {
      if (requestPath.startsWith(requestPrefix)) {
        setServerDeniedPath(location.pathname)
      }
    })
  }, [location.pathname])

  const allowedModules = roleModules[user.role]
  const serverAccessDenied = serverDeniedPath === location.pathname

  return (
    <AppLayout
      user={user}
      allowedModules={allowedModules}
      onLogout={() => logout.mutate()}
      isLoggingOut={logout.isPending}
    >
      <Outlet context={{ allowedModules, serverAccessDenied, user }} />
    </AppLayout>
  )
}

function OwnerGuard({ children }: { children: ReactNode }) {
  const { user, serverAccessDenied } = useOutletContext<AccessContext>()

  if (serverAccessDenied) return <AccessDenied serverRejected />
  if (user.role !== 'owner') return <AccessDenied />

  return children
}

function RoleGuard({
  module,
  children,
}: {
  module: Module
  children: ReactNode
}) {
  const { allowedModules, serverAccessDenied } =
    useOutletContext<AccessContext>()

  if (serverAccessDenied) return <AccessDenied serverRejected />
  if (!allowedModules.includes(module)) return <AccessDenied />

  return children
}

function App() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const userQuery = useQuery({
    queryKey: authQueryKey,
    queryFn: () => apiRequest<MeResponse>('/auth/me'),
  })

  useEffect(
    () =>
      subscribeToUnauthorized(() => {
        queryClient.setQueryData<MeResponse | null>(authQueryKey, null)
        void navigate('/login', { replace: true })
      }),
    [navigate, queryClient],
  )

  if (userQuery.isPending)
    return (
      <>
        <DocumentTitle />
        <AppLoading />
      </>
    )

  if (
    userQuery.isError &&
    (!(userQuery.error instanceof ApiError) || userQuery.error.status !== 401)
  ) {
    const isNetworkError =
      userQuery.error instanceof ApiError && userQuery.error.status === 0

    return (
      <>
        <DocumentTitle />
        <main className="bg-canvas grid min-h-screen place-items-center p-4">
          <Card className="w-full max-w-xl">
            <CardContent>
              <ErrorState
                title={
                  isNetworkError
                    ? 'Сервер недоступен'
                    : 'Не удалось проверить сессию'
                }
                message={
                  isNetworkError
                    ? 'Проверьте подключение к интернету или доступность сервера, затем повторите попытку.'
                    : 'Не удалось проверить сессию. Повторите попытку.'
                }
                onRetry={() => void userQuery.refetch()}
              />
            </CardContent>
          </Card>
        </main>
      </>
    )
  }

  const user = userQuery.data ?? null

  if (!user) {
    return (
      <>
        <DocumentTitle />
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </>
    )
  }

  return (
    <>
      <DocumentTitle />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/" element={<ProtectedApp user={user} />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          <Route
            path="dashboard"
            element={
              <RoleGuard module="dashboard">
                <DashboardPage />
              </RoleGuard>
            }
          />
          <Route
            path="commerce"
            element={
              <RoleGuard module="commerce">
                <CommercePage />
              </RoleGuard>
            }
          />
          <Route
            path="finance"
            element={
              <RoleGuard module="finance">
                <FinancePage />
              </RoleGuard>
            }
          />
          <Route
            path="legal"
            element={
              <RoleGuard module="legal">
                <LegalPage />
              </RoleGuard>
            }
          />
          <Route
            path="settings"
            element={
              <RoleGuard module="settings">
                <SettingsPage />
              </RoleGuard>
            }
          />
          <Route
            path="assistant"
            element={
              <OwnerGuard>
                <AssistantPage />
              </OwnerGuard>
            }
          />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </>
  )
}

export default App
