import { useQuery } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { BarList, Scatter, TrendChart, type Dots } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, Drawer, Facts, Kpi, Ready, Segmented, type Tone } from '../components/ui'
import { get } from '../lib/api'
import { useFiltered } from '../lib/filters'
import { date, fmt, number, pct, plural, usd } from '../lib/format'
import type { CustomerDetail, CustomerRow, Customers, Distributor } from '../lib/types'

const SEGMENT: Record<string, { tone: Tone; text: string }> = {
  'Protect and grow': { tone: 'good', text: 'Large and above average margin' },
  'Fix profitability': { tone: 'bad', text: 'Large but below average margin' },
  Develop: { tone: 'brand', text: 'Medium size, grows more than 10%' },
  Maintain: { tone: 'neutral', text: 'Medium size, stable' },
  'Serve at low cost': { tone: 'neutral', text: 'Small: online orders, no rush freight' },
}

function Detail({ id, onClose }: { id: number; onClose: () => void }) {
  const query = useQuery({ queryKey: ['customer', id], queryFn: () => get<CustomerDetail>(`customers/${id}`) })
  const c = query.data?.customer
  return (
    <Drawer
      title={c?.customer_name ?? 'Customer'}
      sub={c && `${c.customer_type}, ${c.channel_name}, ${c.state_name}`}
      onClose={onClose}
    >
      <Ready query={query}>
        {(d) => {
          const t = d.totals,
            p = d.price
          return (
            <>
              <Card title="Last 12 months">
                <Facts
                  items={[
                    ['Net sales', usd(t.net_sales)],
                    ['Contribution', usd(t.contribution)],
                    ['Contribution margin', pct(t.contribution_margin)],
                    ['Price realization', pct(t.realization)],
                    ['Trade discount in contract', pct(d.customer.trade_discount)],
                    ['Rebates', usd(t.rebate)],
                    ['Returns', usd(t.returns)],
                    ['Freight', usd(t.freight_cost)],
                    ['Customer since', date(d.customer.customer_since)],
                    ['Buys through', d.customer.distributor_name ?? 'Direct'],
                  ]}
                />
              </Card>
              {p && (
                <Card
                  title="Price position"
                  right={
                    <Badge tone={p.action === 'Keep' ? 'good' : 'warn'} icon>
                      {p.action === 'Keep' ? 'No change needed' : 'Review'}
                    </Badge>
                  }
                >
                  <p>
                    {p.action === 'Keep'
                      ? 'Discount and service cost are in line with similar customers.'
                      : `${p.action}. Expected contribution ${usd(p.contribution_effect, true)} a year.`}
                  </p>
                  <div className="mt-2">
                    <Facts
                      items={[
                        ['Total discount', pct(p.discount_rate)],
                        [`Median of ${p.peer_count} similar customers`, pct(p.peer_discount)],
                        ['Rush orders', pct(p.rush_share)],
                        ['Freight, share of net sales', pct(p.freight_rate)],
                        ['Freight of similar customers', pct(p.peer_freight)],
                        ['Return rate', pct(p.return_rate)],
                      ]}
                    />
                  </div>
                </Card>
              )}
              <TrendChart
                title="Net sales by month"
                height={210}
                x={d.months.map((m) => m.month)}
                series={[{ name: 'Net sales', data: d.months.map((m) => m.net_sales), type: 'bar' }]}
                format="usd"
              />
              <BarList
                title="Net sales by product family"
                sub="Last 12 months."
                rows={d.families}
                name="name"
                value="net_sales"
                format="usd"
                extra={[{ key: 'margin', label: 'Contribution margin', format: 'pct' }]}
              />
            </>
          )
        }}
      </Ready>
    </Drawer>
  )
}

const CUSTOMERS: Column<CustomerRow>[] = [
  { key: 'customer_name', label: 'Customer', width: 210 },
  { key: 'segment', label: 'Segment', render: (r) => <Badge tone={SEGMENT[r.segment]?.tone}>{r.segment}</Badge> },
  { key: 'channel', label: 'Channel' },
  { key: 'state', label: 'State' },
  { key: 'net_sales', label: 'Net sales', format: 'usd', bar: true },
  { key: 'growth', label: 'Growth', delta: 'pct' },
  { key: 'contribution', label: 'Contribution', format: 'usd' },
  { key: 'margin', label: 'Margin', format: 'pct' },
  {
    key: 'discount_rate',
    label: 'Discount',
    format: 'pct',
    help: 'All discounts and rebates as a share of list sales',
  },
  { key: 'rush_share', label: 'Rush orders', format: 'pct' },
  { key: 'orders', label: 'Orders', format: 'num' },
  { key: 'last_order', label: 'Last order', format: 'date' },
]
const DISTRIBUTORS: Column<Distributor>[] = [
  { key: 'distributor_name', label: 'Distributor', width: 220 },
  {
    key: 'flagged',
    label: 'Discount check',
    value: (r) => (r.flagged ? 'Above policy' : 'In line'),
    render: (r) => (
      <Badge tone={r.flagged ? 'bad' : 'good'} icon>
        {r.flagged ? 'Above policy' : 'In line'}
      </Badge>
    ),
  },
  { key: 'state', label: 'State' },
  { key: 'agreement_tier', label: 'Rebate tier' },
  { key: 'net_sales', label: 'Net sales', format: 'usd', bar: true },
  { key: 'margin', label: 'Contribution margin', format: 'pct' },
  { key: 'special_share', label: 'Lines with special discount', format: 'pct' },
  {
    key: 'special_rate',
    label: 'Special discount rate',
    format: 'pct',
    help: 'Special discounts as a share of list sales. The median distributor is below 1%.',
  },
  { key: 'leakage', label: 'Outside policy', format: 'usd' },
  { key: 'rebate', label: 'Rebates', format: 'usd' },
  { key: 'customers', label: 'Customers', format: 'num' },
]

export default function CustomersPage() {
  const query = useFiltered<Customers>('customers')
  const [open, setOpen] = useState<number | null>(null)
  const [which, setWhich] = useState<'all' | 'flagged'>('flagged')
  const close = useCallback(() => setOpen(null), [])
  const d = query.data
  const groups = useMemo<Dots[]>(() => {
    if (!d) return []
    const pick = (f: (s: string) => boolean) =>
      d.points
        .filter((p) => f(p[2]))
        .map((p, i) => ({ x: Math.max(p[0], 100), y: p[1], label: p[3], id: `${p[3]}|${i}` }))
    return [
      { name: 'Large, below average margin', color: 's5', points: pick((s) => s === 'Fix profitability') },
      { name: 'Large, above average margin', color: 's1', points: pick((s) => s === 'Protect and grow') },
      {
        name: 'Other customers',
        color: 'muted',
        points: pick((s) => s !== 'Fix profitability' && s !== 'Protect and grow'),
      },
    ]
  }, [d])
  const marks = useMemo(
    () =>
      d?.average_margin
        ? [{ value: d.average_margin, label: `Average ${pct(d.average_margin)}`, axis: 'y' as const }]
        : [],
    [d],
  )
  return (
    <>
      <Ready query={query} height={640}>
        {(d) => {
          const fix = d.segments.find((s) => s.segment === 'Fix profitability')
          const flagged = d.distributors.filter((x) => x.flagged)
          return (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Kpi
                  label="Active customers"
                  value={d.count}
                  format="num"
                  note={`${number(d.distributors.length)} distributors`}
                />
                <Kpi
                  label="Sales from the top 10%"
                  value={d.top_tenth.share}
                  format="pct"
                  note={`The ${number(d.top_tenth.customers)} largest customers`}
                />
                <Kpi
                  label="Sales at below-average margin"
                  value={fix?.net_sales}
                  format="usd"
                  note={
                    fix
                      ? `${plural(fix.customers, 'large customer')} at ${pct(fix.margin)} margin`
                      : 'No large customer below average'
                  }
                />
                <Kpi
                  label="Distributors above policy"
                  value={flagged.length}
                  format="num"
                  note={`${usd(flagged.reduce((t, x) => t + x.leakage, 0))} of discount outside the policy`}
                />
              </div>
              <div className="grid gap-5 xl:grid-cols-5">
                <Scatter
                  className="xl:col-span-3"
                  title="Sales and margin of each customer"
                  sub="The 1,200 largest customers. Sales on a logarithmic scale."
                  groups={groups}
                  xFormat="usd"
                  yFormat="pct"
                  xName="Net sales"
                  yName="Contribution margin"
                  log
                  marks={marks}
                  height={400}
                />
                <Card className="xl:col-span-2" title="Customer segments" sub={d.label}>
                  <Table
                    name="Customer segments"
                    rows={d.segments}
                    id={(s) => s.segment}
                    sort="net_sales"
                    columns={[
                      {
                        key: 'segment',
                        label: 'Segment',
                        wrap: true,
                        render: (s) => (
                          <span>
                            <span className="font-medium">{s.segment}</span>
                            {SEGMENT[s.segment] && (
                              <span className="block text-[12px] font-normal text-ink3">{SEGMENT[s.segment].text}</span>
                            )}
                          </span>
                        ),
                      },
                      { key: 'customers', label: 'Customers', format: 'num' },
                      { key: 'net_sales', label: 'Net sales', format: 'usd' },
                      { key: 'share', label: 'Share', format: 'pct' },
                      { key: 'margin', label: 'Margin', format: 'pct' },
                    ]}
                  />
                </Card>
              </div>
              <Card
                title="Distributors and special discounts"
                sub={`A distributor is flagged when its special discounts are far above those of other distributors and outside the approval rules. Median rate: ${fmt(d.distributors[0]?.median_rate, 'pct')} of list sales.`}
                right={
                  <Segmented
                    label="Distributors"
                    value={which}
                    onChange={setWhich}
                    options={[
                      { id: 'flagged', label: `Flagged (${flagged.length})` },
                      { id: 'all', label: 'All' },
                    ]}
                  />
                }
              >
                <Table
                  name="Distributors"
                  columns={DISTRIBUTORS}
                  rows={which === 'flagged' ? flagged : d.distributors}
                  id={(r) => r.distributor_id}
                  sort="leakage"
                  search={['distributor_name', 'state', 'region']}
                  empty="No distributor is above the policy for this selection"
                />
              </Card>
              <Card
                title="Customers"
                sub={`The ${number(d.customers.length)} largest of ${number(d.count)}. Select a customer for details.`}
              >
                <Table
                  name="Customers"
                  columns={CUSTOMERS}
                  rows={d.customers}
                  id={(r) => r.customer_id}
                  sort="net_sales"
                  search={['customer_name', 'state', 'channel', 'segment']}
                  onRow={(r) => setOpen(r.customer_id)}
                />
              </Card>
            </>
          )
        }}
      </Ready>
      {open != null && <Detail id={open} onClose={close} />}
    </>
  )
}
