// Colors are CSS variables that src/lib/theme.tsx sets, so pages and charts share one palette in light and dark mode.
const names = [
  'page',
  'card',
  'soft',
  'line',
  'ink',
  'ink2',
  'ink3',
  'brand',
  'brandSoft',
  'onBrand',
  'navy',
  'navy2',
  'onNavy',
  'onNavy2',
  's1',
  's2',
  's3',
  's4',
  's5',
  'good',
  'goodSoft',
  'bad',
  'badSoft',
  'warn',
  'warnSoft',
  'muted',
]

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: Object.fromEntries(names.map((n) => [n, `var(--${n})`])),
      borderColor: { DEFAULT: 'var(--line)' },
      fontFamily: { sans: ['Inter', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'] },
      boxShadow: { card: '0 1px 2px rgba(11,31,58,.05)', pop: '0 8px 28px rgba(11,31,58,.18)' },
    },
  },
  plugins: [],
}
