import auth from '../mocks/auth.json'
import aiAsk from '../mocks/ai.ask.json'
import commerceChannels from '../mocks/commerce.channels.json'
import commerceFunnel from '../mocks/commerce.funnel.json'
import commerceLossReasons from '../mocks/commerce.loss-reasons.json'
import commerceManagers from '../mocks/commerce.managers.json'
import commerceResponseTime from '../mocks/commerce.response-time.json'
import dashboard from '../mocks/dashboard.json'
import financeCashflow from '../mocks/finance.cashflow.json'
import financeDebts from '../mocks/finance.debts.json'
import financeProfitability from '../mocks/finance.profitability.json'
import financeSummary from '../mocks/finance.summary.json'
import legalConsents from '../mocks/legal.consents.json'
import legalAuditLog from '../mocks/legal.audit-log.json'
import legalContracts from '../mocks/legal.contracts.json'
import legalIncidents from '../mocks/legal.incidents.json'
import legalLicenses from '../mocks/legal.licenses.json'
import settingsIntegrations from '../mocks/settings.integrations.json'
import settingsRoles from '../mocks/settings.roles.json'
import syncStatus from '../mocks/sync.status.json'
import type { LoginRequest, LoginResponse, User, UserRole } from '@/types/api'

const mockUsers = auth.users as Record<UserRole, User>
const mockRoleStorageKey = 'bhs-ai-mock-role'

const mockResponses: Record<string, unknown> = {
  'POST /api/ai/ask': aiAsk,
  'GET /api/dashboard': dashboard,
  'GET /api/commerce/funnel': commerceFunnel,
  'GET /api/commerce/channels': commerceChannels,
  'GET /api/commerce/loss-reasons': commerceLossReasons,
  'GET /api/commerce/managers': commerceManagers,
  'GET /api/commerce/response-time': commerceResponseTime,
  'GET /api/finance/summary': financeSummary,
  'GET /api/finance/cashflow': financeCashflow,
  'GET /api/finance/debts': financeDebts,
  'GET /api/finance/profitability': financeProfitability,
  'GET /api/legal/contracts': legalContracts,
  'GET /api/legal/audit-log': legalAuditLog,
  'GET /api/legal/incidents': legalIncidents,
  'GET /api/legal/licenses': legalLicenses,
  'GET /api/legal/consents': legalConsents,
  'GET /api/settings/integrations': settingsIntegrations,
  'GET /api/settings/roles': settingsRoles,
  'GET /api/sync/status': syncStatus,
}

function mockLogin(body: unknown): LoginResponse {
  const role = (body as Partial<LoginRequest> | undefined)?.login
  const user = role ? mockUsers[role as UserRole] : undefined
  const selectedUser = user ?? mockUsers.owner

  localStorage.setItem(mockRoleStorageKey, selectedUser.role)

  return { user: structuredClone(selectedUser) }
}

function mockCurrentUser(): User {
  const role = localStorage.getItem(mockRoleStorageKey) as UserRole | null

  return structuredClone((role && mockUsers[role]) || mockUsers.owner)
}

function mockLogout(): { ok: true } {
  localStorage.removeItem(mockRoleStorageKey)

  return { ok: true }
}

export function getMockResponse<T>(
  path: string,
  method: string,
  body?: unknown,
): T {
  const pathname = new URL(path, 'http://mock.local').pathname
  const key = `${method.toUpperCase()} ${pathname}`

  if (key === 'POST /api/auth/login') return mockLogin(body) as T
  if (key === 'GET /api/auth/me') return mockCurrentUser() as T
  if (key === 'POST /api/auth/logout') return mockLogout() as T

  if (!(key in mockResponses)) {
    throw new Error(`Для запроса ${key} не найден мок`)
  }

  return structuredClone(mockResponses[key]) as T
}
