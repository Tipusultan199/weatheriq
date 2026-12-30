import { useMemo, useState } from 'react'
import { BarList, TrendChart, Waterfall } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, Empty, Kpi, Ready, Segmented } from '../components/ui'
import { useFiltered } from '../lib/filters'
import { pct, usd } from '../lib/format'
import type { Profitability, Row } from '../lib/types'

type Measure = 'gross_profit' | 'contribution'
type Against = 'year' | 'before'
const COSTS = [
  ['Material', 'material_cost', 's1'],
  ['Conversion', 'conversion_cost', 's2'],
  ['Plant overhead', 'overhead_cost', 's3'],
  ['Freight', 'freight_cost', 's4'],
] as const

function BridgeCard({ d }: { d: Profitability }) {
  const [measure, setMeasure] = useState<Measure>('gross_profit')
  const [against, setAgainst] = useState<Against>('year')
  const b = against === 'before' ? d.bridge_previous : measure === 'contribution' ? d.bridge_contribution : d.bridge
  const same = d.bridge_previous.prior_label === d.bridge.prior_label
  const right = (
    <>
      {against === 'year' && (
        <Segmented
          label="Profit measure"
          value={measure}
          onChange={setMeasure}
          options={[
            { id: 'gross_profit', label: 'Gross profit' },
            { id: 'contribution', label: 'Contribution' },
          ]}
        />
      )}
      {!same && (
        <Segmented
          label="Compare with"
          value={against}
          onChange={setAgainst}
          options={[
            { id: 'year', label: 'Last year' },
            { id: 'before', label: 'Period before' },
          ]}
        />
      )}
    </>
  )
  const word = b.measure === 'contribution' ? 'Contribution' : 'Gross profit'
  if (!b.steps.length || b.start == null || b.end == null)
    return (
      <Card title="Why profit changed" right={right}>
        <Empty title="No earlier period to compare with">Choose a period that starts in 2022 or later.</Empty>
      </Card>
    )
  let run = b.start,
    least = Math.min(b.start, b.end),
    most = Math.max(b.start, b.end)
  for (const s of b.steps) {
    run += s.value
    least = Math.min(least, run)
    most = Math.max(most, run)
  }
  const unit = 10 ** Math.floor(Math.log10(most))
  const from = Math.max(Math.floor((least - (most - least) * 0.5) / (unit / 10)) * (unit / 10), 0)
  const steps = [
    { label: b.prior_label, value: b.start, kind: 'total' as const },
    ...b.steps.map((s) => ({ label: s.label, value: s.value, kind: 'step' as const })),
    { label: b.label, value: b.end, kind: 'total' as const },
  ]
  const sorted = [...b.steps].sort((x, y) => x.value - y.value)
  return (
    <Waterfall
      title={`Why ${word.toLowerCase()} changed`}
      right={right}
      steps={steps}
      format="usd"
      from={from}
      height={330}
      sub={`${word} moved from ${usd(b.start)} to ${usd(b.end)} (${usd(b.change, true)}). Largest burden: ${sorted[0].label.toLowerCase()} (${usd(sorted[0].value, true)}). Largest help: ${sorted[sorted.length - 1].label.toLowerCase()} (${usd(sorted[sorted.length - 1].value, true)}). ${from ? `The axis starts at ${usd(from)}.` : ''}`}
    >
      <p className="mt-3 text-[12.5px] text-ink3">
        Volume: change in total units at last period’s average profit. Mix: shift between products, channels and
        regions. All other steps: change per unit, times this period’s units. The steps add up to the total change
        exactly.
      </p>
    </Waterfall>
  )
}

/** One table with every price and cost step as a share of list sales. */
function FamilyTable({ rows }: { rows: Profitability['families'] }) {
  const share = (k: string) => (r: Row) => (r.gross_sales ? Number(r[k] ?? 0) / Number(r.gross_sales) : null)
  const columns: Column<Row & { name: string }>[] = [
    { key: 'name', label: 'Family' },
    { key: 'net_sales', label: 'Net sales', format: 'usd' },
    { key: 'trade_discount', label: 'Trade discount', format: 'pct', value: share('trade_discount') },
    { key: 'special_discount', label: 'Special discount', format: 'pct', value: share('special_discount') },
    { key: 'rebate', label: 'Rebates', format: 'pct', value: share('rebate') },
    { key: 'returns', label: 'Returns', format: 'pct', value: share('returns') },
    { key: 'net_share', label: 'Net sales share', format: 'pct', value: share('net_sales') },
    { key: 'material_cost', label: 'Material', format: 'pct', value: share('material_cost') },
    {
      key: 'plant',
      label: 'Conversion and overhead',
      format: 'pct',
      value: (r) => (Number(r.conversion_cost) + Number(r.overhead_cost)) / Number(r.gross_sales),
    },
    { key: 'freight_cost', label: 'Freight', format: 'pct', value: share('freight_cost') },
    { key: 'contribution_share', label: 'Contribution share', format: 'pct', value: share('contribution') },
    {
      key: 'contribution_margin',
      label: 'Contribution margin',
      format: 'pct',
      help: 'Contribution as a share of net sales',
    },
  ]
  return <Table name="Profit structure by family" columns={columns} rows={rows} id={(r) => r.name} sort="net_sales" />
}

export default function ProfitabilityPage() {
  const query = useFiltered<Profitability>('profitability')
  const [only, setOnly] = useState<'all' | 'over'>('all')
  const d = query.data
  const costs = useMemo(
    () =>
      d && {
        x: d.unit_economics.map((u) => u.month),
        series: COSTS.map(([name, k, color]) => ({ name, color, data: d.unit_economics.map((u) => u[k]) })),
      },
    [d],
  )
  return (
    <Ready query={query} height={640}>
      {(d) => {
        const t = d.totals
        const rebates = only === 'over' ? d.rebates.filter((r) => (r.overpaid ?? 0) > 1) : d.rebates
        return (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi
                label="Gross margin"
                value={t.gross_margin}
                format="pct"
                note={`${usd(t.gross_profit)} gross profit`}
              />
              <Kpi
                label="Contribution margin"
                value={t.contribution_margin}
                format="pct"
                note={`${usd(t.contribution)} contribution`}
              />
              <Kpi
                label="Price realization"
                value={t.realization}
                format="pct"
                note={`${usd((t.gross_sales ?? 0) - (t.net_sales ?? 0))} given away between list and net price`}
              />
              <Kpi
                label="Discount leakage"
                value={t.leakage}
                format="usd"
                note={`${pct((t.leakage ?? 0) / (t.special_discount || 1), 0)} of special discounts are outside the policy`}
                help="Special discounts without an approval code, or the part above the channel limit"
              />
            </div>
            <BridgeCard d={d} />
            <Waterfall
              title="From list price to contribution"
              sub={d.label}
              steps={d.waterfall.map((w) => ({ label: w.label, value: w.value, kind: w.kind }))}
              format="usd"
              height={330}
              costsAreNeutral
            />
            <div className="grid gap-5 xl:grid-cols-2">
              {costs && (
                <TrendChart
                  title="Cost per unit"
                  sub="Dollars per unit sold, at least the last 24 months."
                  x={costs.x}
                  series={costs.series}
                  format="usd2"
                  height={270}
                  zero
                />
              )}
              <TrendChart
                title="Plastic resin price index"
                sub="Producer price index for plastic resins, a driver of material cost (public data, Bureau of Labor Statistics)."
                x={d.unit_economics.map((u) => u.month)}
                series={[{ name: 'Resin price index', data: d.unit_economics.map((u) => u.resin_index), color: 's2' }]}
                format="num1"
                height={270}
              />
            </div>
            <Card
              title="Profit structure by product family"
              sub="Each step as a share of list sales. Compare a column to see which family gives away or costs more."
            >
              <FamilyTable rows={d.families} />
            </Card>
            <div className="grid gap-5 xl:grid-cols-5">
              <TrendChart
                className="xl:col-span-3"
                title="Special discounts outside the policy"
                sub="Dollars per month without an approval code or above the channel limit."
                x={d.leakage.map((l) => l.month)}
                series={[
                  { name: 'Outside the policy', data: d.leakage.map((l) => l.leakage), type: 'bar', color: 's5' },
                ]}
                format="usd"
                height={260}
              />
              <BarList
                className="xl:col-span-2"
                title="Outside the policy by channel"
                sub={d.label}
                rows={d.leakage_by_channel}
                name="name"
                value="leakage"
                format="usd"
                color="s5"
                extra={[
                  { key: 'rate', label: 'Share of list sales', format: 'pct' },
                  { key: 'special_discount', label: 'All special discounts', format: 'usd' },
                ]}
              />
            </div>
            <Card
              title="Rebate tracking"
              sub={`${d.rebate_label}: ${usd(d.rebate_totals.accrued)} accrued, ${usd(d.rebate_totals.earned)} earned, ${usd(d.rebate_totals.paid)} paid, ${usd(d.rebate_totals.overpaid)} paid too much.`}
              right={
                <Segmented
                  label="Partners"
                  value={only}
                  onChange={setOnly}
                  options={[
                    { id: 'all', label: 'All' },
                    { id: 'over', label: 'Overpaid' },
                  ]}
                />
              }
            >
              <Table
                name="Rebate tracking"
                rows={rebates}
                id={(r) => `${r.partner_type}${r.partner_id}`}
                sort={only === 'over' ? 'overpaid' : 'accrued'}
                search={['partner', 'agreement_tier']}
                page={8}
                columns={[
                  { key: 'partner', label: 'Partner', width: 190 },
                  { key: 'agreement_tier', label: 'Agreed tier' },
                  { key: 'earned_tier', label: 'Reached tier' },
                  { key: 'eligible_sales', label: 'Eligible sales', format: 'usd' },
                  { key: 'accrued', label: 'Accrued', format: 'usd' },
                  { key: 'earned', label: 'Earned', format: 'usd' },
                  { key: 'paid', label: 'Paid', format: 'usd' },
                  {
                    key: 'overpaid',
                    label: 'Paid too much',
                    format: 'usd',
                    render: (r) =>
                      (r.overpaid ?? 0) > 1 ? (
                        <Badge tone="bad" icon>
                          {usd(r.overpaid)}
                        </Badge>
                      ) : (
                        '–'
                      ),
                  },
                ]}
              />
            </Card>
            <p className="text-[12.5px] text-ink3">
              Rebates are settled by quarter, so the rebate table covers full quarters.
            </p>
          </>
        )
      }}
    </Ready>
  )
}
