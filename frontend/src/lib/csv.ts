import { save } from './api'

export function csv(columns: { key: string; label: string }[], rows: Record<string, unknown>[]): string {
  const cell = (v: unknown) => {
    const s = v == null ? '' : Array.isArray(v) ? v.join('; ') : String(v)
    const safe = typeof v === 'string' && /^[=+\-@]/.test(s) ? `'${s}` : s // stops a text cell from running as a formula in Excel
    return /[",\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe
  }
  return [
    columns.map((c) => cell(c.label)).join(','),
    ...rows.map((r) => columns.map((c) => cell(r[c.key])).join(',')),
  ].join('\r\n')
}
export const downloadCsv = (name: string, columns: { key: string; label: string }[], rows: Record<string, unknown>[]) =>
  save(
    new Blob(['\ufeff', csv(columns, rows)], { type: 'text/csv;charset=utf-8' }),
    `${name
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '')}.csv`,
  )
