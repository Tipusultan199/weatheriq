import { ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { BarList, Heatmap, TrendChart } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Card, Delta, Empty, Kpi, Ready, Segmented } from '../components/ui'
import { useFiltered, useMeta } from '../lib/filters'
import { monthName, type Format } from '../lib/format'
import type { Meta, Sales, Slice } from '../lib/types'
import { SalesMap, sliceColumns } from './Overview'

type View = 'region' | 'product' | 'channel'
type Measure = 'net_sales' | 'units' | 'asp'
const MEASURES: { id: Measure; label: string; format: Format }[] = [
  { id: 'net_sales', label: 'Net sales', format: 'usd' },
  { id: 'units', label: 'Units', format: 'num' },
  { id: 'asp', label: 'Average price', format: 'usd2' },
]

/** Region > state, or family > product line > product. */
function Explorer({ d, meta }: { d: Sales; meta: Meta }) {
  const [view, setView] = useState<View>('region')
  const [path, setPath] = useState<string[]>([])
  const { rows, level, deeper } = useMemo(() => {
    if (view === 'channel') return { rows: d.by_channel, level: 'Channel', deeper: false }
    if (view === 'region') {
      if (!path.length) return { rows: d.by_region, level: 'Region', deeper: true }
      const inside = new Map(meta.states.filter((s) => s.region === path[0]).map((s) => [s.state, s.state_name]))
      return {
        rows: d.by_state.filter((r) => inside.has(r.name)).map((r) => ({ ...r, name: inside.get(r.name)! })),
        level: 'State',
        deeper: false,
      }
    }
    if (!path.length) return { rows: d.by_family, level: 'Family', deeper: true }
    if (path.length === 1) {
      const lines = new Set(meta.skus.filter((s) => s.family === path[0]).map((s) => s.product_line))
      return { rows: d.by_product_line.filter((r) => lines.has(r.name)), level: 'Product line', deeper: true }
    }
    const names = new Map(meta.skus.filter((s) => s.product_line === path[1]).map((s) => [s.sku_code, s.product_name]))
    return {
      rows: d.by_sku.filter((r) => names.has(r.name)).map((r) => ({ ...r, name: names.get(r.name)! })),
      level: 'Product',
      deeper: false,
    }
  }, [view, path, d, meta])
  const root = { region: 'All regions', product: 'All families', channel: 'All channels' }[view]
  const changes = useMemo(
    () =>
      rows
        .filter((r) => r.prior_net_sales != null)
        .map((r) => ({
          name: r.name,
          change: r.net_sales - r.prior_net_sales!,
          net_sales: r.net_sales,
          growth: r.growth,
        }))
        .sort((a, b) => b.change - a.change)
        .slice(0, 25),
    [rows],
  )
  const columns = useMemo<Column<Slice>[]>(
    () => [
      ...sliceColumns(level),
      { key: 'units', label: 'Units', format: 'num' },
      { key: 'asp', label: 'Average price', format: 'usd2' },
    ],
    [level],
  )
  return (
    <div className="grid gap-5 2xl:grid-cols-5">
      <Card
        className="2xl:col-span-3"
        title="Sales explorer"
        sub={deeper ? 'Select a row to go one level deeper.' : undefined}
        right={
          <Segmented
            label="Break down by"
            value={view}
            onChange={(v) => {
              setView(v)
              setPath([])
            }}
            options={[
              { id: 'region', label: 'Region' },
              { id: 'product', label: 'Product' },
              { id: 'channel', label: 'Channel' },
            ]}
          />
        }
      >
        <nav aria-label="Drill-down level" className="mb-3 flex flex-wrap items-center gap-1 text-[13px]">
          {[root, ...path].map((p, i) => (
            <span key={p} className="inline-flex items-center gap-1">
              {i > 0 && <ChevronRight size={14} className="text-ink3" aria-hidden />}
              {i === path.length ? (
                <span className="font-medium" aria-current="true">
                  {p}
                </span>
              ) : (
                <button type="button" className="link" onClick={() => setPath(path.slice(0, i))}>
                  {p}
                </button>
              )}
            </span>
          ))}
        </nav>
        <Table
          name={`Sales by ${level.toLowerCase()}`}
          columns={columns}
          rows={rows}
          id={(r) => r.name}
          sort="net_sales"
          onRow={deeper ? (r) => setPath([...path, r.name]) : undefined}
          page={13}
        />
      </Card>
      {changes.length ? (
        <BarList
          className="2xl:col-span-2"
          title="Change in net sales vs. last year"
          sub={`By ${level.toLowerCase()}, largest gain first.`}
          rows={changes}
          name="name"
          value="change"
          format="usd"
          diverging
          extra={[
            { key: 'net_sales', label: 'Net sales', format: 'usd' },
            { key: 'growth', label: 'Growth', format: 'change' },
          ]}
        />
      ) : (
        <Card className="2xl:col-span-2" title="Change in net sales vs. last year">
          <Empty title="No earlier year to compare with">Choose a period that starts in 2022 or later.</Empty>
        </Card>
      )}
    </div>
  )
}

export default function SalesPage() {
  const query = useFiltered<Sales>('sales')
  const { data: meta } = useMeta()
  const [measure, setMeasure] = useState<Measure>('net_sales')
  const m = MEASURES.find((x) => x.id === measure)!
  return (
    <Ready query={query} height={640}>
      {(d) => {
        const years = [...new Set(d.season.map((s) => s.year))]
        const k = d.kpis
        return (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi
                label="Net sales"
                value={k.net_sales.value}
                format="usd"
                delta={<Delta value={k.net_sales.yoy} suffix="vs. last year" />}
                note={
                  k.net_sales.budget != null ? (
                    <Delta value={k.net_sales.budget_variance} suffix="vs. budget" />
                  ) : (
                    'No budget at channel level'
                  )
                }
              />
              <Kpi
                label="Units sold"
                value={k.units.value}
                format="num"
                delta={<Delta value={k.units.yoy} suffix="vs. last year" />}
                note={
                  k.units.budget != null ? <Delta value={k.units.budget_variance} suffix="vs. budget" /> : undefined
                }
              />
              <Kpi
                label="Average selling price"
                value={k.asp.value}
                format="usd2"
                delta={<Delta value={k.asp.yoy} suffix="vs. last year" />}
                note={<Delta value={k.asp.mom} suffix="vs. prior month" />}
              />
              <Kpi
                label="Net price per sq ft"
                value={k.price_per_sqft.value}
                format="usd3"
                delta={<Delta value={k.price_per_sqft.yoy} suffix="vs. last year" />}
                note="Comparable across roll sizes"
              />
            </div>
            <div className="grid gap-5 xl:grid-cols-5">
              <TrendChart
                className="xl:col-span-3"
                title={`${m.label} by month`}
                sub="The last 24 months of the period, or the whole period if it is longer."
                x={d.trend.map((t) => t.month)}
                format={m.format}
                height={300}
                series={[
                  { name: m.label, data: d.trend.map((t) => t[measure]), type: measure === 'asp' ? 'line' : 'bar' },
                ]}
                right={<Segmented label="Measure" value={measure} onChange={setMeasure} options={MEASURES} />}
              />
              <Heatmap
                className="xl:col-span-2"
                title="Season"
                sub="Net sales by month and year, all years."
                x={Array.from({ length: 12 }, (_, i) => monthName(i + 1))}
                y={years.map(String)}
                name="Net sales"
                format="usd"
                height={300}
                values={years.map((y) =>
                  Array.from(
                    { length: 12 },
                    (_, i) => d.season.find((s) => s.year === y && s.month === i + 1)?.net_sales ?? null,
                  ),
                )}
              />
            </div>
            {meta && <Explorer d={d} meta={meta} />}
            <SalesMap states={d.by_state} average={k.contribution_margin.value} title="State map" />
          </>
        )
      }}
    </Ready>
  )
}
