import CloudDoneRounded from '@mui/icons-material/CloudDoneRounded'
import CloudOffRounded from '@mui/icons-material/CloudOffRounded'
import RefreshRounded from '@mui/icons-material/RefreshRounded'
import SecurityRounded from '@mui/icons-material/SecurityRounded'
import {
  Box,
  Button,
  Chip,
  CircularProgress,
  Stack,
  Typography,
} from '@mui/material'

import type { FlagsmithStatus } from '../types'

interface ConnectionHeaderProps {
  backendAvailable: boolean | null
  status: FlagsmithStatus | null
  loading: boolean
  error: string | null
  refreshDisabled?: boolean
  onRefresh: () => void
}

export function ConnectionHeader({
  backendAvailable,
  status,
  loading,
  error,
  refreshDisabled = false,
  onRefresh,
}: ConnectionHeaderProps) {
  const verified = backendAvailable === true && status?.connected === true && !error

  return (
    <Box
      component="header"
      sx={{
        borderBottom: '1px solid',
        borderColor: 'divider',
        bgcolor: 'rgba(7, 17, 31, 0.88)',
        backdropFilter: 'blur(14px)',
        position: 'sticky',
        top: 0,
        zIndex: 20,
      }}
    >
      <Box
        sx={{
          maxWidth: 1540,
          mx: 'auto',
          px: { xs: 2, md: 3 },
          py: 1.5,
          display: 'flex',
          alignItems: { xs: 'flex-start', md: 'center' },
          justifyContent: 'space-between',
          gap: 2,
          flexDirection: { xs: 'column', md: 'row' },
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center">
          <Box
            aria-hidden="true"
            sx={{
              width: 42,
              height: 46,
              display: 'grid',
              placeItems: 'center',
              color: 'primary.light',
              bgcolor: 'rgba(56, 189, 248, 0.11)',
              border: '1px solid rgba(56, 189, 248, 0.38)',
              clipPath: 'polygon(50% 0, 92% 16%, 84% 72%, 50% 100%, 16% 72%, 8% 16%)',
            }}
          >
            <SecurityRounded fontSize="small" />
          </Box>
          <Box>
            <Typography variant="h1" component="div">
              FlagShield
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Test Before You Toggle.
            </Typography>
          </Box>
        </Stack>

        <Stack
          direction="row"
          spacing={1}
          useFlexGap
          flexWrap="wrap"
          alignItems="center"
          sx={{
            width: { xs: '100%', md: 'auto' },
            maxWidth: '100%',
            flexWrap: 'wrap !important',
          }}
        >
          {loading ? (
            <Chip
              icon={<CircularProgress size={14} color="inherit" />}
              label="Verifying connections"
              variant="outlined"
            />
          ) : (
            <>
              <Chip
                icon={
                  backendAvailable ? <CloudDoneRounded /> : <CloudOffRounded />
                }
                label={backendAvailable ? 'Backend online' : 'Backend unavailable'}
                color={backendAvailable ? 'success' : 'error'}
                variant="outlined"
              />
              <Chip
                icon={verified ? <SecurityRounded /> : <CloudOffRounded />}
                label={verified ? 'Flagsmith verified' : 'Flagsmith not verified'}
                color={verified ? 'success' : 'error'}
                variant="outlined"
              />
            </>
          )}
          {verified && status && (
            <Chip
              label={`${status.environment} · Project ${status.project_id}`}
              color="info"
              variant="outlined"
            />
          )}
          <Chip label="Sandbox only" color="warning" size="small" />
          <Button
            size="small"
            variant="text"
            startIcon={<RefreshRounded />}
            onClick={onRefresh}
            disabled={loading || refreshDisabled}
            aria-label="Refresh backend and Flagsmith connection"
          >
            Refresh
          </Button>
        </Stack>
      </Box>
    </Box>
  )
}
