import { alpha, createTheme } from '@mui/material/styles'

export const theme = createTheme({
  palette: {
    mode: 'dark',
    primary: { main: '#38bdf8', light: '#7dd3fc', dark: '#0284c7' },
    success: { main: '#34d399' },
    error: { main: '#fb7185' },
    warning: { main: '#fbbf24' },
    info: { main: '#60a5fa' },
    background: { default: '#07111f', paper: '#0d1b2a' },
    text: { primary: '#e7edf6', secondary: '#94a3b8' },
    divider: 'rgba(148, 163, 184, 0.16)',
  },
  typography: {
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    h1: { fontSize: '1.6rem', fontWeight: 750, letterSpacing: '-0.03em' },
    h2: { fontSize: '1.1rem', fontWeight: 700, letterSpacing: '-0.015em' },
    h3: { fontSize: '0.98rem', fontWeight: 700 },
    button: { textTransform: 'none', fontWeight: 700 },
    overline: { fontWeight: 700, letterSpacing: '0.1em' },
  },
  shape: { borderRadius: 10 },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: {
          minWidth: 320,
          maxWidth: '100%',
          overflowX: 'hidden',
          backgroundImage:
            'radial-gradient(circle at 82% -10%, rgba(14, 165, 233, 0.11), transparent 30%)',
          backgroundAttachment: 'fixed',
        },
        'html, #root': {
          width: '100%',
          maxWidth: '100%',
          overflowX: 'hidden',
        },
        '*:focus-visible': {
          outline: '2px solid #7dd3fc',
          outlineOffset: 2,
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          backgroundImage: 'none',
          border: '1px solid rgba(148, 163, 184, 0.14)',
          boxShadow: '0 16px 40px rgba(0, 0, 0, 0.16)',
        },
      },
    },
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiChip: { styleOverrides: { root: { fontWeight: 650 } } },
    MuiTableCell: {
      styleOverrides: {
        head: {
          color: '#cbd5e1',
          fontSize: '0.72rem',
          fontWeight: 750,
          letterSpacing: '0.06em',
          textTransform: 'uppercase',
          backgroundColor: alpha('#0f2033', 0.96),
        },
        root: { borderColor: 'rgba(148, 163, 184, 0.12)' },
      },
    },
  },
})
