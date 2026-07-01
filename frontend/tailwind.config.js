/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: 'rgb(var(--color-bg) / <alpha-value>)',
        surface: 'rgb(var(--color-surface) / <alpha-value>)',
        panel: 'rgb(var(--color-panel) / <alpha-value>)',
        border: 'rgb(var(--color-border) / <alpha-value>)',
        text: 'rgb(var(--color-text) / <alpha-value>)',
        muted: 'rgb(var(--color-muted) / <alpha-value>)',
        // Light mode
        'light-bg': 'rgb(var(--color-light-bg) / <alpha-value>)',
        'light-surface': 'rgb(var(--color-light-surface) / <alpha-value>)',
        'light-panel': 'rgb(var(--color-light-panel) / <alpha-value>)',
        'light-border': 'rgb(var(--color-light-border) / <alpha-value>)',
        'light-text': 'rgb(var(--color-light-text) / <alpha-value>)',
        'light-muted': 'rgb(var(--color-light-muted) / <alpha-value>)',
        brand: {
          50: '#eef2ff',
          100: '#e0e7ff',
          200: '#c7d2fe',
          300: '#a5b4fc',
          400: '#818cf8',
          500: '#6366f1',
          600: '#4f46e5',
          700: '#4338ca',
          800: '#3730a3',
          900: '#312e81',
        },
        success: '#2dd4bf',
        warning: '#f59e0b',
        danger: '#fb7185',
      },
      boxShadow: {
        soft: '0 20px 60px rgba(2, 6, 23, 0.35)',
        glow: '0 0 0 1px rgba(99,102,241,0.14), 0 20px 80px rgba(99,102,241,0.12)',
      },
      backgroundImage: {
        'hero-gradient': 'radial-gradient(circle at top left, rgba(99,102,241,0.26), transparent 28%), radial-gradient(circle at top right, rgba(45,212,191,0.18), transparent 22%), linear-gradient(180deg, #090d19 0%, #060816 100%)',
        'card-gradient': 'linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0.03))',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      borderRadius: {
        '2xl': '1.25rem',
        '3xl': '1.75rem',
      },
      animation: {
        'fade-up': 'fade-up 0.6s ease-out both',
        glow: 'glow 4s ease-in-out infinite alternate',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        glow: {
          '0%': { transform: 'translateY(0px) scale(1)' },
          '100%': { transform: 'translateY(-6px) scale(1.02)' },
        },
      },
    },
  },
  plugins: [],
}

