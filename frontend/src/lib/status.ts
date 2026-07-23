import type { AlertSeverity, UserRole } from '@/types/api'

export type UiStatus = 'ok' | 'warning' | 'danger' | 'info'

const severityToStatus: Record<AlertSeverity, UiStatus> = {
  high: 'danger',
  medium: 'warning',
  low: 'ok',
}

/** Преобразует severity из API в независимые от бренда статусы интерфейса. */
export function toUiStatus(severity: AlertSeverity): UiStatus {
  return severityToStatus[severity]
}

export type PiiContext =
  | 'commerce-response-time'
  | 'finance-debts'
  | 'legal-contracts'

/**
 * owner получает полные PII всегда. Для остальных ролей PII маскируется,
 * кроме законных данных своего модуля: finance — должники, legal — договоры.
 * Маскировку выполняет бэкенд; это правило нужно фронту только для отображения.
 */
export function canViewFullPii(role: UserRole, context: PiiContext): boolean {
  return (
    role === 'owner' ||
    (role === 'finance' && context === 'finance-debts') ||
    (role === 'legal' && context === 'legal-contracts')
  )
}

/**
 * Защитная маска для PII в интерфейсе. Бэкенд остаётся основным местом
 * маскирования, но фронт не покажет полный телефон роли без доступа.
 */
export function phoneForRole(
  phone: string,
  role: UserRole,
  context: PiiContext,
): string {
  if (canViewFullPii(role, context) || phone.includes('•')) return phone

  const visibleStart = phone.slice(0, 5)
  const visibleEnd = phone.slice(-2)
  const hiddenLength = Math.max(0, phone.length - 7)

  return `${visibleStart}${'•'.repeat(hiddenLength)}${visibleEnd}`
}
