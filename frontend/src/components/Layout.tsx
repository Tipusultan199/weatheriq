import {
  ChevronDown,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Menu,
  Moon,
  Presentation,
  Sun,
  X,
} from 'lucide-react'
import { Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { DEMO, download } from '../lib/api'
import { useFilters, useMeta, type Dimension } from '../lib/filters'
import { month } from '../lib/format'
import { useTheme } from '../lib/theme'
import type { Meta } from '../lib/types'
import { PAGES } from '../pages'
import { cx, ErrorBox, Loading, Out, Select } from './ui'

function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-5 py-5 text-onNavy" aria-label="WeatherIQ, start page">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <path
          d="M5 15.5 16 6l11 9.5"
          fill="none"
          stroke="#fff"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M8 20.5c2.6-2.2 5.3-2.2 8 0s5.4 2.2 8 0M8 25.5c2.6-2.2 5.3-2.2 8 0s5.4 2.2 8 0"
          fill="none"
          stroke="#19b8b0"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
      </svg>
      <span>
        <span className="block text-[17px] font-semibold leading-tight tracking-tight">WeatherIQ</span>
        <span className="block text-[11px] text-onNavy2">Commercial intelligence</span>
      </span>
    </Link>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { search } = useLocation()
  const groups = [...new Set(PAGES.map((p) => p.group))]
  return (
    <div className="flex h-full flex-col bg-navy">
      <Logo />
      <nav aria-label="Pages" className="flex-1 overflow-y-auto px-3 pb-4">
        {groups.map((g) => (
          <div key={g} className="mb-4">
            <div className="px-2.5 pb-1 text-[11.5px] font-medium text-onNavy2">{g}</div>
            {PAGES.filter((p) => p.group === g).map((p) => (
              <NavLink
                key={p.path}
                to={{ pathname: p.path, search }}
                end={p.path === '/'}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cx(
                    'flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-[13px] leading-snug transition-colors',
                    isActive ? 'bg-navy2 font-medium text-onNavy' : 'text-onNavy2 hover:bg-navy2 hover:text-onNavy',
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <p.icon size={16} className={cx('shrink-0', isActive && 'text-[#2fd0c7]')} aria-hidden />
                    {p.title}
                  </>
                )}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <p className="border-t border-navy2 px-5 py-4 text-[11.5px] leading-relaxed text-onNavy2">
        Sales, costs and customers are synthetic. Construction data, specifications and shelf prices are public. These
        are not DuPont results.{' '}
        <Link
          to={{ pathname: '/reports', search }}
          onClick={onNavigate}
          className="text-onNavy underline underline-offset-2"
        >
          Sources
        </Link>
      </p>
    </div>
  )
}

const months = (meta: Meta) => {
  const out: { value: string; label: string }[] = []
  let [y, m] = meta.first_month.split('-').map(Number)
  for (;;) {
    const v = `${y}-${String(m).padStart(2, '0')}`
    out.push({ value: v, label: month(v) })
    if (v === meta.last_month || out.length > 600) return out
    if (m === 12) {
      y += 1
      m = 1
    } else m += 1
  }
}

export function FilterBar({ meta }: { meta: Meta }) {
  const f = useFilters()
  const dimension = (k: Dimension, label: string, all: string, items: string[]) => (
    <Select
      label={label}
      hideLabel
      value={f.params[k] ?? ''}
      onChange={(v) => f.set({ [k]: v || undefined })}
      options={[{ value: '', label: all }, ...items.map((i) => ({ value: i, label: i }))]}
    />
  )
  const all = months(meta)
  return (
    <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:items-center" role="group" aria-label="Filters">
      <Select
        label="Period"
        hideLabel
        className={f.period === 'custom' ? 'col-span-2' : ''}
        value={f.period}
        onChange={(v) =>
          f.set(
            v === 'custom'
              ? { period: v, start: f.params.start, end: f.params.end }
              : { period: v === 'last_12' ? undefined : v, start: undefined, end: undefined },
          )
        }
        options={[
          ...meta.periods.map((p) => ({ value: p.id, label: p.label })),
          ...(DEMO ? [] : [{ value: 'custom', label: 'Custom period' }]),
        ]}
      />
      {f.period === 'custom' && (
        <>
          <Select
            label="From"
            value={f.params.start ?? meta.first_month}
            onChange={(v) => f.set({ start: v, end: f.params.end! < v ? v : f.params.end })}
            options={all}
          />
          <Select
            label="to"
            value={f.params.end ?? meta.last_month}
            onChange={(v) => f.set({ end: v, start: f.params.start! > v ? v : f.params.start })}
            options={all}
          />
        </>
      )}
      {dimension('family', 'Product family', 'All product families', meta.families)}
      {dimension('region', 'Region', 'All regions', meta.regions)}
      {dimension('channel', 'Channel', 'All channels', meta.channels)}
      {(f.active.length > 0 || f.period !== 'last_12') && (
        <button type="button" className="btn" onClick={f.clear}>
          <X size={14} aria-hidden />
          Clear filters
        </button>
      )}
    </div>
  )
}

const KINDS = [
  { id: 'excel', label: 'Excel workbook', icon: FileSpreadsheet, demo: './files/weatheriq_executive_report.xlsx' },
  { id: 'powerpoint', label: 'PowerPoint slides', icon: Presentation, demo: './files/weatheriq_executive_report.pptx' },
  { id: 'pdf', label: 'PDF report', icon: FileText, demo: './files/weatheriq_executive_report.pdf' },
]

/** Creates the executive report for the current filters. */
export function useExport() {
  const { params } = useFilters()
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  const run = async (kind: string) => {
    setBusy(kind)
    setError(null)
    try {
      await (DEMO ? download(KINDS.find((k) => k.id === kind)!.demo) : download(`exports/${kind}`, params))
    } catch (e) {
      setError(e)
    } finally {
      setBusy(null)
    }
  }
  return { busy, error, run, kinds: KINDS }
}

function ExportMenu() {
  const [open, setOpen] = useState(false)
  const { busy, error, run, kinds } = useExport()
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = (e: Event) => {
      if (!box.current?.contains(e.target as Node) || (e as KeyboardEvent).key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [])
  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        className="btn-main"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Download size={15} aria-hidden />}Export
        <ChevronDown size={14} aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-1.5 w-64 rounded-xl border bg-card p-1.5 shadow-pop">
          <p className="px-2.5 pb-1.5 pt-1 text-[12px] text-ink2">
            {DEMO ? 'Executive report, last 12 months' : 'Executive report for the current filters'}
          </p>
          {kinds.map((k) => (
            <button
              key={k.id}
              role="menuitem"
              type="button"
              disabled={Boolean(busy)}
              onClick={() => run(k.id)}
              className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-soft disabled:opacity-50"
            >
              <k.icon size={16} className="text-brand" aria-hidden />
              {k.label}
              {busy === k.id && <span className="ml-auto text-[12px] text-ink3">Creating</span>}
            </button>
          ))}
          {error ? (
            <p role="alert" className="px-2.5 py-1.5 text-[12px] text-bad">
              {error instanceof Error ? error.message : 'The export failed.'}
            </p>
          ) : null}
        </div>
      )}
    </div>
  )
}

export function Layout() {
  const { pathname } = useLocation()
  const page = PAGES.find((p) => p.path === pathname)
  const meta = useMeta()
  const { tokens, toggle } = useTheme()
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    document.title = page ? `${page.title} | WeatherIQ` : 'WeatherIQ'
  }, [page])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return (
    <div className="min-h-screen bg-page lg:pl-[252px]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-card focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <aside className="no-print fixed inset-y-0 left-0 z-30 hidden w-[252px] lg:block">
        <Sidebar />
      </aside>
      {menu && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-navy opacity-60"
            aria-label="Close menu"
            onClick={() => setMenu(false)}
          />
          <div className="relative h-full w-[272px]">
            <Sidebar onNavigate={() => setMenu(false)} />
          </div>
        </div>
      )}
      <header className="no-print top-0 z-20 md:sticky border-b bg-page">
        <div className="mx-auto flex max-w-[1560px] flex-wrap items-center gap-2 px-4 py-2.5 sm:px-6">
          <button type="button" className="btn px-2 lg:hidden" aria-label="Open menu" onClick={() => setMenu(true)}>
            <Menu size={17} />
          </button>
          <div className="order-last w-full min-w-0 sm:order-none sm:w-auto sm:flex-1">
            {meta.data &&
              (page?.filters ? (
                <FilterBar meta={meta.data} />
              ) : (
                page?.fixed && <span className="text-[13px] text-ink2">{page.fixed}</span>
              ))}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              className="btn px-2"
              onClick={toggle}
              aria-label={tokens.dark ? 'Switch to light mode' : 'Switch to dark mode'}
              title={tokens.dark ? 'Light mode' : 'Dark mode'}
            >
              {tokens.dark ? <Sun size={16} /> : <Moon size={16} />}
            </button>
            <ExportMenu />
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-[1560px] px-4 pb-14 pt-6 sm:px-6">
        {DEMO && (
          <p className="mb-5 rounded-lg bg-soft px-3.5 py-2 text-[12.5px] text-ink2">
            Online demo with recorded answers. Filters work one at a time, for the last 12 months. Edits stay in this
            browser tab. <Out href="https://github.com/Tipusultan199/weatheriq">Code and documents on GitHub</Out>
          </p>
        )}
        {page && (
          <div className="mb-5">
            <h1 className="text-[24px] font-semibold leading-tight tracking-tight">{page.title}</h1>
            <p className="mt-1 max-w-3xl text-[14px] text-ink2">{page.lead}</p>
          </div>
        )}
        {meta.error ? (
          <ErrorBox error={meta.error} retry={() => meta.refetch()} />
        ) : !meta.data ? (
          <Loading height={420} />
        ) : (
          <Suspense fallback={<Loading height={420} />}>
            <Outlet />
          </Suspense>
        )}
        <footer className="mt-10 border-t pt-4 text-[12px] leading-relaxed text-ink3">
          {meta.data?.note} Tyvek®, FlexWrap™ and StraightFlash™ are trademarks of affiliates of DuPont de Nemours, Inc.
          This independent portfolio project is not connected with or endorsed by DuPont.
        </footer>
      </main>
    </div>
  )
}
