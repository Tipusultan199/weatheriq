import { AlertTriangle, ArrowRight, CheckCircle2, Info, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { TrendChart, UsMap } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Card, Delta, Facts, Kpi, Ready, Segmented } from '../components/ui'
import { useFiltered, useFilters, useMeta } from '../lib/filters'
import { fmt, month, number, pct, usd, type Format } from '../lib/format'
import type { Insight, Kpis, Month, Overview, Slice } from '../lib/types'
import { pagePath, pageTitle } from '../pages'

export function KpiRow({ k, trend, lastMonth }: { k: Kpis; trend: Month[]; lastMonth: string }) {
  const money = (id: 'net_sales' | 'gross_profit') => (
    <Kpi
      label={id === 'net_sales' ? 'Net sales' : 'Gross profit'}
      value={k[id].value}
      format="usd"
      spark={trend.map((t) => t[id])}
      delta={<Delta value={k[id].yoy} suffix="vs. last year" />}
      note={
        k[id].budget != null ? (
          <Delta value={k[id].budget_variance} suffix="vs. budget" />
        ) : (
          'No budget at channel level'
        )
      }
      help={
        id === 'net_sales'
          ? 'List sales minus trade, volume, promotional and special discounts, rebates, cash discounts and returns'
          : 'Net sales minus material, conversion and plant overhead'
      }
    />
  )
  const share = (
    id: 'gross_margin' | 'contribution_margin' | 'realization',
    label: string,
    help: string,
    spark?: (number | null)[],
  ) => (
    <Kpi
      label={label}
      value={k[id].value}
      format="pct"
      spark={spark}
      delta={<Delta value={k[id].change} kind="pts" suffix="vs. last year" />}
      note={<Delta value={k[id].mom} kind="pts" suffix="vs. prior month" />}
      help={help}
    />
  )
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3 2xl:grid-cols-6" data-last-month={lastMonth}>
      {money('net_sales')}
      {money('gross_profit')}
      {share(
        'gross_margin',
        'Gross margin',
        'Gross profit as a share of net sales',
        trend.map((t) => t.gross_margin),
      )}
      {share(
        'contribution_margin',
        'Contribution margin',
        'Gross profit minus freight and commission, as a share of net sales',
        trend.map((t) => t.contribution_margin),
      )}
      <Kpi
        label="Average selling price"
        value={k.asp.value}
        format="usd2"
        spark={trend.map((t) => t.asp)}
        delta={<Delta value={k.asp.yoy} suffix="vs. last year" />}
        note={
          k.price_per_sqft.value == null
            ? undefined
            : `${(k.price_per_sqft.value * 100).toFixed(1)}¢ per sq ft of product`
        }
        help="Net sales per unit sold (roll, tape or pail)"
      />
      {share(
        'realization',
        'Price realization',
        'Net sales as a share of list sales: what is left of the list price after all discounts',
      )}
    </div>
  )
}

const ICON = { good: CheckCircle2, bad: AlertTriangle, neutral: Info }
const INK = { good: 'text-good', bad: 'text-bad', neutral: 'text-ink3' }
export function Insights({ items, value }: { items: Insight[]; value?: boolean }) {
  const { search } = useLocation()
  return (
    <ul className="divide-y">
      {items.map((i) => {
        const Icon = ICON[i.tone]
        return (
          <li key={i.id} className="flex gap-3 py-3 first:pt-0 last:pb-0">
            <Icon
              size={17}
              className={`mt-0.5 shrink-0 ${INK[i.tone]}`}
              aria-label={i.tone === 'good' ? 'Positive' : i.tone === 'bad' ? 'Needs attention' : 'Information'}
            />
            <div className="min-w-0 flex-1">
              <div className="flex items-start justify-between gap-3">
                <span className="font-medium leading-snug">{i.title}</span>
                {value && i.impact_usd != null && (
                  <span className="num shrink-0 font-semibold">{usd(i.impact_usd)}</span>
                )}
              </div>
              <p className="mt-0.5 text-[13px] text-ink2">
                {i.detail}{' '}
                <Link
                  className="link inline-flex items-center gap-0.5 whitespace-nowrap"
                  to={{ pathname: pagePath(i.page), search }}
                >
                  {pageTitle(i.page)}
                  <ArrowRight size={12} aria-hidden />
                </Link>
              </p>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

type MapMetric = 'net_sales' | 'growth' | 'contribution_margin'
const METRICS: Record<MapMetric, { label: string; format: Format; name: string }> = {
  net_sales: { label: 'Net sales', format: 'usd', name: 'Net sales' },
  growth: { label: 'Growth', format: 'change', name: 'Growth vs. last year' },
  contribution_margin: { label: 'Margin', format: 'pct', name: 'Contribution margin' },
}
export function SalesMap({
  states,
  average,
  title = 'Sales by state',
  className,
}: {
  states: Slice[]
  average: number | null
  title?: string
  className?: string
}) {
  const { data: meta } = useMeta()
  const { set, params } = useFilters()
  const [metric, setMetric] = useState<MapMetric>('net_sales')
  const [picked, setPicked] = useState<string | null>(null)
  const values = useMemo(() => Object.fromEntries(states.map((s) => [s.name, s[metric]])), [states, metric])
  const by = useMemo(() => Object.fromEntries(states.map((s) => [s.name, s])), [states])
  if (!meta) return null
  const m = METRICS[metric]
  const ranked = states.filter((x) => x[metric] != null).sort((a, b) => b[metric]! - a[metric]!)
  const s = picked ? by[picked] : null
  const info = picked ? meta.states.find((x) => x.state === picked) : null
  return (
    <UsMap
      className={className}
      title={title}
      sub="Select a state for details."
      states={meta.states}
      values={values}
      format={m.format}
      name={m.name}
      middle={metric === 'growth' ? 0 : metric === 'contribution_margin' ? (average ?? 0.33) : undefined}
      selected={picked}
      onSelect={(x) => setPicked(x === picked ? null : x)}
      details={(x) =>
        by[x]
          ? [
              ['Net sales', usd(by[x].net_sales)],
              ['Growth', pct(by[x].growth, 1, true)],
              ['Contribution margin', pct(by[x].contribution_margin)],
            ]
          : []
      }
      right={
        <Segmented
          label="Map metric"
          value={metric}
          onChange={setMetric}
          options={(Object.keys(METRICS) as MapMetric[]).map((k) => ({ id: k, label: METRICS[k].label }))}
        />
      }
    >
      {!info && ranked.length > 8 && (
        <div className="mt-4 grid gap-x-10 gap-y-3 sm:grid-cols-2">
          {(
            [
              ['Highest', ranked.slice(0, 4)],
              ['Lowest', ranked.slice(-4).reverse()],
            ] as const
          ).map(([label, list]) => (
            <div key={label}>
              <h3 className="border-b pb-1 text-[12px] font-medium text-ink2">{label}</h3>
              <ul className="num text-[13px]">
                {list.map((x) => (
                  <li key={x.name} className="flex justify-between gap-4 pt-1.5">
                    <button type="button" className="link text-ink hover:text-brand" onClick={() => setPicked(x.name)}>
                      {meta.states.find((y) => y.state === x.name)?.state_name}
                    </button>
                    <span>{fmt(x[metric], m.format)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      {info && (
        <div className="mt-4 rounded-lg bg-soft p-4" data-state-panel>
          <div className="mb-2 flex items-center justify-between gap-2">
            <h3 className="font-semibold">
              {info.state_name} <span className="font-normal text-ink2">{info.region}</span>
            </h3>
            <span className="flex gap-2">
              {params.region !== info.region && (
                <button type="button" className="btn py-1" onClick={() => set({ region: info.region })}>
                  Filter to {info.region}
                </button>
              )}
              <button
                type="button"
                className="btn px-1.5 py-1"
                onClick={() => setPicked(null)}
                aria-label="Close state details"
              >
                <X size={14} />
              </button>
            </span>
          </div>
          {s ? (
            <Facts
              columns={3}
              items={[
                ['Net sales', usd(s.net_sales)],
                ['Growth vs. last year', <Delta key="g" value={s.growth} />],
                ['Gross margin', pct(s.gross_margin)],
                ['Contribution', usd(s.contribution)],
                ['Contribution margin', pct(s.contribution_margin)],
                ['Units', number(s.units)],
              ]}
            />
          ) : (
            <p className="text-ink2">No sales in this state for the current filters.</p>
          )}
        </div>
      )}
    </UsMap>
  )
}

export const sliceColumns = (label: string, bar = true): Column<Slice>[] => [
  { key: 'name', label },
  { key: 'net_sales', label: 'Net sales', format: 'usd', bar },
  { key: 'growth', label: 'Growth', delta: 'pct' },
  { key: 'gross_margin', label: 'Gross margin', format: 'pct' },
  {
    key: 'margin_change',
    label: 'Change',
    delta: 'pts',
    value: (r) => (r.prior_gross_margin == null ? null : r.gross_margin - r.prior_gross_margin),
    help: 'Change of the gross margin vs. last year',
  },
  { key: 'contribution', label: 'Contribution', format: 'usd' },
]

export function SalesTrend({ trend, className, title }: { trend: Month[]; className?: string; title?: string }) {
  const [metric, setMetric] = useState<'net_sales' | 'gross_profit'>('net_sales')
  const [against, setAgainst] = useState<'budget' | 'prior'>('budget')
  const budget = trend.some((t) => t.budget_net_sales != null)
  const use = budget ? against : 'prior'
  const series = useMemo(
    () => [
      { name: 'Actual', type: 'bar' as const, data: trend.map((t) => t[metric]) },
      use === 'budget'
        ? { name: 'Budget', color: 'ink3' as const, dash: true, data: trend.map((t) => t[`budget_${metric}`]) }
        : { name: 'Last year', color: 's3' as const, data: trend.map((t) => t[`prior_${metric}`]) },
    ],
    [trend, metric, use],
  )
  const x = useMemo(() => trend.map((t) => t.month), [trend])
  return (
    <TrendChart
      className={className}
      title={title ?? (metric === 'net_sales' ? 'Net sales by month' : 'Gross profit by month')}
      x={x}
      series={series}
      format="usd"
      height={300}
      right={
        <>
          <Segmented
            label="Measure"
            value={metric}
            onChange={setMetric}
            options={[
              { id: 'net_sales', label: 'Net sales' },
              { id: 'gross_profit', label: 'Gross profit' },
            ]}
          />
          {budget && (
            <Segmented
              label="Compare with"
              value={against}
              onChange={setAgainst}
              options={[
                { id: 'budget', label: 'Budget' },
                { id: 'prior', label: 'Last year' },
              ]}
            />
          )}
        </>
      }
    />
  )
}

export default function OverviewPage() {
  const query = useFiltered<Overview>('overview')
  const { active } = useFilters()
  return (
    <Ready query={query} height={640}>
      {(d) => (
        <>
          <KpiRow k={d.kpis} trend={d.trend} lastMonth={d.last_month} />
          <div className="grid gap-5 xl:grid-cols-3">
            <SalesTrend trend={d.trend} className="xl:col-span-2" />
            <Card title="What changed" sub={d.label}>
              <Insights items={d.insights} />
            </Card>
          </div>
          <div className="grid gap-5 xl:grid-cols-3">
            <SalesMap states={d.states} average={d.kpis.contribution_margin.value} className="xl:col-span-2" />
            <Card
              title="Where to act first"
              sub={`Yearly value at stake, largest first.${active.length ? ' Not affected by the filters.' : ''}`}
            >
              <Insights items={d.opportunities} value />
            </Card>
          </div>
          <div className="grid gap-5 xl:grid-cols-2">
            <Card title="Product families">
              <Table
                name="Product families"
                columns={sliceColumns('Family', false)}
                rows={d.families}
                id={(r) => r.name}
                sort="net_sales"
              />
            </Card>
            <Card title="Sales channels">
              <Table
                name="Sales channels"
                columns={sliceColumns('Channel', false)}
                rows={d.channels}
                id={(r) => r.name}
                sort="net_sales"
              />
            </Card>
          </div>
          <p className="text-[12.5px] text-ink3">
            Period: {d.label}. Last month in the data: {month(d.last_month)}. Growth compares with the same months one
            year earlier.
          </p>
        </>
      )}
    </Ready>
  )
}
