import type {
  ConfigurationResult,
  RecommendationDecision,
  RunStatus,
} from './types'

const TERMINAL_STATUSES: ReadonlySet<RunStatus> = new Set([
  'passed',
  'completed_with_failures',
  'errored',
  'restoration_failed',
  'cancelled',
])

export function isTerminalRunStatus(status: RunStatus): boolean {
  return TERMINAL_STATUSES.has(status)
}

export function plannedCombinationCount(selectedCount: number): number {
  return selectedCount >= 1 && selectedCount <= 6 ? 2 ** selectedCount : 0
}

export function progressPercentage(executed: number, planned: number): number {
  if (planned <= 0) return 0
  return Math.min(100, Math.max(0, Math.round((executed / planned) * 100)))
}

export function formatDuration(milliseconds: number | null): string {
  if (milliseconds === null || !Number.isFinite(milliseconds)) return '—'
  if (milliseconds < 1000) return `${Math.round(milliseconds)} ms`
  return `${(milliseconds / 1000).toFixed(1)} s`
}

export function formatValue(value: unknown, field?: string): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? 'ON' : 'OFF'
  if (
    typeof value === 'number' &&
    field &&
    /(subtotal|discount|shipping|payable|total|charge)/i.test(field)
  ) {
    return `${value} minor units`
  }
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export function humanize(value: string): string {
  return value
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function recommendationTone(
  decision: RecommendationDecision,
): 'success' | 'error' | 'warning' | 'info' {
  if (decision === 'PASS') return 'success'
  if (decision === 'BLOCK') return 'error'
  if (decision === 'INCONCLUSIVE') return 'warning'
  return 'info'
}

export function currentConfiguration(
  configurations: ConfigurationResult[],
): ConfigurationResult | undefined {
  return configurations.find(
    (item) => item.status === 'untested' && item.execution_stage !== 'untested',
  )
}
