import { ArrowLeft } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'

export function NotFoundPage() {
  return (
    <Card className="mx-auto w-full max-w-xl">
      <CardContent className="flex min-h-80 flex-col items-center justify-center px-6 py-10 text-center">
        <p className="text-brand-500 numeric text-6xl font-bold">404</p>
        <h2 className="mt-4 text-xl font-semibold">Такой страницы нет</h2>
        <p className="text-muted-foreground mt-2 max-w-sm text-sm leading-6">
          Возможно, адрес изменился или страница была удалена.
        </p>
        <Button asChild className="mt-6">
          <Link to="/dashboard">
            <ArrowLeft aria-hidden="true" />
            Вернуться на дашборд
          </Link>
        </Button>
      </CardContent>
    </Card>
  )
}
