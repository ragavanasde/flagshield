import FactCheckRounded from '@mui/icons-material/FactCheckRounded'
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  Stack,
  Typography,
} from '@mui/material'

import type { ApprovalScope } from '../types'

interface ApprovalDialogProps {
  scope: ApprovalScope | null
  acknowledged: boolean
  onAcknowledgedChange: (checked: boolean) => void
  onCancel: () => void
  onApprove: () => void
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="body2" fontWeight={650}>{children}</Typography>
    </Box>
  )
}

export function ApprovalDialog({
  scope,
  acknowledged,
  onAcknowledgedChange,
  onCancel,
  onApprove,
}: ApprovalDialogProps) {
  return (
    <Dialog
      open={scope !== null}
      onClose={onCancel}
      fullWidth
      maxWidth="sm"
      aria-labelledby="approval-dialog-title"
    >
      <DialogTitle id="approval-dialog-title">
        <Stack direction="row" spacing={1} alignItems="center">
          <FactCheckRounded color="primary" />
          <span>Approve Sandbox analysis</span>
        </Stack>
      </DialogTitle>
      {scope && (
        <>
          <DialogContent dividers>
            <Stack spacing={2}>
              <Alert severity="success">
                Verified target: <strong>{scope.target.environment_name}</strong> environment
              </Alert>

              <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)' }, gap: 1.5 }}>
                <Detail label="Verified Sandbox environment">
                  {scope.target.environment_name} (ID {scope.target.environment_id})
                </Detail>
                <Detail label="Project identifier">{scope.target.project_id}</Detail>
                <Detail label="Selected test profile">{scope.profile}</Detail>
                <Detail label="Planned combinations">{scope.planned_configuration_count}</Detail>
              </Box>

              <Divider />
              <Box>
                <Typography variant="caption" color="text.secondary">Selected feature flags</Typography>
                <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap" mt={0.5}>
                  {scope.selected_flags.map((flag) => (
                    <Chip key={flag} label={flag} size="small" variant="outlined" />
                  ))}
                </Stack>
              </Box>

              <Stack spacing={1.25}>
                <Detail label="Temporary mutation operations">
                  Apply every ON/OFF combination to only the selected Sandbox flags.
                </Detail>
                <Detail label="Independent application assertions">
                  Exercise the server-owned checkout profile and validate HTTP status and payable total independently from the demo implementation.
                </Detail>
                <Detail label="Automatic restoration and verification">
                  Snapshot original values, restore them after every outcome, and verify fresh evaluated states before completion.
                </Detail>
                <Detail label="Production and Development protection">
                  The backend rejects every target not named exactly Sandbox and verifies its project and environment identifiers again before mutation.
                </Detail>
              </Stack>

              <Alert severity="warning">
                This acknowledgement authorizes temporary changes only within the execution scope shown above. It is not identity evidence.
              </Alert>
              <FormControlLabel
                control={(
                  <Checkbox
                    checked={acknowledged}
                    onChange={(event) => onAcknowledgedChange(event.target.checked)}
                  />
                )}
                label="I explicitly authorize these temporary Sandbox mutations and the automatic test execution."
              />
            </Stack>
          </DialogContent>
          <DialogActions sx={{ px: 3, py: 2 }}>
            <Button onClick={onCancel}>Cancel</Button>
            <Button variant="contained" onClick={onApprove} disabled={!acknowledged}>
              Approve and run
            </Button>
          </DialogActions>
        </>
      )}
    </Dialog>
  )
}
