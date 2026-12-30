import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  Info,
  Loader2,
  Minus,
  RefreshCw,
  SearchX,
  X,
} from 'lucide-react'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { fmt, pct, points, type Format } from '../lib/format'
import { useTheme } from '../lib/theme'

export type Tone = 'good' | 'bad' | 'warn' | 'neutral' | 'brand'
const TONES: Record<Tone, string> = {
  good: 'bg-goodSoft text-good',
  bad: 'bg-badSoft text-bad',
  warn: 'bg-warnSoft text-warn',
  neutral: 'bg-soft text-ink2',
  brand: 'bg-brandSoft text-brand',
}
const ICONS = { good: CheckCircle2, bad: AlertTriangle, warn: AlertTriangle, neutral: Info, brand: Info }

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' ')

export function Card({
  title,
  sub,
  right,
  children,
  className,
  pad = true,
}: {
  title?: ReactNode
  sub?: ReactNode
  right?: ReactNode
  children: ReactNode
  className?: string
  pad?: boolean
}) {
  return (
    <section className={cx('flex min-w-0 flex-col rounded-xl border bg-card shadow-card', className)}>
      {(title || right) && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pb-1 pt-4">
          <div className="min-w-0 flex-1 basis-48">
            {title && <h2 className="text-[15px] font-semibold leading-snug">{title}</h2>}
            {sub && <p className="mt-0.5 max-w-3xl text-[12.5px] text-ink2">{sub}</p>}
          </div>
          {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
        </header>
      )}
      <div className={cx('flex min-w-0 flex-1 flex-col', pad && 'px-5 pb-5 pt-3')}>{children}</div>
    </section>
  )
}

export function Badge({
  tone = 'neutral',
  children,
  icon = false,
}: {
  tone?: Tone
  children: ReactNode
  icon?: boolean
}) {
  const Icon = ICONS[tone]
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11.5px] font-medium',
        TONES[tone],
      )}
    >
      {icon && <Icon size={12} aria-hidden />}
      {children}
    </span>
  )
}

/** Signed change with an arrow, so the direction is never shown by color alone. */
export function Delta({
  value,
  kind = 'pct',
  goodWhen = 'up',
  suffix,
}: {
  value: number | null | undefined
  kind?: 'pct' | 'pts' | 'usd'
  goodWhen?: 'up' | 'down'
  suffix?: string
}) {
  if (value == null) return <span className="text-ink3">No comparison{suffix ? ` ${suffix}` : ''}</span>
  const flat = Math.abs(value) < 0.0005
  const good = goodWhen === 'up' ? value > 0 : value < 0
  const Icon = flat ? Minus : value > 0 ? ArrowUpRight : ArrowDownRight
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 align-top">
      <span
        className={cx(
          'inline-flex items-center whitespace-nowrap font-medium',
          flat ? 'text-ink2' : good ? 'text-good' : 'text-bad',
        )}
      >
        <Icon size={14} aria-hidden />
        {flat ? 'Unchanged' : kind === 'pts' ? points(value) : kind === 'usd' ? fmt(value, 'usd') : pct(value, 1, true)}
      </span>
      {suffix && <span className="text-ink3">{suffix}</span>}
    </span>
  )
}

function Spark({ values }: { values: (number | null)[] }) {
  const { tokens } = useTheme()
  const v = values.filter((x): x is number => x != null)
  if (v.length < 3) return null
  const lo = Math.min(...v),
    hi = Math.max(...v)
  const at = (x: number, i: number) => [4 + (i / (v.length - 1)) * 82, 24 - ((x - lo) / (hi - lo || 1)) * 20]
  const last = at(v[v.length - 1], v.length - 1)
  return (
    <svg viewBox="0 0 90 28" className="hidden h-7 w-[90px] shrink-0 sm:block" aria-hidden>
      <polyline
        points={v.map((x, i) => at(x, i).join(',')).join(' ')}
        fill="none"
        stroke={tokens.muted}
        strokeWidth="2"
        strokeLinejoin="round"
        strokeLinecap="round"
      />
      <circle cx={last[0]} cy={last[1]} r="3.5" fill={tokens.s1} stroke={tokens.card} strokeWidth="1.5" />
    </svg>
  )
}

export function Kpi({
  label,
  value,
  format,
  delta,
  note,
  spark,
  help,
}: {
  label: string
  value: number | null | undefined
  format: Format
  delta?: ReactNode
  note?: ReactNode
  spark?: (number | null)[]
  help?: string
}) {
  return (
    <div className="flex min-w-0 flex-col rounded-xl border bg-card px-4 py-3.5 shadow-card" data-kpi={label}>
      <div className="flex items-center gap-1 text-[12.5px] font-medium text-ink2">
        {label}
        {help && (
          <span title={help} className="cursor-help text-ink3">
            <Info size={13} aria-label={help} />
          </span>
        )}
      </div>
      <div className="mt-1 flex items-end justify-between gap-2">
        <div className="text-[24px] font-semibold leading-tight tracking-tight">{fmt(value, format)}</div>
        {spark && <Spark values={spark} />}
      </div>
      <div className="mt-1.5 space-y-0.5 text-[12px]">
        {delta && <div>{delta}</div>}
        {note && <div className="text-ink3">{note}</div>}
      </div>
    </div>
  )
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { id: T; label: string }[]
  value: T
  onChange: (v: T) => void
  label: string
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-lg border bg-soft p-0.5">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          onClick={() => onChange(o.id)}
          className={cx(
            'rounded-md px-2.5 py-1 text-[12.5px] font-medium transition-colors',
            o.id === value ? 'bg-card text-ink shadow-card' : 'text-ink2 hover:text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Tabs<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { id: T; label: string }[]
  value: T
  onChange: (v: T) => void
  label: string
}) {
  return (
    <div role="tablist" aria-label={label} className="-mb-px flex gap-1 overflow-x-auto border-b">
      {options.map((o) => (
        <button
          key={o.id}
          role="tab"
          type="button"
          aria-selected={o.id === value}
          onClick={() => onChange(o.id)}
          className={cx(
            'whitespace-nowrap border-b-2 px-3 py-2.5 text-[13.5px] font-medium transition-colors',
            o.id === value ? 'border-brand text-brand' : 'border-transparent text-ink2 hover:text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Select({
  label,
  value,
  onChange,
  options,
  hideLabel,
  className,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
  hideLabel?: boolean
  className?: string
}) {
  const id = useId()
  return (
    <div className={cx('flex min-w-0 items-center gap-1.5', className)}>
      <label htmlFor={id} className={hideLabel ? 'sr-only' : 'whitespace-nowrap text-[12.5px] text-ink2'}>
        {label}
      </label>
      <select
        id={id}
        className="field min-w-0 max-w-full flex-1 pr-7 sm:flex-initial"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  )
}

export function Slider({
  label,
  value,
  onChange,
  min,
  max,
  step,
  format,
  hint,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  min: number
  max: number
  step: number
  format: (v: number) => string
  hint?: string
}) {
  const id = useId()
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-[13px] font-medium">
          {label}
        </label>
        <output htmlFor={id} className={cx('num text-[13px] font-semibold', value ? 'text-brand' : 'text-ink2')}>
          {format(value)}
        </output>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-valuetext={format(value)}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1 h-5 w-full cursor-pointer"
      />
      {hint && <p className="text-[12px] leading-snug text-ink3">{hint}</p>}
    </div>
  )
}

export const Loading = ({ height = 220 }: { height?: number }) => (
  <div
    className="flex items-center justify-center gap-2 rounded-xl border bg-soft text-ink2"
    style={{ height }}
    role="status"
  >
    <Loader2 size={18} className="animate-spin" aria-hidden />
    Loading
  </div>
)
export const Empty = ({ title = 'No data for this selection', children }: { title?: string; children?: ReactNode }) => (
  <div className="flex flex-col items-center justify-center gap-1 rounded-lg bg-soft px-6 py-10 text-center">
    <SearchX size={22} className="text-ink3" aria-hidden />
    <div className="font-medium">{title}</div>
    {children && <div className="max-w-md text-ink2">{children}</div>}
  </div>
)
export const ErrorBox = ({ error, retry }: { error: unknown; retry?: () => void }) => (
  <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border bg-badSoft px-5 py-4 text-bad">
    <AlertTriangle size={18} aria-hidden />
    <span className="min-w-0 flex-1">{error instanceof Error ? error.message : 'Something went wrong.'}</span>
    {retry && (
      <button type="button" className="btn" onClick={retry}>
        <RefreshCw size={14} aria-hidden />
        Try again
      </button>
    )}
  </div>
)

interface Query<T> {
  data: T | undefined
  error: unknown
  isPending: boolean
  isPlaceholderData?: boolean
  refetch: () => unknown
}
/** Loading, error and ready states of one request. Old data stays visible, dimmed, while new filters load. */
export function Ready<T>({
  query,
  children,
  height,
}: {
  query: Query<T>
  children: (data: T) => ReactNode
  height?: number
}) {
  if (query.data !== undefined && !(query.error && query.isPlaceholderData))
    return (
      <div
        aria-busy={Boolean(query.isPlaceholderData)}
        className={cx('space-y-5 transition-opacity', query.isPlaceholderData && 'opacity-50')}
      >
        {children(query.data)}
      </div>
    )
  if (query.error) return <ErrorBox error={query.error} retry={() => query.refetch()} />
  return <Loading height={height ?? 420} />
}

export function Drawer({
  title,
  sub,
  onClose,
  children,
}: {
  title: string
  sub?: ReactNode
  onClose: () => void
  children: ReactNode
}) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    panel.current?.focus()
    const key = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', key)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', key)
      document.body.style.overflow = ''
      before?.focus()
    }
  }, [onClose])
  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end">
      <button
        type="button"
        aria-label="Close details"
        tabIndex={-1}
        className="absolute inset-0 cursor-default bg-navy opacity-50"
        onClick={onClose}
      />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        className="relative flex h-full w-full max-w-[760px] flex-col bg-page shadow-pop outline-none"
      >
        <header className="flex items-start justify-between gap-4 border-b px-6 py-4">
          <div>
            <h2 className="text-[18px] font-semibold leading-tight">{title}</h2>
            {sub && <div className="mt-1 text-ink2">{sub}</div>}
          </div>
          <button type="button" className="btn px-2" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </header>
        <div className="flex-1 space-y-5 overflow-y-auto p-6">{children}</div>
      </div>
    </div>,
    document.body,
  )
}

/** Label and value pairs. */
export const Facts = ({ items, columns = 2 }: { items: [string, ReactNode][]; columns?: 1 | 2 | 3 }) => (
  <dl
    className={cx(
      'grid gap-x-8',
      columns === 3 ? 'sm:grid-cols-2 lg:grid-cols-3' : columns === 2 ? 'sm:grid-cols-2' : '',
    )}
  >
    {items.map(([k, v]) => (
      <div key={k} className="flex items-baseline justify-between gap-4 border-b py-1.5">
        <dt className="text-ink2">{k}</dt>
        <dd className="num text-right font-medium">{v}</dd>
      </div>
    ))}
  </dl>
)
export const Out = ({ href, children }: { href: string; children: ReactNode }) => (
  <a className="link" href={href} target="_blank" rel="noreferrer">
    {children}
  </a>
)
