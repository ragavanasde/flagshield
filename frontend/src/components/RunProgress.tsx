import RestoreRounded from '@mui/icons-material/RestoreRounded'
import {
  Alert,
  Box,
  Card,
  CardContent,
  Chip,
  LinearProgress,
  Stack,
  Typography,
} from '@mui/material'
import { useEffect, useMemo, useState } from 'react'

import {
  currentConfiguration,
  formatDuration,
  humanize,
  isTerminalRunStatus,
  progressPercentage,
} from '../formatters'
import type { TestRun } from '../types'

interface RunProgressProps {
  run: TestRun | null
  pollingError: string | null
}

function elapsedMilliseconds(run: TestRun, now: number): number | null {
  if (!run.started_at) return null
  const start = Date.parse(run.started_at)
  const end = run.completed_at ? Date.parse(run.completed_at) : now
  return Number.isFinite(start) && Number.isFinite(end) ? Math.max(0, end - start) : null
}

export function RunProgress({ run, pollingError }: RunProgressProps) {
  const [now, setNow] = useState(Date.now())
  const terminal = run ? isTerminalRunStatus(run.status) : false

  useEffect(() => {
    if (!run || terminal) return undefined
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [run, terminal])

  const activeConfiguration = useMemo(
    () => (run ? currentConfiguration(run.configurations) : undefined),
    [run],
  )

  if (!run) {
    return (
      <Card component="section" aria-labelledby="execution-heading">
        <CardContent sx={{ p: { xs: 2, md: 2.5 }, minHeight: 240, display: 'grid', placeItems: 'center' }}>
          <Box textAlign="center" maxWidth={420}>
            <Typography id="execution-heading" variant="h2" mb={1}>Execution monitor</Typography>
            <Typography color="text.secondary" variant="body2">
              Start an analysis to see real configuration progress, execution stages, and restoration status.
            </Typography>
          </Box>
        </CardContent>
      </Card>
    )
  }

  const percentage = progressPercentage(
    run.executed_configuration_count,
    run.planned_configuration_count,
  )

  return (
    <Card component="section" aria-labelledby="execution-heading">
      <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
        <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={2} mb={2}>
          <Box>
            <Typography variant="overline" color="primary.light">Live execution</Typography>
            <Typography id="execution-heading" variant="h2">
              {run.executed_configuration_count} of {run.planned_configuration_count} configurations
            </Typography>
          </Box>
          <Chip
            label={humanize(run.status)}
            color={
              run.status === 'passed'
                ? 'success'
                : run.status === 'completed_with_failures' || run.status === 'errored' || run.status === 'restoration_failed'
                  ? 'error'
                  : 'info'
            }
            variant="outlined"
          />
        </Stack>

        <Stack direction="row" justifyContent="space-between" mb={0.75}>
          <Typography variant="body2" color="text.secondary">Actual progress</Typography>
          <Typography variant="body2" fontWeight={700}>{percentage}%</Typography>
        </Stack>
        <LinearProgress
          variant="determinate"
          value={percentage}
          aria-label={`${percentage}% of configurations executed`}
          sx={{ height: 8, borderRadius: 5, mb: 2.5 }}
        />

        <Box
          sx={{
            display: 'grid',
            gridTemplateColumns: { xs: 'repeat(2, 1fr)', sm: 'repeat(5, 1fr)' },
            gap: 1,
            mb: 2.5,
          }}
        >
          {[
            ['Passed', run.passed_count, 'success.main'],
            ['Failed', run.failed_count, 'error.main'],
            ['Errored', run.errored_count, 'warning.main'],
            ['Untested', run.untested_count, 'text.secondary'],
            ['Elapsed', formatDuration(elapsedMilliseconds(run, now)), 'text.primary'],
          ].map(([label, value, color]) => (
            <Box key={String(label)} sx={{ p: 1.25, border: '1px solid', borderColor: 'divider', borderRadius: 1.5 }}>
              <Typography variant="caption" color="text.secondary">{label}</Typography>
              <Typography fontWeight={750} color={String(color)}>{value}</Typography>
            </Box>
          ))}
        </Box>

        {activeConfiguration && (
          <Box sx={{ p: 1.5, bgcolor: 'rgba(56, 189, 248, 0.07)', border: '1px solid rgba(56, 189, 248, 0.2)', borderRadius: 1.5, mb: 2 }}>
            <Typography variant="caption" color="primary.light" fontWeight={700}>CURRENT STAGE</Typography>
            <Typography variant="body2" fontWeight={700} mb={0.75}>{humanize(activeConfiguration.execution_stage)}</Typography>
            <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap">
              {Object.entries(activeConfiguration.configuration).map(([name, enabled]) => (
                <Chip key={name} label={`${name}=${enabled ? 'ON' : 'OFF'}`} size="small" variant="outlined" />
              ))}
            </Stack>
          </Box>
        )}

        <Stack direction="row" spacing={1} alignItems="center">
          <RestoreRounded color={run.restoration.verified ? 'success' : terminal ? 'error' : 'disabled'} />
          <Box>
            <Typography variant="body2" fontWeight={700}>
              {run.restoration.verified
                ? 'Original Sandbox state restored and verified'
                : terminal
                  ? 'Sandbox restoration is not verified'
                  : 'Restoration verification will complete before the run finishes'}
            </Typography>
            <Typography variant="caption" color="text.secondary">Run ID: {run.run_id}</Typography>
          </Box>
        </Stack>

        {run.failure_reason && <Alert severity="warning" sx={{ mt: 2 }}>{run.failure_reason}</Alert>}
        {pollingError && <Alert severity="error" sx={{ mt: 2 }}>{pollingError}</Alert>}
      </CardContent>
    </Card>
  )
}
