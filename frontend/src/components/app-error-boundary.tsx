import { Component, type ReactNode } from 'react'
import { RefreshCw, TriangleAlert } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'

interface AppErrorBoundaryProps {
  children: ReactNode
}

interface AppErrorBoundaryState {
  hasError: boolean
}

export class AppErrorBoundary extends Component<
  AppErrorBoundaryProps,
  AppErrorBoundaryState
> {
  state: AppErrorBoundaryState = { hasError: false }

  static getDerivedStateFromError(): AppErrorBoundaryState {
    return { hasError: true }
  }

  componentDidCatch() {
    // Ошибка намеренно не выводится в интерфейс: пользователю доступен безопасный fallback.
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="bg-canvas grid min-h-screen place-items-center p-4">
          <Card className="w-full max-w-xl">
            <CardContent className="flex min-h-72 flex-col items-center justify-center px-6 py-10 text-center">
              <span className="bg-danger-tint text-danger rounded-full p-4">
                <TriangleAlert className="size-7" aria-hidden="true" />
              </span>
              <h1 className="mt-5 text-xl font-semibold">
                Что-то пошло не так
              </h1>
              <p className="text-muted-foreground mt-2 max-w-sm text-sm leading-6">
                Страница столкнулась с непредвиденной ошибкой. Перезагрузите
                страницу и попробуйте ещё раз.
              </p>
              <Button
                type="button"
                className="mt-6"
                onClick={() => window.location.reload()}
              >
                <RefreshCw aria-hidden="true" />
                Перезагрузить страницу
              </Button>
            </CardContent>
          </Card>
        </main>
      )
    }

    return this.props.children
  }
}
