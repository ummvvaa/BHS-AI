import type { Config } from 'tailwindcss'

const config = {
  theme: {
    extend: {
      borderRadius: {
        card: 'var(--radius-card)',
        control: 'var(--radius-control)',
      },
      boxShadow: {
        soft: 'var(--shadow-card)',
      },
      colors: {
        brand: {
          50: '#FEF3EC',
          100: '#FCE0CE',
          200: '#F9C3A0',
          300: '#F5A06B',
          400: '#F07E3C',
          500: '#E8621A',
          600: '#C94E10',
          700: '#A23C0D',
          800: '#7C2F0C',
          900: '#5E260C',
        },
        success: {
          DEFAULT: 'var(--success)',
          tint: 'var(--success-tint)',
        },
        warning: {
          DEFAULT: 'var(--warning)',
          tint: 'var(--warning-tint)',
        },
        danger: {
          DEFAULT: 'var(--destructive)',
          tint: 'var(--danger-tint)',
        },
      },
    },
  },
} satisfies Config

export default config
