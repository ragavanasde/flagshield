import PlayArrowRounded from '@mui/icons-material/PlayArrowRounded'
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  Divider,
  FormControlLabel,
  LinearProgress,
  Stack,
  Typography,
} from '@mui/material'

import { plannedCombinationCount } from '../formatters'
import type { NormalizedFlag } from '../types'

interface TestConfigurationProps {
  flags: NormalizedFlag[]
  selected: string[]
  loading: boolean
  active: boolean
  canRun: boolean
  error: string | null
  onToggle: (name: string) => void
  onRun: () => void
}

export function TestConfiguration({
  flags,
  selected,
  loading,
  active,
  canRun,
  error,
  onToggle,
  onRun,
}: TestConfigurationProps) {
  const combinations = plannedCombinationCount(selected.length)

  return (
    <Card component="section" aria-labelledby="test-configuration-heading" sx={{ minWidth: 0, maxWidth: '100%' }}>
      <CardContent sx={{ p: { xs: 2, md: 2.5 } }}>
        <Stack
          direction={{ xs: 'column', sm: 'row' }}
          alignItems={{ xs: 'flex-start', sm: 'center' }}
          justifyContent="space-between"
          gap={1}
          mb={1.5}
        >
          <Box>
            <Typography id="test-configuration-heading" variant="overline" color="primary.light">
              Test configuration
            </Typography>
            <Typography variant="h2">Select Boolean flags</Typography>
          </Box>
          <Chip label="Profile: checkout" size="small" variant="outlined" />
        </Stack>

        <Typography variant="body2" color="text.secondary" mb={2}>
          Selection controls test coverage only. They never toggle flags directly.
        </Typography>

        {loading && <LinearProgress aria-label="Loading feature flags" sx={{ mb: 2 }} />}
        {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}

        {!loading && flags.length === 0 ? (
          <Alert severity="info">No supported Boolean feature flags were returned.</Alert>
        ) : (
          <Stack divider={<Divider flexItem />} sx={{ borderTop: '1px solid', borderColor: 'divider' }}>
            {flags.map((flag) => {
              const checked = selected.includes(flag.name)
              const selectionLimitReached = !checked && selected.length >= 6
              return (
                <Stack
                  key={flag.feature_id}
                  direction="row"
                  justifyContent="space-between"
                  alignItems="center"
                  py={0.75}
                  gap={2}
                  sx={{ width: '100%', minWidth: 0 }}
                >
                  <FormControlLabel
                    sx={{ minWidth: 0, mr: 0, flex: 1 }}
                    control={
                      <Checkbox
                        checked={checked}
                        onChange={() => onToggle(flag.name)}
                        disabled={active || selectionLimitReached}
                        inputProps={{ 'aria-label': `Include ${flag.name} in combination testing` }}
                      />
                    }
                    label={
                      <Typography fontFamily="ui-monospace, SFMono-Regular, Consolas, monospace" fontSize="0.88rem">
                        {flag.name}
                      </Typography>
                    }
                  />
                  <Chip
                    label={`Current: ${flag.enabled ? 'ON' : 'OFF'}`}
                    color={flag.enabled ? 'success' : 'default'}
                    size="small"
                    variant={flag.enabled ? 'filled' : 'outlined'}
                    sx={{ flexShrink: 0 }}
                  />
                </Stack>
              )
            })}
          </Stack>
        )}

        <Stack
          direction={{ xs: 'column', sm: 'row' }}
          justifyContent="space-between"
          alignItems={{ xs: 'stretch', sm: 'center' }}
          gap={1.5}
          mt={2.5}
        >
          <Box>
            <Typography variant="body2" fontWeight={700}>
              {selected.length} selected · {combinations} planned configurations
            </Typography>
            <Typography variant="caption" color="text.secondary">
              Select between 1 and 6 flags. Runs are sequential and Sandbox-scoped.
            </Typography>
          </Box>
          <Button
            variant="contained"
            color="primary"
            startIcon={<PlayArrowRounded />}
            onClick={onRun}
            disabled={!canRun || active || selected.length < 1 || selected.length > 6}
            sx={{ minWidth: 160 }}
          >
            {active ? 'Analysis running' : 'Run analysis'}
          </Button>
        </Stack>
      </CardContent>
    </Card>
  )
}
