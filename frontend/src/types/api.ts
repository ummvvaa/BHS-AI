export type UserRole = 'owner' | 'commercial' | 'finance' | 'legal'
export type Stream = 'kaz' | 'rus'
export type Module = 'dashboard' | 'commerce' | 'finance' | 'legal' | 'settings'

export type ApiErrorCode =
  | 'unauthorized'
  | 'forbidden'
  | 'not_found'
  | 'validation_error'
  | 'server_error'

export type ApiErrorStatus = 401 | 403 | 404 | 422 | 500

/** Список проблем валидации; v1.1 не фиксирует форму одного элемента. */
export type ApiErrorDetails = readonly unknown[] | null

export interface ApiErrorBody {
  error: {
    code: ApiErrorCode
    message: string
    details?: ApiErrorDetails
  }
}

export interface DateRangeParams {
  from: string
  to: string
}

export interface User {
  id: number
  full_name: string
  role: UserRole
}

export interface LoginRequest {
  login: string
  password: string
}

export interface LoginResponse {
  user: User
}

export type MeResponse = User

export interface LogoutResponse {
  ok: true
}

export interface Period {
  from: string
  to: string
}

export interface OccupancyMatrixItem {
  grade: number
  stream: Stream
  enrolled: number
  capacity: number
  severity?: AlertSeverity
}

export interface Occupancy {
  enrolled: number
  capacity: number
  percent: number
  target: number
  matrix: OccupancyMatrixItem[]
}

export interface DashboardKpis {
  income?: { plan: number; fact: number; currency: 'KZT' }
  receivables?: { amount: number; families: number }
  new_leads?: { count: number; delta_pct: number }
  conversion?: { lead_to_contract_pct: number }
  ad_spend?: { amount: number; cac: number }
}

export interface FunnelStage {
  stage: string
  count: number
  conv_pct: number
  current_count?: number
  is_won?: boolean
  is_lost?: boolean
}

export interface RevenuePoint {
  date: string
  plan: number
  fact: number
}

export type AlertSeverity = 'high' | 'medium' | 'low'

export interface AlertItem {
  type: string
  severity: AlertSeverity
  title: string
  count: number
  link?: string | null
}

export interface DashboardResponse {
  period: Period
  occupancy: Occupancy
  kpis?: DashboardKpis
  funnel?: FunnelStage[]
  revenue_chart?: RevenuePoint[]
  alerts?: AlertItem[]
}

export interface CommerceFunnelStage extends FunnelStage {
  avg_days_in_stage: number
  current_count: number
  is_won: boolean
  is_lost: boolean
}

export interface CommerceFunnelResponse {
  stages: CommerceFunnelStage[]
  basis: string
  period: Period
}

export type ChannelVerdict = 'expensive' | 'effective' | 'free' | 'no_data'

export interface CommerceChannel {
  code: string
  title: string
  leads: number
  contracts: number
  conversion_pct: number
  spend: number | null
  cac: number | null
  verdict: ChannelVerdict
  spend_usd: number
  qual: number
  disqual: number
  other_product: number
  revenue_cohort: number
  roas: number | null
  deals_closed: number
  deals_won_closed: number
  revenue_closed: number
}

export interface ClosedSalesSummary {
  deals: number
  revenue: number
}

export interface OtherProductSales extends ClosedSalesSummary {
  product: string
}

export interface CommerceSalesClosed {
  basis: string
  school: ClosedSalesSummary
  other_products: ClosedSalesSummary & { by_product: OtherProductSales[] }
  unclassified: ClosedSalesSummary
  period: Period
}

export interface CommerceSpendInvariant {
  total_usd: number
  total_kzt: number
  allocated_usd: number
  allocated_kzt: number
  unallocated_usd: number
  unallocated_kzt: number
  camp_usd: number
  unclassified_usd: number
  account_total_usd: number
  reconciliation_diff_usd: number
  impressions: number
  clicks: number
}

export interface CommerceChannelsResponse {
  channels: CommerceChannel[]
  basis: string
  sales_closed: CommerceSalesClosed
  spend_invariant: CommerceSpendInvariant
  fx_note: string | null
  period: Period
}

export interface LossReason {
  reason: string
  count: number
  pct: number
  revenue_lost: number
}

export interface CommerceLossReasonsResponse {
  reasons: LossReason[]
  basis: string
  period: Period
}

export interface ManagerPerformance {
  name: string
  deals: number
  won: number
  conversion_pct: number
  avg_response_min: number | null
  lost: number
  revenue: number
}

export interface CommerceManagersResponse {
  managers: ManagerPerformance[]
  basis: string
  period: Period
}

export interface WorstResponseCase {
  contact: string
  minutes: number
}

export interface ManagerResponseTime {
  name: string
  avg_min: number
}

export interface CommerceResponseTimeResponse {
  avg_first_response_min: number | null
  worst: WorstResponseCase[]
  by_manager: ManagerResponseTime[]
  source_connected: boolean
  source_note: string
  period: Period
}

export interface PlanFact {
  plan: number
  fact: number
}

export interface Receivables {
  amount: number
  families: number
}

export interface CategoryAmount {
  category: string
  amount: number
}

export interface FinanceSummaryResponse {
  income: PlanFact
  expense: PlanFact
  profit: number
  receivables: Receivables
  by_category: {
    income: CategoryAmount[]
    expense: CategoryAmount[]
  }
}

export interface CashflowPoint {
  date: string
  inflow: number
  outflow: number
  balance: number
}

export interface FinanceCashflowResponse {
  series: CashflowPoint[]
}

export type ReminderStatus = 'sent' | 'pending'

export interface DebtItem {
  student: string
  parent: string
  amount: number
  days_overdue: number
  reminder_status: ReminderStatus
}

export interface FinanceDebtsResponse {
  debts: DebtItem[]
}

export interface ClassProfitability {
  grade: number
  stream: Stream
  revenue: number
  allocated_cost: number
  margin: number
  margin_pct: number
}

export interface FinanceProfitabilityResponse {
  classes: ClassProfitability[]
}

export type ContractStatus = 'draft' | 'signing' | 'signed' | 'terminated'

export interface LegalContract {
  student: string
  status: ContractStatus
  valid_until: string
  auto_renew: boolean
}

export interface LegalContractsResponse {
  contracts: LegalContract[]
}

export type LicenseStatus = 'expiring' | 'ok'

export interface LegalLicense {
  title: string
  valid_until: string
  days_left: number
  status: LicenseStatus
}

export interface LegalLicensesResponse {
  licenses: LegalLicense[]
}

export interface LegalConsentsResponse {
  summary: {
    pdn_pct: number
    photo_video_pct: number
  }
}

export type LegalConsentSummary = LegalConsentsResponse['summary']

/**
 * Временная форма до согласования API-контракта с бэкендом. Не является частью
 * утверждённого контракта v1.4.
 */
export interface LegalAuditRecord {
  occurred_at: string
  actor: string
  action: string
  object: string
}

export interface LegalAuditLogResponse {
  events: LegalAuditRecord[]
}

export type ProvisionalIncidentStatus = 'open' | 'in_progress' | 'resolved'

/** Временная форма до согласования API-контракта с бэкендом. */
export interface LegalIncident {
  occurred_at: string
  type: string
  description: string
  responsible: string
  status: ProvisionalIncidentStatus
}

export interface LegalIncidentsResponse {
  incidents: LegalIncident[]
}

export type IntegrationSource =
  | 'amocrm'
  | 'wazzup'
  | 'meta'
  | 'finance'
  | 'soniox'
export type IntegrationStatus = 'connected' | 'not_configured'

export interface Integration {
  source: IntegrationSource
  status: IntegrationStatus
  last_sync: string | null
}

export interface SettingsIntegrationsResponse {
  integrations: Integration[]
}

export interface RoleSettings {
  role: UserRole
  modules: Module[]
}

export interface SettingsRolesResponse {
  roles: RoleSettings[]
}

export type SyncRunStatus = 'running' | 'success' | 'error'

export interface SyncRun {
  source: IntegrationSource
  status: SyncRunStatus
  finished_at: string
  rows_read: number
}

export interface SyncStatusResponse {
  runs: SyncRun[]
}

export interface AiAskRequest {
  question: string
}

export type AiTableRow = Record<string, unknown>

export interface AiAskResponse {
  answer: string
  data: {
    type: 'table'
    rows: AiTableRow[]
  }
  sources: string[]
}
