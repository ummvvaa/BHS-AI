import type {
  ApiErrorCode,
  ApiErrorDetails,
  ApiErrorStatus,
  DateRangeParams,
} from '@/types/api'
import { getMockResponse } from './mock-client'

interface ApiRequestOptions extends Omit<RequestInit, 'body' | 'credentials'> {
  body?: BodyInit | object | null
  params?: DateRangeParams
}

interface ErrorPayload {
  error?: {
    code?: ApiErrorCode
    message?: string
    details?: ApiErrorDetails
  }
}

export class ApiError extends Error {
  readonly status: ApiErrorStatus | 0
  readonly code?: ApiErrorCode
  readonly details?: ApiErrorDetails

  constructor(
    message: string,
    status: ApiErrorStatus | 0,
    code?: ApiErrorCode,
    details?: ApiErrorDetails,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

type UnauthorizedListener = () => void
type ForbiddenListener = (requestPath: string) => void
const unauthorizedListeners = new Set<UnauthorizedListener>()
const forbiddenListeners = new Set<ForbiddenListener>()

export function subscribeToUnauthorized(
  listener: UnauthorizedListener,
): () => void {
  unauthorizedListeners.add(listener)
  return () => {
    unauthorizedListeners.delete(listener)
  }
}

export function subscribeToForbidden(listener: ForbiddenListener): () => void {
  forbiddenListeners.add(listener)
  return () => {
    forbiddenListeners.delete(listener)
  }
}

export function isMockMode(): boolean {
  return import.meta.env.VITE_USE_MOCKS === 'true'
}

// Временно: бэк на Bearer. Убрать при переходе на httpOnly-cookie (v1.2).
const tokenStorageKey = 'bhs-ai-token'

export function getAuthToken(): string | null {
  return localStorage.getItem(tokenStorageKey)
}

export function setAuthToken(token: string | null): void {
  if (token) localStorage.setItem(tokenStorageKey, token)
  else localStorage.removeItem(tokenStorageKey)
}

function normalizePath(path: string): string {
  if (path === '/api' || path.startsWith('/api/')) return path
  return `/api/${path.replace(/^\//, '')}`
}

function withParams(path: string, params?: DateRangeParams): string {
  if (!params) return path

  const url = new URL(path, 'http://local')
  url.searchParams.set('from', params.from)
  url.searchParams.set('to', params.to)
  return `${url.pathname}${url.search}`
}

function prepareBody(
  body: ApiRequestOptions['body'],
  headers: Headers,
): BodyInit | null | undefined {
  if (body === undefined || body === null || typeof body === 'string')
    return body

  if (
    body instanceof FormData ||
    body instanceof URLSearchParams ||
    body instanceof Blob ||
    body instanceof ArrayBuffer
  ) {
    return body
  }

  headers.set('Content-Type', 'application/json')
  return JSON.stringify(body)
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { params, ...requestOptions } = options
  const requestPath = withParams(normalizePath(path), params)
  const method = requestOptions.method?.toUpperCase() ?? 'GET'

  if (isMockMode())
    return getMockResponse<T>(requestPath, method, requestOptions.body)

  const headers = new Headers(requestOptions.headers)
  headers.set('Accept', 'application/json')
  const authToken = getAuthToken()
  if (authToken) headers.set('Authorization', `Bearer ${authToken}`)

  const baseUrl = import.meta.env.VITE_API_URL?.replace(/\/$/, '') ?? ''
  let response: Response

  try {
    response = await fetch(`${baseUrl}${requestPath}`, {
      ...requestOptions,
      method,
      body: prepareBody(requestOptions.body, headers),
      credentials: 'include',
      headers,
    })
  } catch {
    throw new ApiError('Не удалось подключиться к серверу', 0)
  }

  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as ErrorPayload

    if (response.status === 401) {
      setAuthToken(null)
      unauthorizedListeners.forEach((listener) => listener())
    }
    if (response.status === 403) {
      forbiddenListeners.forEach((listener) => listener(requestPath))
    }

    const message =
      response.status === 403
        ? 'Нет доступа к разделу'
        : (payload.error?.message ?? 'Не удалось выполнить запрос')

    throw new ApiError(
      message,
      response.status as ApiErrorStatus,
      payload.error?.code,
      payload.error?.details,
    )
  }

  if (response.status === 204) return undefined as T

  const data = (await response.json()) as T

  if (requestPath.startsWith('/api/auth/login')) {
    const issued = (data as { token?: string }).token
    if (issued) setAuthToken(issued)
  }
  if (requestPath.startsWith('/api/auth/logout')) setAuthToken(null)

  return data
}

