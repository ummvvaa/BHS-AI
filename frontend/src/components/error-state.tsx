import { AlertCircle } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface ErrorStateProps {
  onRetry: () => void
  title?: string
  message?: string
}

export function ErrorState({
  onRetry,
  title = 'Не удалось загрузить',
  message = 'Не удалось загрузить данные',
}: ErrorStateProps) {
  return (
    <div
      className="flex min-h-48 flex-col items-center justify-center gap-3 p-6 text-center"
      role="alert"
    >
      <span className="bg-danger-tint text-danger rounded-full p-3">
        <AlertCircle className="size-5" aria-hidden="true" />
      </span>
      <div>
        <p className="font-semibold">{title}</p>
        <p className="text-muted-foreground mt-1 text-sm">{message}</p>
      </div>
      <Button type="button" variant="outline" onClick={onRetry}>
        Повторить
      </Button>
    </div>
  )
}
