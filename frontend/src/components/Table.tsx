import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download, Search } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { downloadCsv } from '../lib/csv'
import { fmt, number, type Format } from '../lib/format'
import { cx, Delta, Empty } from './ui'

export interface Column<T> {
  key: string
  label: string
  format?: Format
  render?: (row: T) => ReactNode
  value?: (row: T) => unknown
  bar?: boolean
  delta?: 'pct' | 'pts' | 'usd'
  goodWhen?: 'up' | 'down'
  width?: number
  help?: string
  wrap?: boolean
  /** Second line in small type under the value. */ note?: (row: T) => ReactNode
}
interface Props<T> {
  name: string
  columns: Column<T>[]
  rows: T[]
  id: (row: T) => string | number
  onRow?: (row: T) => void
  sort?: string
  ascending?: boolean
  search?: (keyof T & string)[]
  page?: number
  foot?: Partial<Record<string, ReactNode>>
  tools?: ReactNode
  empty?: string
  selected?: string | number
  csv?: boolean
  /** Columns that are only in the CSV file. */ more?: Column<T>[]
}

/** Sortable, searchable table with CSV download. Numbers align right; long lists are split into pages. */
export function Table<T extends object>({
  name,
  columns,
  rows,
  id,
  onRow,
  sort,
  ascending = false,
  search,
  page = 12,
  foot,
  tools,
  empty,
  selected,
  csv = true,
  more = [],
}: Props<T>) {
  const [order, setOrder] = useState<{ key: string; up: boolean } | null>(sort ? { key: sort, up: ascending } : null)
  const [text, setText] = useState('')
  const [at, setAt] = useState(0)
  const value = (row: T, c: Column<T>): unknown => (c.value ? c.value(row) : (row as Record<string, unknown>)[c.key])
  const numeric = (c: Column<T>) =>
    Boolean(c.delta || c.bar || (c.format && c.format !== 'text' && c.format !== 'month' && c.format !== 'date'))

  const shown = useMemo(() => {
    const q = text.trim().toLowerCase()
    const found =
      q && search
        ? rows.filter((r) =>
            search.some((k) =>
              String(r[k] ?? '')
                .toLowerCase()
                .includes(q),
            ),
          )
        : rows
    const c = order && columns.find((x) => x.key === order.key)
    if (!c) return found
    return [...found].sort((a, b) => {
      const x = value(a, c),
        y = value(b, c)
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
      const d =
        typeof x === 'number' && typeof y === 'number'
          ? x - y
          : String(x).localeCompare(String(y), 'en', { numeric: true })
      return order!.up ? d : -d
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, text, order, columns])

  const pages = Math.max(Math.ceil(shown.length / page), 1)
  const current = Math.min(at, pages - 1)
  const visible = shown.slice(current * page, (current + 1) * page)
  const bar = Boolean(search || tools)
  const all = [...columns, ...more]
  const save = csv && shown.length > 0 && (
    <button
      type="button"
      className={cx('btn', bar ? 'ml-auto' : 'py-1')}
      onClick={() =>
        downloadCsv(
          name,
          all,
          shown.map((r) => Object.fromEntries(all.map((c) => [c.key, value(r, c)]))),
        )
      }
    >
      <Download size={14} aria-hidden />
      CSV
    </button>
  )
  const most = useMemo(
    () =>
      Object.fromEntries(
        columns
          .filter((c) => c.bar)
          .map((c) => [c.key, Math.max(...rows.map((r) => Math.abs(Number(value(r, c)) || 0)), 1e-9)]),
      ),
    [rows, columns],
  )

  return (
    <div>
      {bar && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {search && (
            <label className="relative">
              <span className="sr-only">Search {name}</span>
              <Search size={14} className="pointer-events-none absolute left-2.5 top-2.5 text-ink3" aria-hidden />
              <input
                className="field w-56 max-w-full pl-8"
                placeholder="Search"
                value={text}
                onChange={(e) => {
                  setText(e.target.value)
                  setAt(0)
                }}
              />
            </label>
          )}
          {tools}
          {save}
        </div>
      )}
      {shown.length === 0 ? (
        <Empty title={empty ?? 'Nothing matches'} />
      ) : (
        <div className="relative -mx-5 overflow-x-auto px-5">
          <table className="w-full border-collapse text-[13px]" aria-label={name}>
            <thead>
              <tr>
                {columns.map((c, i) => (
                  <th
                    key={c.key}
                    scope="col"
                    title={c.help}
                    style={{ minWidth: c.width }}
                    aria-sort={order?.key === c.key ? (order.up ? 'ascending' : 'descending') : undefined}
                    className={cx(
                      'border-b py-2 pr-3 align-bottom text-[12px] font-medium text-ink2 last:pr-0',
                      numeric(c) ? 'text-right' : 'text-left',
                      i === 0 && !numeric(c) && 'min-w-[150px]',
                    )}
                  >
                    {c.label ? (
                      <button
                        type="button"
                        className={cx(
                          'inline-flex items-center gap-0.5 font-medium hover:text-ink',
                          numeric(c) && 'flex-row-reverse',
                          c.help && 'underline decoration-dotted underline-offset-4',
                        )}
                        onClick={() =>
                          setOrder((o) =>
                            o?.key === c.key ? { key: c.key, up: !o.up } : { key: c.key, up: !numeric(c) },
                          )
                        }
                      >
                        <span
                          className={cx(
                            numeric(c) ? 'text-right' : 'text-left',
                            c.label.length < 10 && 'whitespace-nowrap',
                          )}
                        >
                          {c.label}
                        </span>
                        {order?.key === c.key &&
                          (order.up ? (
                            <ArrowUp size={12} className="shrink-0" aria-hidden />
                          ) : (
                            <ArrowDown size={12} className="shrink-0" aria-hidden />
                          ))}
                      </button>
                    ) : (
                      <span className="sr-only">Actions</span>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="num">
              {visible.map((r) => (
                <tr
                  key={id(r)}
                  className={cx(
                    'border-b last:border-0',
                    onRow && 'cursor-pointer',
                    selected === id(r) ? 'bg-brandSoft' : 'hover:bg-soft',
                  )}
                  onClick={onRow && (() => onRow(r))}
                >
                  {columns.map((c, i) => {
                    const v = value(r, c)
                    const inner = c.render ? (
                      c.render(r)
                    ) : c.delta ? (
                      <Delta value={v as number | null} kind={c.delta} goodWhen={c.goodWhen} />
                    ) : (
                      fmt(v, c.format)
                    )
                    return (
                      <td
                        key={c.key}
                        className={cx(
                          'py-2 pr-3 align-middle last:pr-0',
                          numeric(c) ? 'text-right' : 'text-left',
                          !c.wrap && 'whitespace-nowrap',
                          i === 0 && 'font-medium',
                        )}
                      >
                        {c.bar ? (
                          <span className="flex items-center justify-end gap-2">
                            <span className="hidden h-2 w-16 overflow-hidden rounded-sm bg-soft sm:block" aria-hidden>
                              <span
                                className="block h-full rounded-r-sm bg-s1"
                                style={{ width: `${(Math.abs(Number(v) || 0) / most[c.key]) * 100}%` }}
                              />
                            </span>
                            <span className="min-w-[54px] whitespace-nowrap">{inner}</span>
                          </span>
                        ) : i === 0 && onRow ? (
                          <button
                            type="button"
                            className="text-left font-medium hover:text-brand hover:underline"
                            onClick={(e) => {
                              e.stopPropagation()
                              onRow(r)
                            }}
                          >
                            {inner}
                          </button>
                        ) : (
                          inner
                        )}
                        {c.note && (
                          <span className="mt-0.5 block whitespace-normal text-[12px] font-normal leading-snug text-ink3">
                            {c.note(r)}
                          </span>
                        )}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
            {foot && (
              <tfoot className="num">
                <tr>
                  {columns.map((c) => (
                    <td
                      key={c.key}
                      className={cx(
                        'border-t-2 py-2 pr-3 font-semibold last:pr-0',
                        numeric(c) ? 'text-right' : 'text-left',
                      )}
                    >
                      {foot[c.key]}
                    </td>
                  ))}
                </tr>
              </tfoot>
            )}
          </table>
        </div>
      )}
      {(pages > 1 || (save && !bar)) && (
        <div className="mt-3 flex items-center justify-between gap-3 text-[12.5px] text-ink2">
          <span>
            {pages > 1 &&
              `${number(current * page + 1)} to ${number(Math.min((current + 1) * page, shown.length))} of ${number(shown.length)}`}
          </span>
          <span className="flex gap-1">
            {pages > 1 && (
              <button
                type="button"
                className="btn px-2 py-1"
                disabled={current === 0}
                onClick={() => setAt(current - 1)}
                aria-label="Previous page"
              >
                <ChevronLeft size={15} />
              </button>
            )}
            {pages > 1 && (
              <button
                type="button"
                className="btn px-2 py-1"
                disabled={current >= pages - 1}
                onClick={() => setAt(current + 1)}
                aria-label="Next page"
              >
                <ChevronRight size={15} />
              </button>
            )}
            {!bar && save}
          </span>
        </div>
      )}
    </div>
  )
}
