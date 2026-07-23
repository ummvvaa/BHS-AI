import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router'

import { ApiError } from '@/api'
import { AppErrorBoundary } from '@/components/app-error-boundary'
import { PeriodProvider } from '@/period/period-provider'
import App from './App.tsx'
import './index.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (failureCount, error) =>
        !(
          error instanceof ApiError &&
          (error.status === 0 || error.status === 401 || error.status === 403)
        ) && failureCount < 1,
      networkMode: 'always',
      refetchOnWindowFocus: false,
    },
    mutations: {
      networkMode: 'always',
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AppErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <PeriodProvider>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </PeriodProvider>
      </QueryClientProvider>
    </AppErrorBoundary>
  </StrictMode>,
)
