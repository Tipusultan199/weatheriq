/** Number formats. The dollar rule is the same as in backend/weatheriq/text.py. */
export type Format =
  | 'text'
  | 'usd'
  | 'usd0'
  | 'usd2'
  | 'usd3'
  | 'pct'
  | 'pct0'
  | 'change'
  | 'pts'
  | 'num'
  | 'num1'
  | 'num2'
  | 'month'
  | 'date'
  | 'x'

const NONE = '–'
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function usd(v: number | null | undefined, sign = false): string {
  if (v == null || Number.isNaN(v)) return NONE
  const a = Math.abs(v)
  const mark = v < 0 ? '-' : sign && v > 0 ? '+' : ''
  if (a >= 999_500_000) return `${mark}$${(a / 1e9).toFixed(2)}B`
  if (a >= 999_500) return `${mark}$${(a / 1e6).toFixed(a >= 9_950_000 ? 1 : 2)}M`
  if (a >= 999.5) return `${mark}$${(a / 1e3).toFixed(0)}K`
  return a >= 100 || a < 0.005 ? `${a < 0.005 ? '' : mark}$${a.toFixed(0)}` : `${mark}$${a.toFixed(2)}`
}
export const number = (v: number | null | undefined, digits = 0) =>
  v == null || Number.isNaN(v)
    ? NONE
    : v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
export const pct = (v: number | null | undefined, digits = 1, sign = false) =>
  v == null || Number.isNaN(v)
    ? NONE
    : `${sign && v > 0 ? '+' : ''}${(v * 100).toFixed(digits).replace(/^-(0(\.0+)?)$/, '$1')}%`
export const points = (v: number | null | undefined) =>
  v == null ? NONE : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1).replace(/^-0\.0$/, '0.0')} pts`
export const month = (v: string) => `${MONTHS[Number(v.slice(5, 7)) - 1]} ${v.slice(0, 4)}`
export const monthShort = (v: string) => `${MONTHS[Number(v.slice(5, 7)) - 1]} ’${v.slice(2, 4)}`
export const monthName = (m: number) => MONTHS[m - 1]
export const date = (v: string) => `${MONTHS[Number(v.slice(5, 7)) - 1]} ${Number(v.slice(8, 10))}, ${v.slice(0, 4)}`
/** Calendar day (YYYY-MM-DD) in the time zone of the reader. */
export const localDay = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function compact(v: number, money = false): string {
  const a = Math.abs(v)
  const s =
    a >= 1e9
      ? `${+(a / 1e9).toFixed(1)}B`
      : a >= 1e6
        ? `${+(a / 1e6).toFixed(1)}M`
        : a >= 1e4
          ? `${+(a / 1e3).toFixed(0)}K`
          : a.toLocaleString('en-US', { maximumFractionDigits: 2 })
  return `${v < 0 ? '-' : ''}${money ? '$' : ''}${s}`
}

export function fmt(v: unknown, f: Format = 'text'): string {
  if (v == null || v === '') return NONE
  if (f === 'text') return Array.isArray(v) ? v.join(', ') : String(v)
  if (f === 'month') return month(String(v))
  if (f === 'date') return date(String(v))
  const n = Number(v)
  if (Number.isNaN(n)) return String(v)
  switch (f) {
    case 'usd':
      return usd(n)
    case 'usd0':
      return `${n < 0 ? '-' : ''}$${number(Math.abs(n))}`
    case 'usd2':
      return `${n < 0 ? '-' : ''}$${number(Math.abs(n), 2)}`
    case 'usd3':
      return `${n < 0 ? '-' : ''}$${number(Math.abs(n), 3)}`
    case 'pct':
      return pct(n)
    case 'pct0':
      return pct(n, 0)
    case 'change':
      return pct(n, 1, true)
    case 'pts':
      return points(n)
    case 'num1':
      return number(n, 1)
    case 'num2':
      return number(n, 2)
    case 'x':
      return `${number(n, 2)}x`
    default:
      return number(n)
  }
}
/** Axis labels: short, and in the unit of the values. */
export const axis = (f: Format) => (v: number) =>
  f.startsWith('usd')
    ? compact(v, true)
    : f === 'pct' || f === 'pct0' || f === 'change' || f === 'pts'
      ? `${+(v * 100).toFixed(1)}%`
      : compact(v)
export const plural = (n: number, word: string) => `${number(n)} ${word}${n === 1 ? '' : 's'}`
/** Names of the product data fields, and values without a useless decimal: 100.0 is 100. */
export const FIELDS: Record<string, string> = {
  status: 'Status',
  sku_code: 'Product code',
  width_value: 'Width',
  length_value: 'Length',
  distributor: 'Distributor',
  perm_rating: 'Vapor permeance',
  weight_lb: 'Weight',
  image_url: 'Product image',
  uv_days: 'UV limit',
  warranty: 'Warranty',
  price_usd: 'Price',
}
const UNITS: Record<string, string> = { length_value: ' ft', perm_rating: ' perms', weight_lb: ' lb', uv_days: ' days' }
export const fieldValue = (field: string, v: string | null, none = 'Empty') =>
  v == null
    ? none
    : /^-?[\d.]+$/.test(v)
      ? field === 'price_usd'
        ? `$${v}`
        : `${v.replace(/\.0$/, '')}${UNITS[field] ?? ''}`
      : v.replace(/(\d)\.0 /, '$1 ')
export const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
export const listing = (items: string[]) =>
  items.length < 2 ? (items[0] ?? 'none') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`
