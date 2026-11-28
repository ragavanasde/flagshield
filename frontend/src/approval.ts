import type { ApprovalScope, FlagsmithStatus } from './types'

export function buildApprovalScope(
  profile: string,
  selectedFlags: string[],
  plannedConfigurationCount: number,
  target: FlagsmithStatus,
): ApprovalScope {
  return {
    profile,
    selected_flags: [...selectedFlags],
    planned_configuration_count: plannedConfigurationCount,
    target: {
      environment_id: target.environment_id,
      environment_name: target.environment,
      project_id: target.project_id,
    },
  }
}

export function approvalScopesMatch(
  approved: ApprovalScope | null,
  current: ApprovalScope | null,
): boolean {
  if (!approved || !current) return false
  return (
    approved.profile === current.profile &&
    approved.planned_configuration_count === current.planned_configuration_count &&
    approved.target.environment_id === current.target.environment_id &&
    approved.target.environment_name === current.target.environment_name &&
    approved.target.project_id === current.target.project_id &&
    approved.selected_flags.length === current.selected_flags.length &&
    approved.selected_flags.every((flag, index) => flag === current.selected_flags[index])
  )
}

export function approvalCanSubmit(
  approved: ApprovalScope | null,
  current: ApprovalScope | null,
  explicitlyAcknowledged: boolean,
): boolean {
  return explicitlyAcknowledged && approvalScopesMatch(approved, current)
}
