/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Theme-aware tokens — resolve against CSS variables in index.css, so
        // the same class flips between the dark and light palette for free.
        bg: 'rgb(var(--color-bg) / <alpha-value>)',
        surface: 'rgb(var(--color-surface) / <alpha-value>)',
        panel: 'rgb(var(--color-panel) / <alpha-value>)',
        border: 'rgb(var(--color-border) / <alpha-value>)',
        // Same variable as `border` under a background-friendly name — used
        // for the subtle glass-panel tint (light wash on dark, dark wash on
        // light) instead of a literal bg-white/bg-black that only works in
        // one mode.
        overlay: 'rgb(var(--color-border) / <alpha-value>)',
        text: 'rgb(var(--color-text) / <alpha-value>)',
        muted: 'rgb(var(--color-muted) / <alpha-value>)',
        // Accent text/icon color for content sitting on a neutral or
        // lightly-tinted card (not on a solid brand-500 button, which stays
        // white-on-brand in both themes). Needs to flip lightness with the
        // theme to stay legible: a light tint on dark panels, a deep tint on
        // light panels.
        'brand-fg': 'rgb(var(--color-brand-fg) / <alpha-value>)',
        'brand-fg-strong': 'rgb(var(--color-brand-fg-strong) / <alpha-value>)',

        // Palette: https://coolors.co style export — E9E6E7 / 5E5653 / 7B7F8A / AB978C / 6B7C98
        // `brand` (denim #6B7C98) is the primary accent: buttons, links, focus rings, glow.
        brand: {
          50: '#f3f4f7',
          100: '#e7eaef',
          200: '#ced4de',
          300: '#b0bac9',
          400: '#909db2',
          500: '#6b7c98',
          600: '#55637b',
          700: '#434d60',
          800: '#323a48',
          900: '#232932',
        },
        // `clay` (warm taupe #AB978C) is the secondary accent used for
        // variety on rank/highlight surfaces (e.g. the top-picks trend line).
        clay: {
          100: '#e9e4e2',
          200: '#d8cfca',
          300: '#c3b4ac',
          400: '#ad9a8f',
          500: '#ab978c',
          600: '#957c6f',
          700: '#7f695d',
        },
      },
      boxShadow: {
        soft: '0 20px 60px rgba(19, 17, 17, 0.35)',
        glow: '0 0 0 1px rgba(107, 124, 152, 0.18), 0 20px 70px rgba(107, 124, 152, 0.16)',
      },
      fontFamily: {
        // Two voices: Inter narrates (body copy, descriptions), IBM Plex
        // Mono quantifies (headlines, the wordmark, every number on the
        // site). See index.css for the rationale — it's the one deliberate
        // typographic idea this app is built around.
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      borderRadius: {
        '2xl': '1.25rem',
        '3xl': '1.75rem',
      },
    },
  },
  plugins: [],
}
