import DownloadRounded from '@mui/icons-material/DownloadRounded'
import FactCheckRounded from '@mui/icons-material/FactCheckRounded'
import RestoreRounded from '@mui/icons-material/RestoreRounded'
import WarningAmberRounded from '@mui/icons-material/WarningAmberRounded'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Divider,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from '@mui/material'

import { api } from '../api'
import {
  formatDuration,
  formatValue,
  humanize,
  recommendationTone,
} from '../formatters'
import type {
  ConfigurationEvidence,
  InteractionCandidate,
  RiskReport,
} from '../types'

interface ResultsDashboardProps {
  report: RiskReport | null
  loading: boolean
  error: string | null
}

function StatusChip({ status }: { status: ConfigurationEvidence['status'] }) {
  const color =
    status === 'passed'
      ? 'success'
      : status === 'failed'
        ? 'error'
        : status === 'errored'
          ? 'warning'
          : 'default'
  return <Chip label={humanize(status)} color={color} size="small" variant="outlined" />
}

function InteractionCard({ interaction, rank }: { interaction: InteractionCandidate; rank: number }) {
  return (
    <Box sx={{ p: 2, border: '1px solid', borderColor: 'divider', borderRadius: 2 }}>
      <Stack direction="row" justifyContent="space-between" alignItems="flex-start" gap={2} mb={1.5}>
        <Box>
          <Typography variant="caption" color="primary.light" fontWeight={750}>RANK {rank}</Typography>
          <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap" mt={0.5}>
            {Object.entries(interaction.conditions).map(([name, enabled]) => (
              <Chip key={name} label={`${name}=${enabled ? 'ON' : 'OFF'}`} size="small" color="info" />
            ))}
          </Stack>
        </Box>
        <Typography variant="h2" color={interaction.observed_failure_rate === 1 ? 'error.main' : 'warning.main'}>
          {Math.round(interaction.observed_failure_rate * 100)}% failed
        </Typography>
      </Stack>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', sm: 'repeat(4, 1fr)' }, gap: 1 }}>
        {[
          ['Matching tests', interaction.matching_tested_configurations],
          ['Failed', interaction.matching_failures],
          ['Passed', interaction.matching_passes],
          ['Contrasts tested', interaction.contrasting_configurations_tested ? 'Yes' : 'No'],
        ].map(([label, value]) => (
          <Box key={String(label)}>
            <Typography variant="caption" color="text.secondary">{label}</Typography>
            <Typography fontWeight={750}>{value}</Typography>
          </Box>
        ))}
      </Box>
      {Object.keys(interaction.unconstrained_flag_states).length > 0 && (
        <Typography variant="caption" color="text.secondary" display="block" mt={1.5}>
          Other tested states:{' '}
          {Object.entries(interaction.unconstrained_flag_states)
            .map(([name, states]) => `${name}=${states.map((state) => (state ? 'ON' : 'OFF')).join('/')}`)
            .join(' · ')}
        </Typography>
      )}
    </Box>
  )
}

function ConfigurationMatrix({ report }: { report: RiskReport }) {
  return (
    <TableContainer sx={{ border: '1px solid', borderColor: 'divider', borderRadius: 2, width: '100%', maxWidth: '100%', overflowX: 'auto' }}>
      <Table size="small" aria-label="Tested feature flag configuration matrix">
        <TableHead>
          <TableRow>
            <TableCell>#</TableCell>
            {report.selected_flags.map((flag) => <TableCell key={flag}>{flag}</TableCell>)}
            <TableCell>Status</TableCell>
            <TableCell>Expected</TableCell>
            <TableCell>Actual</TableCell>
            <TableCell>HTTP</TableCell>
            <TableCell>Duration</TableCell>
            <TableCell>Evidence</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {report.configuration_evidence.map((configuration) => {
            const primaryAssertion = configuration.assertions.find((item) => item.field !== '$status')
            return (
              <TableRow
                key={configuration.configuration_index}
                sx={{
                  bgcolor: configuration.status === 'failed' ? 'rgba(251, 113, 133, 0.07)' : undefined,
                  '&:last-child td': { borderBottom: 0 },
                }}
              >
                <TableCell>{configuration.configuration_index + 1}</TableCell>
                {report.selected_flags.map((flag) => (
                  <TableCell key={flag}>
                    <Chip
                      label={configuration.configuration[flag] ? 'ON' : 'OFF'}
                      size="small"
                      color={configuration.configuration[flag] ? 'info' : 'default'}
                      variant="outlined"
                    />
                  </TableCell>
                ))}
                <TableCell><StatusChip status={configuration.status} /></TableCell>
                <TableCell>{formatValue(primaryAssertion?.expected, primaryAssertion?.field)}</TableCell>
                <TableCell sx={{ color: primaryAssertion?.passed === false ? 'error.light' : undefined, fontWeight: 700 }}>
                  {formatValue(primaryAssertion?.actual, primaryAssertion?.field)}
                </TableCell>
                <TableCell>{configuration.http_status ?? '—'}</TableCell>
                <TableCell>{formatDuration(configuration.response_duration_ms)}</TableCell>
                <TableCell sx={{ minWidth: 190 }}>
                  <Box component="details">
                    <Typography component="summary" variant="caption" sx={{ cursor: 'pointer', color: 'primary.light' }}>
                      {configuration.assertions.length} assertions
                    </Typography>
                    <Stack spacing={1} mt={1}>
                      {configuration.assertions.map((assertion) => (
                        <Box key={`${configuration.configuration_index}-${assertion.field}`}>
                          <Typography variant="caption" fontWeight={750}>{assertion.field}</Typography>
                          <Typography variant="caption" display="block" color="text.secondary">
                            Expected {formatValue(assertion.expected, assertion.field)} · Actual {formatValue(assertion.actual, assertion.field)}
                            {assertion.difference !== null ? ` · Difference ${assertion.difference} minor units` : ''}
                          </Typography>
                          {assertion.reason && <Typography variant="caption" color="error.light">{assertion.reason}</Typography>}
                        </Box>
                      ))}
                    </Stack>
                  </Box>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </TableContainer>
  )
}

export function ResultsDashboard({ report, loading, error }: ResultsDashboardProps) {
  if (loading) {
    return (
      <Card><CardContent><Typography variant="body2" mb={1}>Loading report evidence…</Typography><LinearProgress /></CardContent></Card>
    )
  }
  if (error) return <Alert severity="error">{error}</Alert>
  if (!report) {
    return (
      <Card component="section">
        <CardContent sx={{ py: 5, textAlign: 'center' }}>
          <FactCheckRounded color="disabled" sx={{ fontSize: 42, mb: 1 }} />
          <Typography variant="h2" mb={1}>No report selected</Typography>
          <Typography variant="body2" color="text.secondary">
            Run an analysis or choose a report from session history to inspect release evidence.
          </Typography>
        </CardContent>
      </Card>
    )
  }

  const recommendation = report.release_recommendation
  const restorationSafe = report.restoration.verified && report.restoration.failed_flags.length === 0

  return (
    <Stack component="section" spacing={2.5} aria-label="Risk analysis results" sx={{ minWidth: 0, maxWidth: '100%' }}>
      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'repeat(2, 1fr)', md: 'repeat(4, 1fr)' }, gap: 1.5 }}>
        {[
          ['Executed', `${report.counts.executed}/${report.counts.planned}`],
          ['Passed', report.counts.passed],
          ['Regressions', report.counts.failed],
          ['Coverage', `${Math.round(report.observed_configuration_coverage * 100)}%`],
        ].map(([label, value]) => (
          <Card key={String(label)}><CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
            <Typography variant="caption" color="text.secondary">{label}</Typography>
            <Typography variant="h1" color={label === 'Regressions' && Number(value) > 0 ? 'error.main' : 'text.primary'}>{value}</Typography>
          </CardContent></Card>
        ))}
      </Box>

      <Card>
        <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
          <Typography variant="overline" color="primary.light">Developer productivity</Typography>
          <Typography variant="h2" mb={1.5}>Automated execution evidence</Typography>
          <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '180px 180px minmax(0, 1fr)' }, gap: 2 }}>
            <Box>
              <Typography variant="caption" color="text.secondary">Configurations executed automatically</Typography>
              <Typography variant="h1">{report.counts.executed}</Typography>
            </Box>
            <Box>
              <Typography variant="caption" color="text.secondary">Measured execution duration</Typography>
              <Typography variant="h1">{formatDuration(report.execution_duration_ms)}</Typography>
            </Box>
            <Box>
              <Typography variant="caption" color="text.secondary">Manual work replaced</Typography>
              <Typography variant="body2">
                Enumerating combinations, temporarily toggling selected flags, checking evaluated states,
                calling the application, evaluating assertions, restoring original values, verifying
                restoration, and compiling release evidence.
              </Typography>
            </Box>
          </Box>
          {report.approval && (
            <Alert severity="info" sx={{ mt: 2 }}>
              Approved scope acknowledged by the server at {new Date(report.approval.acknowledged_at).toLocaleString()}:
              {' '}{report.approval.scope.profile}, {report.approval.scope.selected_flags.join(', ')},
              {' '}{report.approval.scope.planned_configuration_count} combinations,
              {' '}Project {report.approval.scope.target.project_id} / {report.approval.scope.target.environment_name}.
              No user identity is asserted by this record.
            </Alert>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
          <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" gap={2} alignItems={{ sm: 'flex-start' }}>
            <Box>
              <Typography variant="overline" color="primary.light">Release recommendation</Typography>
              <Stack direction="row" spacing={1} alignItems="center" mb={1}>
                {recommendation.decision === 'BLOCK' && <WarningAmberRounded color="error" />}
                <Typography variant="h1" color={`${recommendationTone(recommendation.decision)}.main`}>
                  {recommendation.decision}
                </Typography>
              </Stack>
              {recommendation.reasons.map((reason) => (
                <Typography key={reason} variant="body2" color="text.secondary" mb={0.5}>• {reason}</Typography>
              ))}
            </Box>
            <Button
              component="a"
              href={api.reportExportUrl(report.run_id)}
              variant="outlined"
              startIcon={<DownloadRounded />}
            >
              Export JSON
            </Button>
          </Stack>
          <Alert severity="info" sx={{ mt: 2 }}>
            This recommendation applies only to the tested flags, profile, input, environment, and execution time.
          </Alert>
        </CardContent>
      </Card>

      <Card>
        <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
          <Typography variant="overline" color="primary.light">Configuration evidence</Typography>
          <Typography variant="h2" mb={0.75}>Observed results matrix</Typography>
          <Typography variant="body2" color="text.secondary" mb={2}>
            Monetary assertion values are displayed in integer minor units.
          </Typography>
          <ConfigurationMatrix report={report} />
        </CardContent>
      </Card>

      <Box sx={{ display: 'grid', gridTemplateColumns: { xs: 'minmax(0, 1fr)', lg: 'minmax(0, 1.6fr) minmax(300px, 0.7fr)' }, gap: 2.5, minWidth: 0 }}>
        <Card>
          <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
            <Typography variant="overline" color="primary.light">Evidence analysis</Typography>
            <Typography variant="h2" mb={0.75}>Suspected flag interactions</Typography>
            <Typography variant="body2" color="text.secondary" mb={2}>
              Ranked associations from observed configurations—not proven source-code causes.
            </Typography>
            {report.suspected_flag_interactions.length === 0 ? (
              <Alert severity="success">No failed-configuration interaction pattern was observed.</Alert>
            ) : (
              <Stack spacing={1.5}>
                {report.suspected_flag_interactions.map((interaction, index) => (
                  <InteractionCard key={JSON.stringify(interaction.conditions)} interaction={interaction} rank={index + 1} />
                ))}
              </Stack>
            )}
          </CardContent>
        </Card>

        <Stack spacing={2.5}>
          <Card>
            <CardContent sx={{ p: 2.5 }}>
              <Stack direction="row" spacing={1} alignItems="center" mb={1.5}>
                <RestoreRounded color={restorationSafe ? 'success' : 'error'} />
                <Typography variant="h2">Sandbox restoration</Typography>
              </Stack>
              <Alert severity={restorationSafe ? 'success' : 'error'}>
                {restorationSafe
                  ? 'Original Sandbox configuration was restored and verified.'
                  : 'Restoration failed or remains unverified. Do not treat the environment as safe.'}
              </Alert>
              {report.restoration.failed_flags.length > 0 && (
                <Typography variant="caption" color="error.light" display="block" mt={1}>
                  Failed flags: {report.restoration.failed_flags.join(', ')}
                </Typography>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardContent sx={{ p: 2.5 }}>
              <Typography variant="h2" mb={1.5}>Recommended next steps</Typography>
              <Stack spacing={1} divider={<Divider flexItem />}>
                {report.recommended_next_steps.map((step, index) => (
                  <Typography key={step} variant="body2"><strong>{index + 1}.</strong> {step}</Typography>
                ))}
              </Stack>
            </CardContent>
          </Card>
        </Stack>
      </Box>
    </Stack>
  )
}
