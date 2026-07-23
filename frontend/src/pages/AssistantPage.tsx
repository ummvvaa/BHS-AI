import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from 'react'
import { useMutation } from '@tanstack/react-query'
import {
  Bot,
  Database,
  Mic,
  Send,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-react'

import { apiRequest, isMockMode } from '@/api'
import { DataTable, type DataTableColumn } from '@/components/data-table'
import { EmptyState } from '@/components/empty-state'
import { ErrorState } from '@/components/error-state'
import { StatusBadge } from '@/components/status-badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { formatStructuredValue } from '@/lib/format'
import { cn } from '@/lib/utils'
import type { AiAskRequest, AiAskResponse, AiTableRow } from '@/types/api'

interface UserMessage {
  id: string
  role: 'user'
  text: string
}

interface AssistantMessage {
  id: string
  role: 'assistant'
  response: AiAskResponse
}

type ChatMessage = UserMessage | AssistantMessage

const fieldLabels: Record<string, string> = {
  class: 'Класс',
  class_name: 'Класс',
  grade: 'Класс',
  stream: 'Поток',
  families: 'Семей',
  family_count: 'Семей',
  count: 'Количество',
  amount: 'Сумма',
  debt_amount: 'Задолженность',
  revenue: 'Выручка',
  date: 'Дата',
  period: 'Период',
  status: 'Статус',
  total: 'Итого',
  percent: 'Процент',
  percentage: 'Процент',
}

function createMessageId(): string {
  return crypto.randomUUID()
}

function fieldLabel(field: string): string {
  return fieldLabels[field] ?? `Поле: ${field.replaceAll('_', ' ')}`
}

function sortValue(value: unknown): string | number | null {
  if (typeof value === 'number' || typeof value === 'string') return value
  if (typeof value === 'boolean') return Number(value)
  return null
}

function AiResponseTable({ rows }: { rows: readonly AiTableRow[] }) {
  const columns = useMemo<readonly DataTableColumn<AiTableRow>[]>(() => {
    const fields = [...new Set(rows.flatMap((row) => Object.keys(row)))]

    return fields.map((field) => ({
      id: field,
      header: fieldLabel(field),
      sortValue: (row: AiTableRow) => sortValue(row[field]),
      cell: (row: AiTableRow) => (
        <span
          className={cn(
            'whitespace-nowrap',
            typeof row[field] === 'number' && 'numeric',
          )}
        >
          {formatStructuredValue(row[field], field)}
        </span>
      ),
    }))
  }, [rows])

  return (
    <DataTable
      data={rows}
      columns={columns}
      getRowId={(row, index) => `${index}-${JSON.stringify(row)}`}
      caption="Данные ответа ассистента"
      emptyMessage="По запросу нет строк для отображения"
      tableClassName="min-w-[34rem]"
    />
  )
}

function AssistantAnswer({ response }: { response: AiAskResponse }) {
  return (
    <div className="space-y-4">
      <p className="text-[13px] leading-5">{response.answer}</p>

      {response.data.type === 'table' && (
        <AiResponseTable rows={response.data.rows} />
      )}

      {response.sources.length > 0 && (
        <div className="border-border border-t pt-3">
          <div className="text-muted-foreground mb-2 flex items-center gap-1.5 text-xs font-medium">
            <Database className="size-3.5" aria-hidden="true" />
            Источники
          </div>
          <ul className="flex flex-wrap gap-1.5" aria-label="Источники ответа">
            {response.sources.map((source) => (
              <li
                key={source}
                className="border-border bg-muted numeric rounded-md border px-2 py-1 text-xs"
              >
                {source}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function AssistantPage() {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [lastQuestion, setLastQuestion] = useState<string | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const errorRef = useRef<HTMLDivElement>(null)
  const lastAnswerRef = useRef<HTMLElement>(null)
  const messageListRef = useRef<HTMLDivElement>(null)
  const mutation = useMutation({
    mutationFn: (request: AiAskRequest) =>
      apiRequest<AiAskResponse>('/ai/ask', {
        method: 'POST',
        body: request,
      }),
    onSuccess: (response) => {
      setMessages((current) => [
        ...current,
        { id: createMessageId(), role: 'assistant', response },
      ])
      setLastQuestion(null)
    },
  })

  useEffect(() => {
    const list = messageListRef.current
    if (list) list.scrollTop = list.scrollHeight

    const lastMessage = messages.at(-1)
    if (lastMessage?.role === 'assistant') {
      lastAnswerRef.current?.focus({ preventScroll: true })
    }
  }, [messages, mutation.isPending])

  useEffect(() => {
    if (mutation.isError) errorRef.current?.focus()
  }, [mutation.isError])

  function sendQuestion(value: string, appendUserMessage: boolean) {
    const trimmed = value.trim()
    if (!trimmed || mutation.isPending) return

    mutation.reset()
    setLastQuestion(trimmed)
    if (appendUserMessage) {
      setMessages((current) => [
        ...current,
        { id: createMessageId(), role: 'user', text: trimmed },
      ])
    }
    mutation.mutate({ question: trimmed })
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = question
    if (!value.trim()) return

    setQuestion('')
    sendQuestion(value, true)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div
        className="border-border bg-surface text-info flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-[13px] shadow-sm"
        role="status"
      >
        <Sparkles
          className="text-brand-600 mt-0.5 size-4 shrink-0"
          aria-hidden="true"
        />
        <p className="leading-5">
          {isMockMode()
            ? 'Этап 4 · отвечает демо-данными до подключения бэкенда'
            : 'Этап 4 · экспериментальный режим'}
        </p>
      </div>

      <Card className="min-w-0 overflow-hidden">
        <div className="border-border flex flex-col gap-3 border-b p-4 sm:flex-row sm:items-start sm:justify-between sm:px-[18px]">
          <div>
            <div className="flex items-center gap-2">
              <span className="bg-brand-50 text-brand-700 rounded-lg p-2">
                <Bot className="size-4" aria-hidden="true" />
              </span>
              <div>
                <h2 className="text-[15px] leading-5 font-semibold">
                  Чат с ассистентом
                </h2>
                <p className="text-muted-foreground text-xs leading-4">
                  Ответы основаны на доступных агрегатах школы
                </p>
              </div>
            </div>
          </div>
          <StatusBadge status="info" className="self-start">
            <ShieldCheck className="mr-1 size-3.5" aria-hidden="true" />
            Только неперсональные данные
          </StatusBadge>
        </div>

        <div
          ref={messageListRef}
          className="h-[min(55vh,38rem)] min-h-[22rem] space-y-4 overflow-y-auto p-4 sm:p-[18px]"
          role="log"
          aria-live="polite"
          aria-label="История сообщений"
        >
          {messages.length === 0 && !mutation.isPending && (
            <EmptyState
              title="Начните новый диалог"
              message="Спросите об агрегированных показателях. Ассистент покажет текстовый ответ, данные и использованные источники."
              icon={<Bot className="size-5" aria-hidden="true" />}
              className="h-full min-h-72"
            />
          )}

          {messages.map((message, index) => {
            const isLastAnswer =
              message.role === 'assistant' && index === messages.length - 1

            if (message.role === 'user') {
              return (
                <article
                  key={message.id}
                  className="ml-auto max-w-3xl"
                  aria-label="Ваш вопрос"
                >
                  <div className="mb-1.5 flex items-center justify-end gap-1.5 text-xs font-semibold">
                    Вы
                    <UserRound className="size-3.5" aria-hidden="true" />
                  </div>
                  <p className="bg-brand-50 text-brand-900 rounded-xl rounded-tr-sm px-3.5 py-3 text-[13px] leading-5">
                    {message.text}
                  </p>
                </article>
              )
            }

            return (
              <article
                key={message.id}
                ref={isLastAnswer ? lastAnswerRef : undefined}
                tabIndex={-1}
                className="max-w-4xl outline-none"
                aria-label="Ответ ассистента"
                data-assistant-response
              >
                <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold">
                  <Bot className="size-3.5" aria-hidden="true" />
                  Ассистент
                </div>
                <div className="border-border bg-surface rounded-xl rounded-tl-sm border p-3.5">
                  <AssistantAnswer response={message.response} />
                </div>
              </article>
            )
          })}

          {mutation.isPending && (
            <div
              className="border-border max-w-4xl space-y-3 rounded-xl border p-3.5"
              role="status"
              aria-label="Ассистент формирует ответ"
            >
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-4/5" />
              <Skeleton className="h-24 w-full" />
            </div>
          )}

          {mutation.isError && lastQuestion && (
            <div
              ref={errorRef}
              tabIndex={-1}
              className="border-border rounded-lg border outline-none"
            >
              <ErrorState
                message="Не удалось получить ответ ассистента"
                onRetry={() => sendQuestion(lastQuestion, false)}
              />
            </div>
          )}
        </div>

        <form
          className="border-border bg-surface border-t p-4 sm:p-[18px]"
          onSubmit={handleSubmit}
        >
          <label
            className="mb-2 block text-[13px] font-medium"
            htmlFor="assistant-question"
          >
            Вопрос ассистенту
          </label>
          <Textarea
            ref={inputRef}
            id="assistant-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Например, покажи должников в 8-х классах"
            disabled={mutation.isPending}
            aria-describedby="assistant-input-hint"
            className="min-h-20"
          />
          <div className="mt-2.5 flex flex-col gap-2 sm:flex-row sm:items-center">
            <p
              id="assistant-input-hint"
              className="text-muted-foreground mr-auto text-xs leading-4"
            >
              Enter — отправить, Shift + Enter — новая строка
            </p>
            <Button
              type="button"
              variant="outline"
              disabled
              aria-label="Голосовой ввод Soniox — скоро"
            >
              <Mic aria-hidden="true" />
              Soniox · скоро
            </Button>
            <Button
              type="submit"
              disabled={!question.trim() || mutation.isPending}
            >
              <Send aria-hidden="true" />
              {mutation.isPending ? 'Отправляем…' : 'Отправить'}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  )
}
