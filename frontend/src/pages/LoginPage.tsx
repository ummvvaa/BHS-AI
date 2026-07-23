import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff } from 'lucide-react'
import { useNavigate } from 'react-router'

import { ApiError, apiRequest } from '@/api'
import { authQueryKey } from '@/auth/session'
import { BhsLogo } from '@/components/bhs-logo'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import type { LoginRequest, LoginResponse } from '@/types/api'

export function LoginPage() {
  const [showPassword, setShowPassword] = useState(false)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const login = useMutation({
    mutationFn: (credentials: LoginRequest) =>
      apiRequest<LoginResponse>('/auth/login', {
        method: 'POST',
        body: credentials,
      }),
    onSuccess: (response) => {
      queryClient.setQueryData(authQueryKey, response.user)
      void navigate('/dashboard', { replace: true })
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    login.mutate({
      login: String(form.get('login') ?? ''),
      password: String(form.get('password') ?? ''),
    })
  }

  return (
    <main className="bg-canvas grid min-h-screen place-items-center px-4 py-10">
      <div className="w-full max-w-md">
        <BhsLogo className="mb-7 justify-center" />
        <Card>
          <CardHeader className="pb-2 text-center">
            <CardTitle className="text-2xl">Вход в систему</CardTitle>
            <CardDescription className="mt-1">
              Введите данные вашей учётной записи
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            <form className="space-y-5" onSubmit={handleSubmit}>
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="login">
                  Логин
                </label>
                <Input
                  id="login"
                  name="login"
                  autoComplete="username"
                  required
                  disabled={login.isPending}
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium" htmlFor="password">
                  Пароль
                </label>
                <div className="relative">
                  <Input
                    id="password"
                    name="password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    className="pr-11"
                    required
                    disabled={login.isPending}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    className="absolute top-1/2 right-1.5 -translate-y-1/2"
                    aria-label={
                      showPassword ? 'Скрыть пароль' : 'Показать пароль'
                    }
                    onClick={() => setShowPassword((visible) => !visible)}
                  >
                    {showPassword ? <EyeOff /> : <Eye />}
                  </Button>
                </div>
              </div>
              {login.error instanceof ApiError &&
                login.error.status === 401 && (
                  <p className="text-danger text-sm" role="alert">
                    Неверный логин или пароль
                  </p>
                )}
              {login.isError &&
                (!(login.error instanceof ApiError) ||
                  login.error.status !== 401) && (
                  <p className="text-danger text-sm" role="alert">
                    Не удалось выполнить вход. Попробуйте ещё раз.
                  </p>
                )}
              <Button
                type="submit"
                size="lg"
                className="w-full"
                disabled={login.isPending}
              >
                {login.isPending ? 'Входим…' : 'Войти'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
