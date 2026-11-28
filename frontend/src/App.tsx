import InfoOutlined from '@mui/icons-material/InfoOutlined'
import {
  Alert,
  Box,
  Container,
  Link,
  Snackbar,
  Stack,
  Typography,
} from '@mui/material'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { ApiError, api } from './api'
import {
  approvalCanSubmit,
  approvalScopesMatch,
  buildApprovalScope,
} from './approval'
import { ApprovalDialog } from './components/ApprovalDialog'
import { ConnectionHeader } from './components/ConnectionHeader'
import { ReportHistory } from './components/ReportHistory'
import { ResultsDashboard } from './components/ResultsDashboard'
import { RunProgress } from './components/RunProgress'
import { TestConfiguration } from './components/TestConfiguration'
import { isTerminalRunStatus } from './formatters'
import { LatestRequestGate, type FlagStatePhase } from './flagState'
import {
  flagsForProfile,
  PROFILE_CONFIGS,
  type ProfileName,
} from './profiles'
import type {
  FlagsmithStatus,
  NormalizedFlag,
  ApprovalChallenge,
  ReportSummary,
  RiskReport,
  TestRun,
} from './types'

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  return 'An unexpected dashboard error occurred.'
}

export default function App() {
  const [backendAvailable, setBackendAvailable] = useState<boolean | null>(null)
  const [connection, setConnection] = useState<FlagsmithStatus | null>(null)
  const [connectionLoading, setConnectionLoading] = useState(true)
  const [connectionError, setConnectionError] = useState<string | null>(null)
  const [flags, setFlags] = useState<NormalizedFlag[]>([])
  const [flagsLoading, setFlagsLoading] = useState(true)
  const [flagsError, setFlagsError] = useState<string | null>(null)
  const [flagStatePhase, setFlagStatePhase] = useState<FlagStatePhase>('loading')
  const [selectedProfile, setSelectedProfile] = useState<ProfileName>('checkout')
  const [selectedFlags, setSelectedFlags] = useState<string[]>([])

  const [run, setRun] = useState<TestRun | null>(null)
  const [activeRunId, setActiveRunId] = useState<string | null>(null)
  const [runError, setRunError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [approvalPlan, setApprovalPlan] = useState<ApprovalChallenge | null>(null)
  const [approvalLoading, setApprovalLoading] = useState(false)
  const [approvalAcknowledged, setApprovalAcknowledged] = useState(false)

  const [report, setReport] = useState<RiskReport | null>(null)
  const [reportLoading, setReportLoading] = useState(false)
  const [reportError, setReportError] = useState<string | null>(null)
  const [history, setHistory] = useState<ReportSummary[]>([])
  const [historyLoading, setHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const autoSelectedHistory = useRef<string | null>(null)
  const connectionRequestGate = useRef(new LatestRequestGate())

  const loadConnections = useCallback(async (
    signal?: AbortSignal,
    loadingPhase: Extract<FlagStatePhase, 'loading' | 'verifying'> = 'loading',
  ) => {
    const request = connectionRequestGate.current.begin()
    setConnectionLoading(true)
    setFlagsLoading(true)
    setFlagStatePhase(loadingPhase)
    setConnectionError(null)
    setFlagsError(null)

    try {
      const health = await api.health(signal)
      if (!connectionRequestGate.current.isLatest(request)) return
      setBackendAvailable(health.status === 'ok')
    } catch (error) {
      if (
        (error instanceof DOMException && error.name === 'AbortError') ||
        !connectionRequestGate.current.isLatest(request)
      ) return
      setBackendAvailable(false)
      setConnection(null)
      setConnectionError(errorMessage(error))
      setFlagsError('Feature flags cannot be loaded while the backend is unavailable.')
      setFlagStatePhase('unverified')
      setConnectionLoading(false)
      setFlagsLoading(false)
      return
    }

    const [statusResult, flagsResult] = await Promise.allSettled([
      api.flagsmithStatus(signal),
      api.flags(signal),
    ])
    if (signal?.aborted || !connectionRequestGate.current.isLatest(request)) return

    if (statusResult.status === 'fulfilled') {
      setConnection(statusResult.value)
    } else {
      setConnection(null)
      setConnectionError(errorMessage(statusResult.reason))
    }

    if (flagsResult.status === 'fulfilled') {
      const availableFlags = flagsResult.value.flags
      setFlags(availableFlags)
      setFlagStatePhase('current')
      setSelectedFlags((current) => {
        const availableNames = new Set(availableFlags.map((flag) => flag.name))
        const profileNames = new Set(PROFILE_CONFIGS[selectedProfile].flags)
        const preserved = current.filter(
          (name) => availableNames.has(name) && profileNames.has(name),
        )
        if (preserved.length > 0) return preserved
        return flagsForProfile(selectedProfile, availableFlags).map((flag) => flag.name)
      })
    } else {
      setFlagsError(errorMessage(flagsResult.reason))
      setFlagStatePhase('unverified')
    }
    setConnectionLoading(false)
    setFlagsLoading(false)
  }, [selectedProfile])

  const loadHistory = useCallback(async (signal?: AbortSignal) => {
    setHistoryLoading(true)
    setHistoryError(null)
    try {
      const response = await api.reports(signal)
      setHistory(response.reports)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      setHistoryError(errorMessage(error))
      setHistory([])
    } finally {
      if (!signal?.aborted) setHistoryLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void loadConnections(controller.signal)
    void loadHistory(controller.signal)
    return () => controller.abort()
  }, [loadConnections, loadHistory])

  useEffect(() => {
    if (!activeRunId) return undefined

    let disposed = false
    let timer: number | undefined
    let requestController: AbortController | null = null

    const poll = async () => {
      requestController = new AbortController()
      try {
        const nextRun = await api.run(activeRunId, requestController.signal)
        if (disposed) return
        setRun(nextRun)
        setRunError(null)

        if (isTerminalRunStatus(nextRun.status)) {
          setFlagStatePhase('verifying')
          setReportLoading(true)
          setReportError(null)
          try {
            const nextReport = await api.report(activeRunId, requestController.signal)
            if (!disposed) {
              setReport(nextReport)
              setNotice(`Run completed with a ${nextReport.release_recommendation.decision} recommendation.`)
            }
          } catch (error) {
            if (!disposed) setReportError(errorMessage(error))
          } finally {
            if (!disposed) setReportLoading(false)
          }
          if (!disposed) {
            await loadConnections(requestController.signal, 'verifying')
          }
          if (!disposed) {
            setActiveRunId(null)
            void loadHistory()
          }
          return
        }
        timer = window.setTimeout(poll, 1000)
      } catch (error) {
        if (disposed || (error instanceof DOMException && error.name === 'AbortError')) return
        const message = errorMessage(error)
        setRunError(message)
        if (error instanceof ApiError && error.status === 404) {
          setActiveRunId(null)
          setNotice('The active run is no longer available. The backend may have restarted.')
          void loadHistory()
          return
        }
        timer = window.setTimeout(poll, 2000)
      }
    }

    void poll()
    return () => {
      disposed = true
      if (timer !== undefined) window.clearTimeout(timer)
      requestController?.abort()
    }
  }, [activeRunId, loadHistory])

  const runActive = activeRunId !== null || submitting || approvalLoading
  const visibleFlags = useMemo(
    () => flagsForProfile(selectedProfile, flags),
    [flags, selectedProfile],
  )
  const canRun = useMemo(
    () =>
      backendAvailable === true &&
      connection?.connected === true &&
      selectedFlags.length >= 1 &&
      selectedFlags.length <= 6 &&
      !flagsLoading,
    [backendAvailable, connection, flagsLoading, selectedFlags.length],
  )

  const currentApprovalScope = useMemo(
    () => (
      connection?.connected === true
        ? buildApprovalScope(
            selectedProfile,
            selectedFlags,
            2 ** selectedFlags.length,
            connection,
          )
        : null
    ),
    [connection, selectedFlags, selectedProfile],
  )

  const approvalScope = approvalPlan?.scope ?? null

  useEffect(() => {
    if (approvalScope && !approvalScopesMatch(approvalScope, currentApprovalScope)) {
      setApprovalPlan(null)
      setApprovalAcknowledged(false)
      setNotice('Approval was cleared because the selected flags, profile, or verified target changed.')
    }
  }, [approvalScope, currentApprovalScope])

  const toggleFlag = (name: string) => {
    if (runActive) return
    setSelectedFlags((current) =>
      current.includes(name)
        ? current.filter((item) => item !== name)
        : current.length < 6
          ? [...current, name]
          : current,
    )
  }

  const changeProfile = (profile: ProfileName) => {
    if (runActive) return
    setSelectedProfile(profile)
    setSelectedFlags(flagsForProfile(profile, flags).map((flag) => flag.name))
  }

  const requestApproval = async () => {
    if (!canRun || runActive || !currentApprovalScope) return
    setApprovalLoading(true)
    setApprovalAcknowledged(false)
    setRunError(null)
    try {
      const plan = await api.createApproval(selectedProfile, selectedFlags)
      if (!approvalScopesMatch(plan.scope, currentApprovalScope)) {
        throw new ApiError('The verified approval plan changed before it could be reviewed.', 409)
      }
      setApprovalPlan(plan)
    } catch (error) {
      setRunError(errorMessage(error))
      setApprovalPlan(null)
    } finally {
      setApprovalLoading(false)
    }
  }

  const cancelApproval = () => {
    setApprovalPlan(null)
    setApprovalAcknowledged(false)
  }

  const startRun = async (approvedPlan: ApprovalChallenge) => {
    const approvedScope = approvedPlan.scope
    if (
      !canRun ||
      runActive ||
      !approvalCanSubmit(approvedScope, currentApprovalScope, approvalAcknowledged)
    ) {
      cancelApproval()
      return
    }
    cancelApproval()
    setSubmitting(true)
    connectionRequestGate.current.invalidate()
    setFlagStatePhase('pre_run')
    setRunError(null)
    setReportError(null)
    try {
      const started = await api.startRun(
        approvedScope.profile,
        approvedScope.selected_flags,
        {
          acknowledged: true,
          challenge_id: approvedPlan.challenge_id,
          scope: approvedScope,
        },
      )
      setRun(started)
      setReport(null)
      setActiveRunId(started.run_id)
      setNotice('Combination analysis started in the verified Sandbox.')
    } catch (error) {
      setFlagStatePhase('unverified')
      const message =
        error instanceof ApiError && error.status === 409
          ? 'Another analysis is already running. Wait for it to finish and refresh history.'
          : errorMessage(error)
      setRunError(message)
    } finally {
      setSubmitting(false)
    }
  }

  const selectReport = async (runId: string) => {
    setReportLoading(true)
    setReportError(null)
    try {
      const selected = await api.report(runId)
      setReport(selected)
      if (selected.release_recommendation.decision === 'PENDING') {
        const pendingRun = await api.run(runId)
        setRun(pendingRun)
        setActiveRunId(runId)
      }
    } catch (error) {
      setReport(null)
      setReportError(
        error instanceof ApiError && error.status === 404
          ? 'This report is no longer available. The in-memory backend history may have expired.'
          : errorMessage(error),
      )
      void loadHistory()
    } finally {
      setReportLoading(false)
    }
  }

  useEffect(() => {
    const latest = history[0]
    if (
      latest &&
      !report &&
      !run &&
      !activeRunId &&
      !reportLoading &&
      autoSelectedHistory.current !== latest.run_id
    ) {
      autoSelectedHistory.current = latest.run_id
      void selectReport(latest.run_id)
    }
  }, [activeRunId, history, report, reportLoading, run])

  return (
    <Box minHeight="100vh">
      <ConnectionHeader
        backendAvailable={backendAvailable}
        status={connection}
        loading={connectionLoading}
        error={connectionError}
        refreshDisabled={runActive}
        onRefresh={() => void loadConnections()}
      />

      <Container component="main" maxWidth={false} sx={{ maxWidth: 1540, py: { xs: 2.5, md: 3.5 } }}>
        <Stack spacing={2.5}>
          {connectionError && (
            <Alert severity="error" icon={<InfoOutlined />}>
              <strong>Connection verification failed.</strong> {connectionError} Confirm the backend is running on port 8080, then refresh.
            </Alert>
          )}

          <Box>
            <Typography variant="overline" color="primary.light">Release safety workspace</Typography>
            <Typography variant="h1" component="h1" sx={{ fontSize: { xs: '1.75rem', md: '2.15rem' }, mb: 0.75 }}>
              Feature interaction analysis
            </Typography>
            <Typography variant="body2" color="text.secondary" maxWidth={760}>
              Exhaustively test selected Boolean flags against a server-owned application profile, inspect measured regression evidence, and verify Sandbox restoration before release.
            </Typography>
          </Box>

          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(360px, 0.82fr) minmax(440px, 1.18fr)' }, gap: 2.5, minWidth: 0 }}>
            <TestConfiguration
              flags={visibleFlags}
              profile={selectedProfile}
              selected={selectedFlags}
              loading={flagsLoading}
              active={runActive}
              canRun={canRun}
              error={flagsError}
              flagStatePhase={flagStatePhase}
              onToggle={toggleFlag}
              onProfileChange={changeProfile}
              onRun={() => void requestApproval()}
            />
            <RunProgress run={run} pollingError={runError} />
          </Box>

          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', xl: 'minmax(0, 1fr) 330px' }, gap: 2.5, alignItems: 'start', minWidth: 0 }}>
            <ResultsDashboard report={report} loading={reportLoading} error={reportError} />
            <ReportHistory
              reports={history}
              selectedRunId={report?.run_id ?? null}
              loading={historyLoading}
              error={historyError}
              onSelect={(runId) => void selectReport(runId)}
              onRefresh={() => void loadHistory()}
            />
          </Box>
        </Stack>
      </Container>

      <Box component="footer" sx={{ borderTop: '1px solid', borderColor: 'divider', py: 2.5, px: 2, textAlign: 'center' }}>
        <Typography variant="caption" color="text.secondary">
          FlagShield provides evidence-based recommendations only. It does not deploy or modify Production.{' '}
          <Link href="/docs" color="primary.light" underline="hover">Backend API</Link>
        </Typography>
      </Box>

      <Snackbar
        open={notice !== null}
        autoHideDuration={5000}
        onClose={() => setNotice(null)}
        message={notice}
      />
      <ApprovalDialog
        scope={approvalScope}
        acknowledged={approvalAcknowledged}
        onAcknowledgedChange={setApprovalAcknowledged}
        onCancel={cancelApproval}
        onApprove={() => {
          if (approvalPlan) void startRun(approvalPlan)
        }}
      />
    </Box>
  )
}
