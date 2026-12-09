import { createTheme } from '@mui/material/styles';

const headingFont = '"Bricolage Grotesque Variable", Inter, sans-serif';

export const theme = createTheme({
  cssVariables: true,
  motion: { reducedMotion: 'system' },
  palette: {
    primary: { main: '#2348d6', dark: '#1938ac', light: '#eaf0ff', contrastText: '#fff' },
    secondary: { main: '#006b60' },
    background: { default: '#f7f9fd', paper: '#fff' },
    text: { primary: '#142038', secondary: '#506078' },
    divider: '#dce4f0',
    success: { main: '#006b60', light: '#e5f5f1' },
    warning: { main: '#8a4b00', light: '#fff3df' },
    error: { main: '#a12635', light: '#fdecef' },
    info: { main: '#2348d6', light: '#eaf0ff' },
  },
  shape: { borderRadius: 12 },
  typography: {
    fontFamily: '"Inter Variable", Inter, system-ui, sans-serif',
    h1: { fontFamily: headingFont, fontWeight: 750, lineHeight: 1, letterSpacing: '-0.06em' },
    h2: { fontFamily: headingFont, fontWeight: 750, lineHeight: 1.08, letterSpacing: '-0.045em' },
    h3: { fontFamily: headingFont, fontWeight: 720, lineHeight: 1.13, letterSpacing: '-0.035em' },
    body1: { lineHeight: 1.65 },
    body2: { lineHeight: 1.55 },
    button: { fontWeight: 650, textTransform: 'none' },
  },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { minHeight: 44, borderRadius: 10, paddingInline: 17 },
        sizeLarge: { minHeight: 52, paddingInline: 21, fontSize: '0.95rem' },
        outlined: { borderColor: '#7485a3' },
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: { backgroundColor: '#fff' },
        notchedOutline: { borderColor: '#7485a3' },
      },
    },
    MuiAlert: {
      styleOverrides: {
        root: { alignItems: 'flex-start', borderRadius: 12 },
      },
    },
    MuiIconButton: {
      styleOverrides: { root: { minWidth: 44, minHeight: 44 } },
    },
  },
});
