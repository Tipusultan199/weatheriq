import { useMemo, useState } from 'react'
import { BarList, TrendChart, UsMap } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, Facts, Kpi, Out, Ready, Segmented, Select, Slider, Tabs, type Tone } from '../components/ui'
import { useFixed, useMeta } from '../lib/filters'
import { date, fmt, listing, month, number, pct, plural, upper, usd } from '../lib/format'
import type { Market, RetailPrice, Spec, StateScore } from '../lib/types'

const POSITION: Record<string, { tone: Tone; text: string }> = {
  'Invest: close the gap': { tone: 'good', text: 'Strong market, low own sales per permit' },
  'Defend and grow': { tone: 'brand', text: 'Strong market, good own position' },
  Selective: { tone: 'warn', text: 'Weaker market, low own sales per permit' },
  Maintain: { tone: 'neutral', text: 'Weaker market, good own position' },
}

function Opportunities({ d }: { d: Market }) {
  const { data: meta } = useMeta()
  const [weight, setWeight] = useState(0.6)
  const [picked, setPicked] = useState('SC')
  const rows = useMemo(
    () =>
      d.states
        .map((s) => ({ ...s, score: weight * s.attractiveness + (1 - weight) * s.opportunity }))
        .sort((a, b) => b.score - a.score)
        .map((s, i) => ({ ...s, rank: i + 1 })),
    [d, weight],
  )
  const values = useMemo(() => Object.fromEntries(rows.map((r) => [r.state, r.score])), [rows])
  const invest = useMemo(
    () => rows.filter((r) => r.position === 'Invest: close the gap').sort((a, b) => b.headroom_usd - a.headroom_usd),
    [rows],
  )
  const thin = useMemo(
    () =>
      [...rows]
        .filter((r) => r.permits_12m > 8000)
        .sort((a, b) => (b.permits_per_distributor ?? 0) - (a.permits_per_distributor ?? 0))
        .slice(0, 8)
        .map((r) => ({
          name: r.state_name,
          value: r.permits_per_distributor ?? 0,
          distributors: r.distributors,
          permits: r.permits_12m,
        })),
    [rows],
  )
  const s = rows.find((r) => r.state === picked)
  if (!meta || !s) return null
  const columns: Column<StateScore>[] = [
    { key: 'rank', label: 'Rank', format: 'num' },
    { key: 'state_name', label: 'State', width: 140 },
    { key: 'position', label: 'Position', render: (r) => <Badge tone={POSITION[r.position].tone}>{r.position}</Badge> },
    { key: 'score', label: 'Score', format: 'num1', bar: true },
    { key: 'permits_12m', label: 'Permits, 12 months', format: 'num' },
    { key: 'permit_growth', label: 'Permit growth', delta: 'pct' },
    { key: 'permits_per_1000', label: 'Permits per 1,000 people', format: 'num1' },
    { key: 'net_sales_12m', label: 'Own net sales', format: 'usd' },
    {
      key: 'penetration_index',
      label: 'Own sales per permit',
      format: 'num2',
      help: '1.00 is our average over all states',
    },
    { key: 'distributors', label: 'Distributors', format: 'num' },
    {
      key: 'headroom_usd',
      label: 'Gap to average',
      format: 'usd',
      help: 'Extra net sales a year if this state reached our average sales per permit',
    },
  ]
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-3">
        <UsMap
          className="xl:col-span-2"
          title="Market opportunity score"
          sub="0 to 100. Select a state for details."
          states={meta.states}
          values={values}
          format="num"
          name="Score"
          selected={picked}
          onSelect={setPicked}
          details={(x) => {
            const r = rows.find((v) => v.state === x)
            return r
              ? [
                  ['Rank', String(r.rank)],
                  ['Position', r.position],
                  ['Permits, 12 months', number(r.permits_12m)],
                ]
              : []
          }}
        >
          <div className="mt-4 max-w-md">
            <Slider
              label="Weight of market strength"
              value={weight}
              min={0}
              max={1}
              step={0.05}
              format={(v) => pct(v, 0)}
              onChange={setWeight}
              hint="The rest is the weight of our own gap: sales per permit and distributor coverage. The default is 60%."
            />
          </div>
        </UsMap>
        <Card
          title={s.state_name}
          sub={`Rank ${s.rank} of 50, ${s.division}`}
          right={<Badge tone={POSITION[s.position].tone}>{s.position}</Badge>}
        >
          <p className="mb-3 text-ink2">{POSITION[s.position].text}.</p>
          <Facts
            columns={1}
            items={[
              ['Homes permitted, 12 months', number(s.permits_12m)],
              ['Change vs. the year before', pct(s.permit_growth, 1, true)],
              ['Permits per 1,000 people', number(s.permits_per_1000, 1)],
              ['Single-family share', pct(s.single_family_share, 0)],
              ['Yearly precipitation', s.precip_in == null ? 'Not available' : `${number(s.precip_in, 0)} in`],
              ['Own net sales', usd(s.net_sales_12m)],
              ['Own growth', pct(s.sales_growth, 1, true)],
              ['Sales per permit, 1.00 is average', number(s.penetration_index, 2)],
              ['Distributors in the state', number(s.distributors)],
              ['Gap to average', usd(s.headroom_usd)],
            ]}
          />
          <p className="mt-3 text-[12.5px] text-ink3">
            Permits, population and precipitation are public data. Sales and distributors are synthetic.
          </p>
        </Card>
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <BarList
          title="Strong markets where we sell little"
          sub={`Extra net sales a year if these ${invest.length} states reached our average sales per permit: ${usd(invest.reduce((t, r) => t + r.headroom_usd, 0))}.`}
          rows={invest}
          name="state_name"
          value="headroom_usd"
          format="usd"
          extra={[
            { key: 'permits_12m', label: 'Permits, 12 months', format: 'num' },
            { key: 'penetration_index', label: 'Sales per permit (1.00 is average)', format: 'num2' },
          ]}
          onSelect={(r) => setPicked(r.state)}
        />
        <BarList
          title="Distribution gaps"
          sub="Homes permitted per distributor, states with more than 8,000 permits. A long bar means thin coverage."
          rows={thin}
          name="name"
          value="value"
          format="num"
          extra={[
            { key: 'distributors', label: 'Distributors', format: 'num' },
            { key: 'permits', label: 'Permits, 12 months', format: 'num' },
          ]}
        />
      </div>
      <Card
        title="All states"
        sub="Size 45%, growth 25%, building intensity 15% and rainfall 15% make up market strength. Low sales per permit 65% and thin coverage 35% make up the gap."
      >
        <Table
          name="Market opportunity by state"
          columns={columns}
          rows={rows}
          id={(r) => r.state}
          sort="score"
          search={['state_name', 'region', 'position']}
          onRow={(r) => {
            setPicked(r.state)
            window.scrollTo({ top: 0, behavior: 'smooth' })
          }}
          selected={picked}
          page={12}
        />
      </Card>
    </div>
  )
}

function Construction({ d }: { d: Market }) {
  const [id, setId] = useState('C30_SF')
  const permits = useMemo(() => {
    const regions = ['Northeast', 'Midwest', 'South', 'West']
    const months = [...new Set(d.permits.map((p) => p.month))]
    const at = new Map(d.permits.map((p) => [`${p.region}${p.month}`, p.total]))
    const x = months.slice(11)
    return {
      x,
      series: regions.map((r) => ({
        name: r,
        data: x.map((_, i) => months.slice(i, i + 12).reduce((t, m) => t + (at.get(`${r}${m}`) ?? 0), 0)),
      })),
    }
  }, [d])
  const show = (key: string, title: string, height = 240) => {
    const s = d.series.find((x) => x.series_id === key)!
    const v = d.macro.filter((m) => m.series_id === key)
    return (
      <TrendChart
        key={key}
        title={title}
        sub={
          <>
            {upper(s.unit)}. <Out href={s.url}>{s.source}</Out>, latest {month(s.last_month)}.
          </>
        }
        x={v.map((m) => m.month)}
        series={[{ name: s.name, data: v.map((m) => m.value) }]}
        format={key === 'MORTGAGE30US' ? 'num2' : 'num'}
        height={height}
      />
    )
  }
  const s = d.series.find((x) => x.series_id === id)!
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-2">
        <TrendChart
          title="Homes permitted by region"
          sub="Sum of the last 12 months, all building types. US Census Bureau."
          x={permits.x}
          series={permits.series}
          format="num"
          height={290}
          zero
        />
        {show('MORTGAGE30US', '30-year fixed mortgage rate', 290)}
        {show('HOUST', 'Housing starts')}
        {show('WPU066', 'Plastic resin prices')}
      </div>
      <Card
        title="All indicators"
        sub={`${s.name}. ${s.seasonally_adjusted ? 'Seasonally adjusted. ' : ''}Published about ${plural(s.release_lag_months, 'month')} after the month it describes; the forecast uses it only from then on.`}
        right={
          <Select
            label="Indicator"
            value={id}
            onChange={setId}
            options={d.series.map((x) => ({ value: x.series_id, label: x.name }))}
          />
        }
      >
        <div className="-mx-1">
          {(() => {
            const v = d.macro.filter((m) => m.series_id === id)
            return (
              <TrendChart
                bare
                title={s.name}
                sub={upper(s.unit)}
                x={v.map((m) => m.month)}
                series={[{ name: s.name, data: v.map((m) => m.value), color: 's2' }]}
                format={id === 'MORTGAGE30US' ? 'num2' : 'num'}
                height={260}
              />
            )
          })()}
        </div>
      </Card>
    </div>
  )
}

const SPECS = {
  perms: {
    label: 'Vapor permeance',
    unit: 'perms',
    note: 'Test methods differ (ASTM E96 A or B), so compare products only when the method is the same.',
  },
  uv_days: { label: 'UV exposure limit', unit: 'days', note: 'Days the product may stay uncovered.' },
  water_resistance_cm: {
    label: 'Water resistance',
    unit: 'cm',
    note: 'Hydrostatic pressure. Most brands publish only pass or fail.',
  },
} as const
/** Brand and product without words that appear in both, such as Huber ZIP System and ZIP System 7/16. */
const brandName = ({ brand, product }: { brand: string; product: string }) => {
  const words = brand.split(' ')
  const from = words.findIndex((_, i) =>
    `${product} `.toLowerCase().startsWith(`${words.slice(i).join(' ')} `.toLowerCase()),
  )
  return [...(from < 0 ? words : words.slice(0, from)), product].join(' ')
}

function Competitors({ d }: { d: Market }) {
  const [key, setKey] = useState<keyof typeof SPECS>('perms')
  const rows = useMemo(
    () =>
      d.specs
        .filter((s) => s[key] != null)
        .map((s) => ({
          name: brandName(s),
          value: s[key]!,
          brand: s.brand,
          note: key === 'perms' ? s.perms_note : s.category,
        }))
        .sort((a, b) => b.value - a.value),
    [d, key],
  )
  const risks = useMemo(() => {
    const out: string[] = []
    for (const c of ['Mechanically attached wrap', 'Drainable wrap', 'Commercial wrap']) {
      const own = d.specs.filter((s) => s.category === c && s.brand === 'DuPont' && s.product.startsWith('Tyvek'))
      const other = d.specs.filter((s) => s.category === c && s.brand !== 'DuPont')
      if (!own.length || !other.length) continue
      const best = other.filter((s) => s.uv_days != null).sort((a, b) => b.uv_days! - a.uv_days!)[0]
      if (best && best.uv_days! > Math.max(...own.map((s) => s.uv_days ?? 0)))
        out.push(
          `${brandName(best)} may stay uncovered for ${best.uv_days} days, ${own[0].product} for ${own[0].uv_days} days. Builders with slow cladding schedules can see this as an advantage.`,
        )
      const perm = Math.max(...own.map((s) => s.perms ?? 0))
      if (perm > Math.max(...other.map((s) => s.perms ?? 0)))
        out.push(
          `${own[0].product} has the highest published vapor permeance in its group (${perm} perms). This is the point to lead with in humid and cold climates.`,
        )
    }
    out.push(
      'Integrated sheathing (ZIP System) replaces the wrap completely. It competes for the whole wall, not for a roll price.',
      'Self-adhered membranes cost several times more per square foot but remove fasteners and lower air leakage.',
    )
    return out
  }, [d])
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-5">
        <BarList
          className="xl:col-span-3"
          title={`${SPECS[key].label} (${SPECS[key].unit})`}
          sub={`Teal: DuPont. Gray: other brands. ${SPECS[key].note}`}
          rows={rows}
          name="name"
          value="value"
          format="num"
          highlight={(r) => r.brand === 'DuPont'}
          right={
            <Segmented
              label="Specification"
              value={key}
              onChange={setKey}
              options={(Object.keys(SPECS) as (keyof typeof SPECS)[]).map((k) => ({ id: k, label: SPECS[k].label }))}
            />
          }
        />
        <Card className="xl:col-span-2" title="What this means for positioning">
          <ul className="list-disc space-y-2.5 pl-4">
            {risks.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <p className="mt-4 text-[12.5px] text-ink3">
            Based only on published specifications. This project makes no statement about market shares.
          </p>
        </Card>
      </div>
      <Card
        title="Published specifications"
        sub="Empty cells mean that the manufacturer does not publish the value on the page we read."
      >
        <Table<Spec>
          name="Competitor specifications"
          rows={d.specs}
          id={(r) => r.brand + r.product}
          search={['brand', 'product', 'category']}
          page={15}
          columns={[
            {
              key: 'product',
              label: 'Product',
              width: 190,
              value: brandName,
              wrap: true,
              render: (r) => <Out href={r.spec_url}>{brandName(r)}</Out>,
              note: (r) => r.category,
            },
            {
              key: 'perms',
              label: 'Vapor permeance (perms)',
              format: 'num',
              width: 130,
              render: (r) => r.perms ?? '–',
              note: (r) => r.perms_note,
            },
            {
              key: 'water_note',
              label: 'Water resistance',
              wrap: true,
              width: 130,
              value: (r) =>
                r.water_resistance_cm ? `${number(r.water_resistance_cm)} cm, ${r.water_note}` : r.water_note,
            },
            { key: 'uv_days', label: 'UV limit (days)', format: 'num' },
            { key: 'warranty', label: 'Warranty', wrap: true, width: 130 },
            {
              key: 'install_method',
              label: 'Installation',
              wrap: true,
              width: 190,
              value: (r) => [r.install_method, r.labor_note].filter(Boolean).join('. '),
            },
            { key: 'distribution_note', label: 'Where sold', wrap: true, width: 140 },
          ]}
          more={[
            { key: 'category', label: 'Type' },
            { key: 'perms_note', label: 'Permeance method' },
            { key: 'spec_url', label: 'Source' },
            { key: 'retrieved', label: 'Read on' },
          ]}
        />
      </Card>
    </div>
  )
}

function ShelfPrices({ d }: { d: Market }) {
  const groups = useMemo(() => [...new Set(d.prices.map((p) => p.category))], [d])
  const [group, setGroup] = useState('Mechanically attached wrap')
  const rows = useMemo(() => {
    const by = new Map<string, RetailPrice[]>()
    for (const p of d.prices.filter((x) => x.category === group))
      by.set(brandName(p), [...(by.get(brandName(p)) ?? []), p])
    return [...by]
      .map(([name, v]) => {
        const s = v.map((x) => x.usd_per_sqft).sort((a, b) => a - b)
        return {
          name,
          brand: v[0].brand,
          median: s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2,
          low: s[0],
          high: s[s.length - 1],
          listings: s.length,
        }
      })
      .sort((a, b) => a.median - b.median)
  }, [d, group])
  const gaps = d.gaps.filter((g) => g.gap != null)
  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-5">
        <BarList
          className="xl:col-span-3"
          title="Shelf price per square foot"
          sub="Median of the listings we found. Teal: DuPont. Gray: other brands."
          rows={rows}
          name="name"
          value="median"
          format="usd3"
          range={['low', 'high']}
          extra={[{ key: 'listings', label: 'Listings', format: 'num' }]}
          highlight={(r) => r.brand === 'DuPont'}
          right={
            <Select
              label="Product type"
              value={group}
              onChange={setGroup}
              options={groups.map((g) => ({ value: g, label: g }))}
            />
          }
        />
        <Card
          className="xl:col-span-2"
          title="Price position by product"
          sub="Own shelf price against the median of other brands of the same type."
        >
          <Table
            name="Price position"
            rows={gaps}
            id={(g) => g.product + g.category}
            sort="gap"
            csv={false}
            columns={[
              { key: 'product', label: 'Product', width: 160 },
              { key: 'own_price', label: 'Own', format: 'usd3' },
              { key: 'other_price', label: 'Others', format: 'usd3' },
              { key: 'brands', label: 'Brands', format: 'num' },
              { key: 'gap', label: 'Gap', format: 'change' },
            ]}
          />
        </Card>
      </div>
      <Card
        title="All listings"
        sub="Prices of independent sellers on the day we read the page. They include the seller’s margin and can change daily."
      >
        <Table<RetailPrice>
          name="Public shelf prices"
          rows={d.prices}
          id={(r) => r.url + r.size + r.retailer + r.product}
          search={['brand', 'product', 'retailer', 'category']}
          sort="usd_per_sqft"
          ascending
          columns={[
            { key: 'product', label: 'Product', width: 200, value: brandName },
            { key: 'category', label: 'Type' },
            { key: 'size', label: 'Size' },
            { key: 'retailer', label: 'Seller', render: (r) => <Out href={r.url}>{r.retailer}</Out> },
            { key: 'price_usd', label: 'Price', format: 'usd2' },
            { key: 'usd_per_sqft', label: 'Per sq ft', format: 'usd3' },
            { key: 'retrieved', label: 'Read on', format: 'date' },
          ]}
        />
      </Card>
    </div>
  )
}

export default function MarketPage() {
  const query = useFixed<Market>('market')
  const [tab, setTab] = useState<'map' | 'construction' | 'specs' | 'prices'>('map')
  return (
    <Ready query={query} height={640}>
      {(d) => {
        const total = d.states.reduce((t, s) => t + s.permits_12m, 0),
          before = d.states.reduce((t, s) => t + s.permits_prior_12m, 0)
        const invest = d.states.filter((s) => s.position === 'Invest: close the gap')
        const rate = d.macro.filter((m) => m.series_id === 'MORTGAGE30US').at(-1)!
        return (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi
                label="Homes permitted, 12 months"
                value={total}
                format="num"
                note={`${pct(total / before - 1, 1, true)} vs. the year before (US Census Bureau)`}
              />
              <Kpi
                label="States to invest in"
                value={invest.length}
                format="num"
                note={listing(invest.slice(0, 3).map((s) => s.state_name)) + (invest.length > 3 ? ' first' : '')}
              />
              <Kpi
                label="Sales gap in these states"
                value={invest.reduce((t, s) => t + s.headroom_usd, 0)}
                format="usd"
                note="To our average sales per permit"
              />
              <Kpi
                label="Mortgage rate"
                value={rate.value / 100}
                format="pct"
                note={`30-year fixed, ${month(rate.month)} (Freddie Mac via FRED)`}
              />
            </div>
            <Tabs
              label="Market views"
              value={tab}
              onChange={setTab}
              options={[
                { id: 'map', label: 'State opportunities' },
                { id: 'construction', label: 'Construction activity' },
                { id: 'specs', label: 'Competitor products' },
                { id: 'prices', label: 'Shelf prices' },
              ]}
            />
            {tab === 'map' && <Opportunities d={d} />}
            {tab === 'construction' && <Construction d={d} />}
            {tab === 'specs' && <Competitors d={d} />}
            {tab === 'prices' && <ShelfPrices d={d} />}
            <p className="text-[12.5px] text-ink3">
              Public pages were read on {date(d.specs[0].retrieved)}. {fmt(d.prices.length, 'num')} price listings,{' '}
              {fmt(d.specs.length, 'num')} specification pages.
            </p>
          </>
        )
      }}
    </Ready>
  )
}
