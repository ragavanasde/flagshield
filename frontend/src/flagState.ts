export type FlagStatePhase =
  | 'loading'
  | 'current'
  | 'pre_run'
  | 'verifying'
  | 'unverified'

export class LatestRequestGate {
  private latestRequest = 0

  begin(): number {
    this.latestRequest += 1
    return this.latestRequest
  }

  invalidate(): void {
    this.latestRequest += 1
  }

  isLatest(request: number): boolean {
    return request === this.latestRequest
  }
}

export function flagStateLabel(enabled: boolean, phase: FlagStatePhase): string {
  if (phase === 'current') return `Current verified: ${enabled ? 'ON' : 'OFF'}`
  if (phase === 'pre_run') return `Pre-run verified: ${enabled ? 'ON' : 'OFF'}`
  if (phase === 'verifying') return 'Current: verifying'
  if (phase === 'unverified') return 'Current: unverified'
  return 'Current: loading'
}

export function flagStateValueIsVerified(phase: FlagStatePhase): boolean {
  return phase === 'current' || phase === 'pre_run'
}
