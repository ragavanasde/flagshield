import DownloadRounded from '@mui/icons-material/DownloadRounded'
import HistoryRounded from '@mui/icons-material/HistoryRounded'
import RefreshRounded from '@mui/icons-material/RefreshRounded'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  IconButton,
  Stack,
  Tooltip,
  Typography,
} from '@mui/material'

import { api } from '../api'
import { recommendationTone } from '../formatters'
import type { ReportSummary } from '../types'

interface ReportHistoryProps {
  reports: ReportSummary[]
  selectedRunId: string | null
  loading: boolean
  error: string | null
  onSelect: (runId: string) => void
  onRefresh: () => void
}

function formatTimestamp(value: string | null): string {
  if (!value) return 'In progress'
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? 'Unknown time' : parsed.toLocaleString()
}

export function ReportHistory({
  reports,
  selectedRunId,
  loading,
  error,
  onSelect,
  onRefresh,
}: ReportHistoryProps) {
  return (
    <Card component="aside" aria-labelledby="history-heading" sx={{ minWidth: 0, maxWidth: '100%' }}>
      <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
        <Stack direction="row" justifyContent="space-between" alignItems="center" mb={1.5}>
          <Stack direction="row" spacing={1} alignItems="center">
            <HistoryRounded color="primary" />
            <Box>
              <Typography variant="overline" color="primary.light">Session history</Typography>
              <Typography id="history-heading" variant="h2">Recent reports</Typography>
            </Box>
          </Stack>
          <Tooltip title="Refresh report history">
            <span>
              <IconButton onClick={onRefresh} disabled={loading} aria-label="Refresh report history">
                {loading ? <CircularProgress size={18} /> : <RefreshRounded />}
              </IconButton>
            </span>
          </Tooltip>
        </Stack>

        <Typography variant="caption" color="text.secondary" display="block" mb={2}>
          Stored in memory for this backend session. History resets when the backend restarts.
        </Typography>

        {error && <Alert severity="warning" sx={{ mb: 2 }}>{error}</Alert>}
        {!loading && reports.length === 0 && (
          <Box sx={{ py: 3, textAlign: 'center', border: '1px dashed', borderColor: 'divider', borderRadius: 2 }}>
            <Typography variant="body2" color="text.secondary">No reports in this session yet.</Typography>
          </Box>
        )}

        <Stack divider={<Divider flexItem />} sx={{ maxHeight: 410, overflowY: 'auto' }}>
          {reports.map((report) => {
            const decision = report.release_recommendation.decision
            const selected = report.run_id === selectedRunId
            return (
              <Box key={report.run_id} sx={{ py: 1.5 }}>
                <Stack direction="row" justifyContent="space-between" gap={1} alignItems="flex-start">
                  <Box minWidth={0}>
                    <Stack direction="row" spacing={0.75} alignItems="center" mb={0.5}>
                      <Chip label={decision} color={recommendationTone(decision)} size="small" />
                      <Typography variant="caption" color="text.secondary">
                        {report.counts.executed}/{report.counts.planned} tested
                      </Typography>
                    </Stack>
                    <Typography variant="body2" fontWeight={700} noWrap>{report.profile}</Typography>
                    <Typography variant="caption" color="text.secondary">
                      {formatTimestamp(report.completed_at)}
                    </Typography>
                  </Box>
                  <Tooltip title="Download JSON report">
                    <IconButton
                      component="a"
                      href={api.reportExportUrl(report.run_id)}
                      size="small"
                      aria-label={`Download report ${report.run_id}`}
                    >
                      <DownloadRounded fontSize="small" />
                    </IconButton>
                  </Tooltip>
                </Stack>
                <Button
                  size="small"
                  variant={selected ? 'contained' : 'text'}
                  onClick={() => onSelect(report.run_id)}
                  sx={{ mt: 1 }}
                >
                  {selected ? 'Selected' : 'View report'}
                </Button>
              </Box>
            )
          })}
        </Stack>
      </CardContent>
    </Card>
  )
}
