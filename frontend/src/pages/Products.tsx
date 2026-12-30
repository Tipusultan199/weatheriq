import { useQuery } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BarList, Scatter, TrendChart } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, Drawer, Facts, Kpi, Out, Ready, type Tone } from '../components/ui'
import { get } from '../lib/api'
import { useFiltered } from '../lib/filters'
import { date, FIELDS, fieldValue, fmt, number, pct, plural, usd } from '../lib/format'
import type { Product, ProductDetail, Slice } from '../lib/types'

export const DECISION: Record<string, Tone> = {
  Raise: 'good',
  'Catch up': 'good',
  'Test first': 'warn',
  Hold: 'neutral',
}
export const STOCK: Record<string, Tone> = {
  Healthy: 'good',
  'Order now': 'warn',
  'Stock-out risk': 'bad',
  Overstock: 'warn',
}

function Detail({ sku, onClose }: { sku: string; onClose: () => void }) {
  const query = useQuery({ queryKey: ['product', sku], queryFn: () => get<ProductDetail>(`products/${sku}`) })
  const p = query.data?.product
  return (
    <Drawer title={p?.product_name ?? sku} sub={p && `${sku}, ${p.family}`} onClose={onClose}>
      <Ready query={query}>
        {(d) => {
          const f = (k: string, format: Parameters<typeof fmt>[1], unit = '') =>
            d.product[k] == null ? 'Not published' : `${fmt(d.product[k], format)}${unit}`
          const a = d.action
          return (
            <>
              <Card
                title="Price recommendation"
                right={
                  <Badge tone={DECISION[a.decision]} icon>
                    {a.decision}
                  </Badge>
                }
              >
                <p className="text-ink2">{a.reason}</p>
                {a.change_pct > 0 && (
                  <p className="mt-2">
                    List price {fmt(a.list_price, 'usd2')} to <b>{fmt(a.new_price, 'usd2')}</b> (
                    {pct(a.change_pct, 1, true)}). Expected contribution {usd(a.contribution_effect, true)} a year,
                    likely between {usd(a.effect_low)} and {usd(a.effect_high)}.
                  </p>
                )}
              </Card>
              <TrendChart
                title="Units sold by month"
                height={200}
                x={d.history.map((h) => h.month)}
                series={[{ name: 'Units', data: d.history.map((h) => h.units), type: 'bar' }]}
                format="num"
              />
              <TrendChart
                title="List price and unit cost"
                sub="Dollars per unit. Unit cost covers material, conversion and plant overhead."
                height={210}
                x={d.history.map((h) => h.month)}
                format="usd2"
                zero
                series={[
                  { name: 'List price', data: d.history.map((h) => h.list_price), color: 's2' },
                  { name: 'Unit cost', data: d.history.map((h) => h.unit_cost), color: 's3' },
                ]}
              />
              <Card
                title="Specifications"
                sub={
                  d.product.spec_url ? (
                    <>
                      Public data from <Out href={d.product.spec_url}>the DuPont product page</Out>
                      {d.product.retrieved ? `, read ${date(d.product.retrieved)}` : ''}.
                    </>
                  ) : undefined
                }
              >
                <Facts
                  items={[
                    ['Coverage', `${number(Number(d.product.coverage_sqft))} sq ft`],
                    ['Vapor permeance (method B)', f('perms_method_b', 'text', ' perms')],
                    ['Vapor permeance (method A)', f('perms_method_a', 'text', ' perms')],
                    [
                      'Water resistance',
                      d.product.water_resistance_cm
                        ? `${f('water_resistance_cm', 'num', ' cm')} (${d.product.water_note})`
                        : f('water_note', 'text'),
                    ],
                    ['UV exposure limit', f('uv_days', 'num', ' days')],
                    ['Basis weight', f('basis_weight_oz_yd2', 'text', ' oz/yd²')],
                    ['Air penetration', f('air_note', 'text')],
                    ['Warranty', f('warranty', 'text')],
                    ['Installation', f('install_method', 'text')],
                  ]}
                />
              </Card>
              {d.stock.length > 0 && (
                <Card title="Stock by distribution center">
                  <Table
                    name={`Stock ${sku}`}
                    rows={d.stock}
                    id={(r) => r.dc}
                    csv={false}
                    columns={[
                      { key: 'location', label: 'Location' },
                      { key: 'closing_units', label: 'Units', format: 'num' },
                      { key: 'days_of_supply', label: 'Days of supply', format: 'num' },
                      { key: 'order_units', label: 'Order proposal', format: 'num' },
                      {
                        key: 'status',
                        label: 'Status',
                        render: (r) => (
                          <Badge tone={STOCK[r.status]} icon>
                            {r.status}
                          </Badge>
                        ),
                      },
                    ]}
                  />
                </Card>
              )}
              {d.prices.length > 0 && (
                <Card title="Public shelf prices">
                  <Table
                    name={`Shelf prices ${sku}`}
                    rows={d.prices}
                    id={(r) => `${r.url}${r.size}`}
                    csv={false}
                    columns={[
                      {
                        key: 'retailer',
                        label: 'Seller',
                        render: (r) => <Out href={String(r.url)}>{String(r.retailer)}</Out>,
                      },
                      { key: 'size', label: 'Size' },
                      { key: 'price_usd', label: 'Price', format: 'usd2' },
                      { key: 'usd_per_sqft', label: 'Per sq ft', format: 'usd3' },
                    ]}
                  />
                </Card>
              )}
              {d.issues.length > 0 && (
                <Card title="Product data issues">
                  <Table
                    name={`Issues ${sku}`}
                    rows={d.issues}
                    id={(r) => String(r.issue_id)}
                    csv={false}
                    columns={[
                      { key: 'system', label: 'System' },
                      { key: 'issue', label: 'Issue', note: (r) => FIELDS[r.field] ?? r.field },
                      { key: 'found', label: 'Found', value: (r) => fieldValue(r.field, r.found) },
                      { key: 'expected', label: 'Expected', value: (r) => fieldValue(r.field, r.expected, 'No value') },
                      { key: 'status', label: 'Status' },
                    ]}
                  />
                </Card>
              )}
            </>
          )
        }}
      </Ready>
    </Drawer>
  )
}

const COLUMNS: Column<Product>[] = [
  { key: 'product_name', label: 'Product', width: 230 },
  { key: 'sku_code', label: 'Code' },
  {
    key: 'abc',
    label: 'Class',
    help: 'A: products that make up the first 80% of net sales. B: the next 15%. C: the rest.',
  },
  { key: 'net_sales', label: 'Net sales', format: 'usd', bar: true },
  { key: 'growth', label: 'Growth', delta: 'pct' },
  { key: 'gross_margin', label: 'Gross margin', format: 'pct' },
  { key: 'contribution_margin', label: 'Contribution margin', format: 'pct' },
  { key: 'asp', label: 'Average price', format: 'usd2' },
  { key: 'price_per_sqft', label: 'Net per sq ft', format: 'usd3' },
  { key: 'return_rate', label: 'Returns', format: 'pct', help: 'Returns as a share of net sales' },
  { key: 'days_of_supply', label: 'Days of supply', format: 'num' },
  { key: 'decision', label: 'Price action', render: (r) => <Badge tone={DECISION[r.decision]}>{r.decision}</Badge> },
]

export default function ProductsPage() {
  const query = useFiltered<{ label: string; products: Product[]; families: Slice[] }>('products')
  const [search, setSearch] = useSearchParams()
  const sku = search.get('sku')
  const open = useCallback(
    (code: string | null) =>
      setSearch(
        (old) => {
          const n = new URLSearchParams(old)
          if (code) n.set('sku', code)
          else n.delete('sku')
          return n
        },
        { replace: true },
      ),
    [setSearch],
  )
  const close = useCallback(() => open(null), [open])
  const [kind, setKind] = useState<string | null>(null)
  const rows = query.data?.products
  const chart = useMemo(() => {
    if (!rows) return null
    const total = rows.reduce((t, r) => t + r.net_sales, 0)
    const margin = rows.reduce((t, r) => t + r.contribution, 0) / total
    const seen = rows.filter((r) => r.growth != null)
    const point = (r: Product) => ({
      x: r.growth!,
      y: r.contribution_margin,
      size: r.net_sales,
      label: r.product_name,
      id: r.sku_code,
    })
    const weak = seen.filter((r) => r.contribution_margin < margin && r.growth! < 0)
    const by = (f: (r: Product) => number) => [...seen].sort((a, b) => f(a) - f(b))
    const named = [
      ...by((r) => r.contribution_margin).slice(0, 3),
      ...by((r) => -r.growth!).slice(0, 1),
      ...by((r) => r.growth!).slice(0, 1),
      ...by((r) => -r.net_sales).slice(0, 2),
    ] // the points worth a name
    return {
      total,
      margin,
      weak,
      groups: [
        { name: 'Below average margin and shrinking', color: 's5' as const, points: weak.map(point) },
        { name: 'Other products', color: 's1' as const, points: seen.filter((r) => !weak.includes(r)).map(point) },
      ],
      marks: [
        { value: margin, label: `Average margin ${pct(margin)}`, axis: 'y' as const },
        { value: 0, label: 'No growth', axis: 'x' as const },
      ],
      labels: named.map((r) => r.sku_code),
      classes: (['A', 'B', 'C'] as const).map((c) => {
        const x = rows.filter((r) => r.abc === c)
        return {
          name: `Class ${c}: ${plural(x.length, 'product')}`,
          net_sales: x.reduce((t, r) => t + r.net_sales, 0),
          margin: x.reduce((t, r) => t + r.contribution, 0) / (x.reduce((t, r) => t + r.net_sales, 0) || 1),
          id: c,
        }
      }),
    }
  }, [rows])
  return (
    <>
      <Ready query={query} height={640}>
        {(d) =>
          chart && (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Kpi
                  label="Active products"
                  value={d.products.length}
                  format="num"
                  note={`${chart.classes[0].name.split(': ')[1]} bring 80% of net sales`}
                />
                <Kpi
                  label="Contribution margin"
                  value={chart.margin}
                  format="pct"
                  note={`${plural(chart.weak.length, 'product')} below average and shrinking`}
                />
                <Kpi
                  label="Return rate"
                  value={d.products.reduce((t, r) => t + r.returns, 0) / chart.total}
                  format="pct"
                  note={`${usd(d.products.reduce((t, r) => t + r.returns, 0))} of goods returned`}
                />
                <Kpi
                  label="Stock value"
                  value={d.products.reduce((t, r) => t + (r.stock_value ?? 0), 0)}
                  format="usd"
                  note={`${number(d.products.filter((r) => r.centers_below_reorder > 0).length)} products below the reorder point somewhere`}
                />
              </div>
              <div className="grid gap-5 xl:grid-cols-5">
                <Scatter
                  className="xl:col-span-3"
                  title="Growth and margin of each product"
                  sub="Circle size shows net sales. Select a circle for details."
                  groups={chart.groups}
                  xFormat="change"
                  yFormat="pct"
                  xName="Growth vs. last year"
                  yName="Contribution margin"
                  sizeName="Net sales"
                  marks={chart.marks}
                  labels={chart.labels}
                  height={400}
                  onSelect={(id) => open(String(id))}
                />
                <div className="space-y-5 xl:col-span-2">
                  <BarList
                    title="Sales by class"
                    sub="Class A makes up the first 80% of net sales."
                    rows={chart.classes}
                    name="name"
                    value="net_sales"
                    format="usd"
                    extra={[{ key: 'margin', label: 'Contribution margin', format: 'pct' }]}
                  />
                  <BarList
                    title="Contribution margin by family"
                    rows={[...d.families].sort((a, b) => b.contribution_margin - a.contribution_margin)}
                    name="name"
                    value="contribution_margin"
                    format="pct"
                    height={222}
                  />
                </div>
              </div>
              <Card
                title="All products"
                sub="Select a product for specifications, price history, stock and data issues."
              >
                <Table
                  name="Product portfolio"
                  columns={COLUMNS}
                  rows={kind ? d.products.filter((r) => r.decision === kind) : d.products}
                  id={(r) => r.sku_code}
                  sort="net_sales"
                  search={['product_name', 'sku_code', 'family', 'product_line']}
                  onRow={(r) => open(r.sku_code)}
                  page={15}
                  tools={
                    <span className="flex flex-wrap gap-1.5" role="group" aria-label="Price action">
                      {Object.keys(DECISION).map((k) => (
                        <button
                          key={k}
                          type="button"
                          aria-pressed={kind === k}
                          className={`btn py-1 ${kind === k ? 'border-brand text-brand' : ''}`}
                          onClick={() => setKind(kind === k ? null : k)}
                        >
                          {k}
                        </button>
                      ))}
                    </span>
                  }
                />
              </Card>
            </>
          )
        }
      </Ready>
      {sku && <Detail sku={sku} onClose={close} />}
    </>
  )
}
