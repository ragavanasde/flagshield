import type {
  ApiErrorBody,
  ApprovalAcknowledgement,
  ApprovalChallenge,
  FlagsResponse,
  FlagsmithStatus,
  HealthResponse,
  ReportListResponse,
  RiskReport,
  TestRun,
} from './types'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...init.headers,
      },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error
    }
    throw new ApiError('The FlagShield backend is unavailable.', 0)
  }

  if (!response.ok) {
    let message = `Request failed with HTTP ${response.status}.`
    try {
      const body = (await response.json()) as ApiErrorBody
      if (typeof body.detail === 'string') {
        message = body.detail
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg
      }
    } catch {
      // Keep the sanitized HTTP message when the error body is not JSON.
    }
    throw new ApiError(message, response.status)
  }
  return (await response.json()) as T
}

export const api = {
  health: (signal?: AbortSignal) =>
    requestJson<HealthResponse>('/health', { signal }),
  flagsmithStatus: (signal?: AbortSignal) =>
    requestJson<FlagsmithStatus>('/api/flagsmith/status', { signal }),
  flags: (signal?: AbortSignal) =>
    requestJson<FlagsResponse>('/api/flagsmith/flags', { signal }),
  createApproval: (profile: string, flags: string[], signal?: AbortSignal) =>
    requestJson<ApprovalChallenge>('/api/tests/approval', {
      method: 'POST',
      signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile, flags }),
    }),
  startRun: (
    profile: string,
    flags: string[],
    approval: ApprovalAcknowledgement,
    signal?: AbortSignal,
  ) =>
    requestJson<TestRun>('/api/tests/run', {
      method: 'POST',
      signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profile, flags, approval }),
    }),
  run: (runId: string, signal?: AbortSignal) =>
    requestJson<TestRun>(`/api/tests/runs/${encodeURIComponent(runId)}`, {
      signal,
    }),
  reports: (signal?: AbortSignal) =>
    requestJson<ReportListResponse>('/api/reports', { signal }),
  report: (runId: string, signal?: AbortSignal) =>
    requestJson<RiskReport>(`/api/reports/${encodeURIComponent(runId)}`, {
      signal,
    }),
  reportExportUrl: (runId: string) =>
    `/api/reports/${encodeURIComponent(runId)}/export`,
}
