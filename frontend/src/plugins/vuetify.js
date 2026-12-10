import '@mdi/font/css/materialdesignicons.css'
import 'vuetify/styles'
import { createVuetify } from 'vuetify'

const ghostPaperLight = {
  dark: false,
  colors: {
    background: '#F7F8FA',
    surface: '#FFFFFF',
    'surface-variant': '#F1F3F6',
    primary: '#2563EB',
    secondary: '#475569',
    success: '#16845B',
    warning: '#B7791F',
    error: '#C0392B',
    info: '#2563EB',
    'on-background': '#20242C',
    'on-surface': '#20242C',
    'on-primary': '#FFFFFF',
  },
}

export default createVuetify({
  theme: {
    defaultTheme: 'ghostPaperLight',
    themes: {
      ghostPaperLight,
    },
  },
  defaults: {
    VBtn: {
      variant: 'flat',
      rounded: 'md',
      style: 'text-transform: none; font-weight: 500; letter-spacing: 0;',
    },
    VCard: {
      elevation: 0,
      rounded: 'md',
      border: true,
    },
    VTextField: {
      variant: 'outlined',
      density: 'compact',
      color: 'primary',
    },
    VTextarea: {
      variant: 'outlined',
      density: 'compact',
      color: 'primary',
    },
    VSelect: {
      variant: 'outlined',
      density: 'compact',
      color: 'primary',
    },
    VAutocomplete: {
      variant: 'outlined',
      density: 'compact',
      color: 'primary',
    },
    VDataTable: {
      density: 'compact',
    },
    VChip: {
      size: 'small',
      rounded: 'sm',
    },
  },
})
