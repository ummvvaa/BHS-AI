import { LockKeyhole } from 'lucide-react'

import { Card, CardContent } from '@/components/ui/card'

interface AccessDeniedProps {
  serverRejected?: boolean
}

export function AccessDenied({ serverRejected = false }: AccessDeniedProps) {
  return (
    <Card className="mx-auto w-full max-w-xl">
      <CardContent className="flex min-h-72 flex-col items-center justify-center px-6 py-10 text-center">
        <span className="bg-brand-50 text-brand-600 mb-5 rounded-full p-4">
          <LockKeyhole className="size-7" aria-hidden="true" />
        </span>
        <h2 className="text-xl font-semibold">Нет доступа к разделу</h2>
        <p className="text-muted-foreground mt-2 max-w-sm text-sm leading-6">
          {serverRejected
            ? 'Сервер отклонил запрос из-за недостаточных прав.'
            : 'Этот раздел недоступен для вашей роли.'}
        </p>
      </CardContent>
    </Card>
  )
}
