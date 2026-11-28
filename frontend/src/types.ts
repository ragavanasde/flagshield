export type RunStatus =
  | 'pending'
  | 'running'
  | 'passed'
  | 'completed_with_failures'
  | 'errored'
  | 'restoration_failed'
  | 'cancelled'

export type ConfigurationStatus = 'untested' | 'passed' | 'failed' | 'errored'

export type ExecutionStage =
  | 'untested'
  | 'applying_flags'
  | 'reading_evaluated_states'
  | 'requesting_application'
  | 'evaluating_assertions'
  | 'completed'

export type RecommendationDecision = 'PASS' | 'BLOCK' | 'INCONCLUSIVE' | 'PENDING'

export interface HealthResponse {
  status: string
}

export interface FlagsmithStatus {
  connected: boolean
  environment_id: number
  project_id: number
  environment: string
}

export interface ApprovalTarget {
  environment_id: number
  environment_name: string
  project_id: number
}

export interface ApprovalScope {
  profile: string
  selected_flags: string[]
  planned_configuration_count: number
  target: ApprovalTarget
}

export interface ApprovalAcknowledgement {
  acknowledged: true
  challenge_id: string
  scope: ApprovalScope
}

export interface ApprovalChallenge {
  challenge_id: string
  issued_at: string
  expires_at: string
  scope: ApprovalScope
}

export interface ApprovalEvidence {
  acknowledged_at: string
  scope: ApprovalScope
}

export interface NormalizedFlag {
  feature_id: number
  feature_uuid: string | null
  feature_state_id: number
  name: string
  enabled: boolean
}

export interface FlagsResponse {
  project_id: number
  environment: string
  flags: NormalizedFlag[]
}

export interface AssertionResult {
  field: string
  operator: string
  expected: unknown
  actual: unknown
  passed: boolean
  reason: string | null
}

export interface ConfigurationResult {
  configuration: Record<string, boolean>
  status: ConfigurationStatus
  execution_stage: ExecutionStage
  actual_evaluated_states: Record<string, boolean>
  http_status: number | null
  assertions: AssertionResult[]
  failure_reason: string | null
  response_duration_ms: number | null
}

export interface RestorationStatus {
  attempted: boolean
  verified: boolean
  restored_flags: string[]
  failed_flags: string[]
}

export interface VerifiedEnvironment {
  id: number
  name: string
  project_id: number
}

export interface TestRun {
  run_id: string
  profile: string
  status: RunStatus
  started_at: string | null
  completed_at: string | null
  approval: ApprovalEvidence | null
  verified_environment: VerifiedEnvironment | null
  selected_flags: string[]
  planned_configuration_count: number
  executed_configuration_count: number
  passed_count: number
  failed_count: number
  errored_count: number
  untested_count: number
  configurations: ConfigurationResult[]
  restoration: RestorationStatus
  failure_reason: string | null
}

export interface ReportCounts {
  planned: number
  executed: number
  passed: number
  failed: number
  errored: number
  untested: number
}

export interface Recommendation {
  decision: RecommendationDecision
  reasons: string[]
}

export interface ReportAssertion extends AssertionResult {
  difference: number | null
}

export interface ConfigurationEvidence {
  configuration_index: number
  configuration: Record<string, boolean>
  status: ConfigurationStatus
  execution_stage: ExecutionStage
  actual_evaluated_states: Record<string, boolean>
  http_status: number | null
  response_duration_ms: number | null
  failure_reason: string | null
  assertions: ReportAssertion[]
}

export interface InteractionCandidate {
  conditions: Record<string, boolean>
  matching_tested_configurations: number
  matching_failures: number
  matching_passes: number
  observed_failure_rate: number
  failures_covered: number
  contrasting_configurations_tested: boolean
  unconstrained_flag_states: Record<string, boolean[]>
  supporting_evidence: ConfigurationEvidence[]
}

export interface RiskReport {
  run_id: string
  profile: string
  started_at: string | null
  completed_at: string | null
  approval: ApprovalEvidence | null
  verified_environment: VerifiedEnvironment | null
  selected_flags: string[]
  counts: ReportCounts
  observed_configuration_coverage: number
  observed_application_failure_rate: number | null
  release_recommendation: Recommendation
  suspected_flag_interactions: InteractionCandidate[]
  configuration_evidence: ConfigurationEvidence[]
  execution_duration_ms: number | null
  restoration: RestorationStatus
  recommended_next_steps: string[]
  limitations: string[]
}

export interface ReportSummary {
  run_id: string
  profile: string
  started_at: string | null
  completed_at: string | null
  counts: ReportCounts
  observed_configuration_coverage: number
  release_recommendation: Recommendation
  restoration_verified: boolean
  top_suspected_interaction: InteractionCandidate | null
}

export interface ReportListResponse {
  count: number
  reports: ReportSummary[]
}

export interface ApiErrorBody {
  detail?: string | Array<{ loc?: unknown[]; msg?: string; type?: string }>
}
