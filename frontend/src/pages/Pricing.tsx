import { ChevronDown, RotateCcw, Save, Sparkles, Trash2, WandSparkles } from 'lucide-react'
import { useMemo, useState } from 'react'
import { BarList, TrendChart, Waterfall } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, cx, Delta, Ready, Segmented, Slider, Tabs } from '../components/ui'
import { useFixed } from '../lib/filters'
import { fmt, number, pct, plural, points, usd } from '../lib/format'
import {
  DEFAULTS,
  optimise,
  priceOf,
  REBATE_RULES,
  rebateProgram,
  simulate,
  simulationBridge,
  withScenario,
  type Elasticity,
  type ProductResult,
  type Settings,
  type Tier,
} from '../lib/pricing'
import type { CustomerPrice, PriceAction, Pricing } from '../lib/types'
import { DECISION } from './Products'

const signed = (v: number) => pct(v, 1, true)
const pts = (v: number) => points(v)
type Scenario = 'Worst case' | 'Expected case' | 'Best case'
type Tab = 'products' | 'actions' | 'customers' | 'rebates' | 'elasticity' | 'saved'
interface Saved {
  name: string
  settings: Settings
}
/** Message about the last action, shown next to the button that caused it. */
type Note = { text: string; at: 'top' | 'best' } | null
const NoteBox = ({ note, at }: { note: Note; at: 'top' | 'best' }) =>
  note?.at === at ? (
    <p
      key={note.text}
      ref={(e) => e?.scrollIntoView({ block: 'nearest' })}
      role="status"
      className="rounded-lg bg-brandSoft px-3 py-2 text-[12.5px]"
    >
      {note.text}
    </p>
  ) : null

function Controls({
  d,
  s,
  change,
  note,
  setNote,
}: {
  d: Pricing
  s: Settings
  change: (c: Partial<Settings>) => void
  note: Note
  setNote: (v: Note) => void
}) {
  const [families, setFamilies] = useState(false)
  const [limit, setLimit] = useState(0.05)
  const [floor, setFloor] = useState(1)
  const names = [...new Set(d.base.map((r) => r.family))]
  const own = Object.keys(s.sku_price).length
  const recommended = () => {
    const good = d.actions.filter((a) => a.change_pct > 0 && a.decision !== 'Test first')
    change({ price: 0, family_price: {}, sku_price: Object.fromEntries(good.map((a) => [a.sku_code, a.change_pct])) })
    setNote({ at: 'top', text: `${good.length} recommended price changes are set, product by product.` })
  }
  const best = () => {
    const capped = new Set(d.actions.filter((a) => (a.market_gap_pct ?? 0) > 0.3).map((a) => a.sku_code))
    const found = optimise(d.base, Object.fromEntries(d.elasticity.map((e) => [e.family, e])), s, limit, floor, capped)
    change({ price: 0, family_price: {}, sku_price: found.prices })
    const goal = `${pct(floor)} of today’s net sales`
    setNote({
      at: 'best',
      text: found.reached
        ? `${plural(Object.values(found.prices).filter((v) => Math.abs(v) > 1e-9).length, 'price change')} set, within ±${pct(limit)} and with at least ${goal}. Products whose shelf price is far above other brands are not raised.`
        : `${goal} cannot be reached within ±${pct(limit)}. The closest result is set.`,
    })
  }
  return (
    <Card
      title="Assumptions"
      right={
        <button
          type="button"
          className="btn py-1"
          onClick={() => {
            change(DEFAULTS)
            setNote(null)
          }}
        >
          <RotateCcw size={13} aria-hidden />
          Reset
        </button>
      }
    >
      <div className="space-y-4">
        <div className="grid gap-2">
          <button type="button" className="btn-main" onClick={recommended}>
            <Sparkles size={14} aria-hidden />
            Use the recommended prices
          </button>
          <NoteBox note={note} at="top" />
        </div>
        <Slider
          label="List price, all products"
          value={s.price}
          min={-0.1}
          max={0.15}
          step={0.005}
          format={signed}
          onChange={(v) => {
            change({ price: v, family_price: {}, sku_price: {} })
            setNote(null)
          }}
          hint={own ? `${plural(own, 'product')} set one by one; this slider replaces them.` : undefined}
        />
        <div>
          <button
            type="button"
            className="flex w-full items-center justify-between text-[13px] font-medium"
            aria-expanded={families}
            onClick={() => setFamilies(!families)}
          >
            List price by product family
            <ChevronDown size={15} className={cx('transition-transform', families && 'rotate-180')} aria-hidden />
          </button>
          {families && (
            <div className="mt-2 space-y-3 border-l-2 pl-3">
              {names.map((f) => (
                <Slider
                  key={f}
                  label={f}
                  value={s.family_price[f] ?? s.price}
                  min={-0.1}
                  max={0.15}
                  step={0.005}
                  format={signed}
                  onChange={(v) =>
                    change({
                      family_price: { ...s.family_price, [f]: v },
                      sku_price: Object.fromEntries(
                        Object.entries(s.sku_price).filter(([k]) => d.base.find((r) => r.sku_code === k)?.family !== f),
                      ),
                    })
                  }
                />
              ))}
            </div>
          )}
        </div>
        <hr />
        <Slider
          label="Standard discounts"
          value={s.discount_points}
          min={-0.05}
          max={0.05}
          step={0.0025}
          format={pts}
          onChange={(v) => change({ discount_points: v })}
          hint="Points of list sales, added to trade, volume and promotional discounts"
        />
        <Slider
          label="Discount leakage recovered"
          value={s.leakage_recovered}
          min={0}
          max={1}
          step={0.05}
          format={(v) => pct(v, 0)}
          onChange={(v) => change({ leakage_recovered: v })}
          hint="Special discounts without approval or above the channel limit"
        />
        <Slider
          label="Rebate rate"
          value={s.rebate_points}
          min={-0.03}
          max={0.03}
          step={0.0025}
          format={pts}
          onChange={(v) => change({ rebate_points: v })}
          hint="Points of invoiced sales"
        />
        <hr />
        <Slider
          label="Material cost"
          value={s.material}
          min={-0.15}
          max={0.25}
          step={0.01}
          format={signed}
          onChange={(v) => change({ material: v })}
        />
        <Slider
          label="Conversion cost"
          value={s.conversion}
          min={-0.15}
          max={0.25}
          step={0.01}
          format={signed}
          onChange={(v) => change({ conversion: v })}
        />
        <Slider
          label="Plant overhead"
          value={s.overhead}
          min={-0.15}
          max={0.25}
          step={0.01}
          format={signed}
          onChange={(v) => change({ overhead: v })}
        />
        <Slider
          label="Freight cost"
          value={s.freight}
          min={-0.2}
          max={0.3}
          step={0.01}
          format={signed}
          onChange={(v) => change({ freight: v })}
        />
        <hr />
        <Slider
          label="Expected sales volume"
          value={s.market}
          min={-0.2}
          max={0.2}
          step={0.01}
          format={signed}
          onChange={(v) => change({ market: v })}
          hint="Change of the market, on top of the reaction to price"
        />
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1 accent-brand"
            checked={s.fixed_overhead}
            onChange={(e) => change({ fixed_overhead: e.target.checked })}
          />
          <span>Plant overhead stays the same when volume changes</span>
        </label>
        <hr />
        <div className="space-y-3">
          <h3 className="font-semibold">Find the best prices</h3>
          <Slider
            label="Largest change per product"
            value={limit}
            min={0.01}
            max={0.1}
            step={0.005}
            format={(v) => `±${pct(v)}`}
            onChange={setLimit}
          />
          <Slider
            label="Keep net sales at"
            value={floor}
            min={0.9}
            max={1.03}
            step={0.005}
            format={(v) => pct(v)}
            onChange={setFloor}
            hint="Share of today’s net sales"
          />
          <button type="button" className="btn w-full" onClick={best}>
            <WandSparkles size={14} aria-hidden />
            Find best prices
          </button>
          <NoteBox note={note} at="best" />
        </div>
      </div>
    </Card>
  )
}

function RebateProgram({ d }: { d: Pricing }) {
  const [tiers, setTiers] = useState<Tier[]>(d.tiers)
  const [rules, setRules] = useState(REBATE_RULES)
  const now = useMemo(() => rebateProgram(d.partners, d.tiers), [d])
  const next = useMemo(() => rebateProgram(d.partners, tiers, rules), [d, tiers, rules])
  const paid = d.partners.reduce((t, p) => t + p.earned, 0)
  const change = next.cost - now.cost
  const margin = d.base.reduce((t, r) => t + r.contribution, 0) / d.base.reduce((t, r) => t + r.net_sales, 0)
  const rows = useMemo(
    () =>
      next.partners.map((p, i) => ({
        ...p,
        before: now.partners[i].cost,
        before_tier: now.partners[i].tier,
        change: p.cost - now.partners[i].cost,
      })),
    [now, next],
  )
  const under = now.partners.filter((p) => p.tier !== p.reached_tier).length
  const edit = (i: number, k: 'min_yearly_sales' | 'rebate_rate', v: number) =>
    setTiers(tiers.map((t, j) => (j === i ? { ...t, [k]: v } : t)))
  return (
    <div className="space-y-5">
      <p className="max-w-3xl text-ink2">
        Yearly cost of the distributor program, from the sales of the last four closed quarters. Contracts pay the lower
        of the agreed tier and the tier the sales reach. {plural(under, 'distributor')} already reach a higher tier than
        agreed.
      </p>
      <div className="grid gap-5">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[540px] text-[13px]">
            <thead>
              <tr className="border-b text-left text-[12px] text-ink2">
                <th className="py-2 font-medium">Tier</th>
                <th className="py-2 font-medium">Yearly sales from</th>
                <th className="py-2 font-medium">Rebate rate</th>
                <th className="py-2 text-right font-medium">Distributors</th>
                <th className="py-2 text-right font-medium">Cost</th>
              </tr>
            </thead>
            <tbody className="num">
              {tiers.map((t, i) => (
                <tr key={t.tier} className="border-b">
                  <td className="py-2 font-medium">{t.tier}</td>
                  <td className="py-2">
                    <input
                      type="number"
                      aria-label={`${t.tier}: yearly sales from`}
                      className="field w-32"
                      value={t.min_yearly_sales}
                      step={50000}
                      min={0}
                      disabled={i === 0}
                      onChange={(e) => edit(i, 'min_yearly_sales', Math.max(Number(e.target.value), 0))}
                    />
                  </td>
                  <td className="py-2">
                    <span className="inline-flex items-center gap-1">
                      <input
                        type="number"
                        aria-label={`${t.tier}: rebate rate in percent`}
                        className="field w-20"
                        value={+(t.rebate_rate * 100).toFixed(2)}
                        step={0.25}
                        min={0}
                        max={15}
                        onChange={(e) =>
                          edit(i, 'rebate_rate', Math.min(Math.max(Number(e.target.value), 0), 15) / 100)
                        }
                      />
                      %
                    </span>
                  </td>
                  <td className="py-2 text-right">{next.tiers.find((x) => x.tier === t.tier)?.partners}</td>
                  <td className="py-2 text-right">{usd(next.tiers.find((x) => x.tier === t.tier)?.cost)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <div>
          <div className="space-y-4">
            <Slider
              label="Growth bonus"
              value={rules.growth_bonus}
              min={0}
              max={0.02}
              step={0.0025}
              format={(v) => pct(v, 2)}
              onChange={(v) => setRules({ ...rules, growth_bonus: v })}
              hint={`Extra rate for distributors that grow more than ${pct(rules.growth_hurdle, 0)} a year`}
            />
            <Slider
              label="Growth needed for the bonus"
              value={rules.growth_hurdle}
              min={0}
              max={0.2}
              step={0.01}
              format={(v) => pct(v, 0)}
              onChange={(v) => setRules({ ...rules, growth_hurdle: v })}
            />
            <label className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-1"
                checked={rules.automatic}
                onChange={(e) => setRules({ ...rules, automatic: e.target.checked })}
              />
              <span>Upgrade automatically: every distributor gets the tier its sales reach</span>
            </label>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setTiers(d.tiers)
                setRules(REBATE_RULES)
              }}
            >
              <RotateCcw size={13} aria-hidden />
              Today’s program
            </button>
          </div>
        </div>
        <div className="rounded-xl bg-soft p-5">
          <div className="text-ink2">Yearly rebate cost</div>
          <div className="text-[26px] font-semibold tracking-tight" data-rebate-cost>
            {usd(next.cost)}
          </div>
          <div className="mt-1">
            <Delta value={change} kind="usd" goodWhen="down" suffix="against today’s program" />
          </div>
          <dl className="num mt-4 space-y-1.5 text-[13px]">
            {(
              [
                ['Today’s program, same method', usd(now.cost)],
                ['Rebates earned in the statements', usd(paid)],
                ['Cost as a share of distributor sales', `${pct(now.rate, 2)} now, ${pct(next.rate, 2)} new`],
                ['Distributors with a different rebate', number(rows.filter((r) => Math.abs(r.change) > 1).length)],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b py-1">
                <dt className="text-ink2">{k}</dt>
                <dd className="text-right font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-[13px] text-ink2">
            {Math.abs(change) < 1
              ? 'Change a threshold or a rate to see the effect.'
              : change > 0
                ? `The new program pays back if it brings ${usd(change / margin)} of extra net sales a year, at a contribution margin of ${pct(margin)}.`
                : `The new program saves ${usd(-change)} a year if no distributor buys less. The saving is gone if net sales fall by ${usd(-change / margin)}.`}
          </p>
        </div>
      </div>
      <Table
        name="Rebate program by distributor"
        rows={rows}
        id={(r) => r.distributor_id}
        sort="change"
        search={['partner', 'state']}
        columns={[
          { key: 'partner', label: 'Distributor', width: 220 },
          { key: 'state', label: 'State' },
          { key: 'sales', label: 'Yearly sales', format: 'usd' },
          { key: 'agreement_tier', label: 'Agreed tier' },
          { key: 'reached_tier', label: 'Reached tier' },
          { key: 'before', label: 'Rebate today', format: 'usd' },
          { key: 'cost', label: 'New rebate', format: 'usd' },
          { key: 'change', label: 'Change', delta: 'usd', goodWhen: 'down' },
        ]}
      />
    </div>
  )
}

const ACTIONS: Column<PriceAction>[] = [
  { key: 'product_name', label: 'Product', width: 200, wrap: true, note: (r) => r.reason },
  {
    key: 'decision',
    label: 'Action',
    render: (r) => (
      <Badge tone={DECISION[r.decision]} icon>
        {r.decision}
      </Badge>
    ),
  },
  { key: 'list_price', label: 'List price', format: 'usd2' },
  { key: 'change_pct', label: 'Change', format: 'change' },
  { key: 'new_price', label: 'New price', format: 'usd2' },
  {
    key: 'market_gap_pct',
    label: 'Shelf price vs other brands',
    format: 'change',
    help: 'Public shelf price per square foot against the median of other brands in the category',
  },
  { key: 'contribution_effect', label: 'Contribution a year', format: 'usd' },
  {
    key: 'effect_low',
    label: 'Cautious',
    format: 'usd',
    help: 'If customers react as strongly as the data allows, or 1.5 times the estimate',
  },
]
const ACTIONS_MORE: Column<PriceAction>[] = [
  { key: 'sku_code', label: 'Product code' },
  { key: 'family', label: 'Family' },
  { key: 'elasticity', label: 'Elasticity' },
  { key: 'reason', label: 'Reason' },
]
const CUSTOMERS: Column<CustomerPrice>[] = [
  { key: 'customer_name', label: 'Customer', width: 170, wrap: true, note: (r) => `${r.channel}, ${r.state}` },
  { key: 'net_sales', label: 'Net sales', format: 'usd' },
  { key: 'discount_rate', label: 'Discount', format: 'pct' },
  {
    key: 'peer_discount',
    label: 'Similar customers',
    format: 'pct',
    help: 'Median total discount of customers in the same channel with similar volume',
  },
  { key: 'rush_share', label: 'Rush orders', format: 'pct' },
  { key: 'action', label: 'Suggestion', wrap: true, width: 170 },
  { key: 'contribution_effect', label: 'Contribution a year', format: 'usd' },
]
const CUSTOMERS_MORE: Column<CustomerPrice>[] = [
  { key: 'channel', label: 'Channel' },
  { key: 'state', label: 'State' },
  { key: 'margin', label: 'Contribution margin' },
]

function Elasticities({ rows }: { rows: Elasticity[] }) {
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-ink2">
        Elasticity is the change in units for a 1% price increase. Each product is compared with others of its family in
        the same region and month, so season, construction activity and inflation cannot be mistaken for a price effect.
        The simple estimate in the last column ignores this and is wrong.
      </p>
      <Table
        name="Price elasticity"
        rows={rows}
        id={(r) => r.family}
        sort="estimate"
        ascending
        columns={[
          { key: 'family', label: 'Product family', width: 200 },
          { key: 'estimate', label: 'Elasticity', format: 'num2' },
          { key: 'ci_low', label: '95% range, low', format: 'num2' },
          { key: 'ci_high', label: '95% range, high', format: 'num2' },
          {
            key: 'meaning',
            label: 'Meaning',
            value: (r) =>
              r.ci_high < -1
                ? 'Sensitive: sales fall when prices rise'
                : r.ci_low > -1
                  ? 'Not very sensitive: sales rise with prices'
                  : 'Unclear: test first',
            width: 250,
          },
          { key: 'observations', label: 'Observations', format: 'num' },
          {
            key: 'naive_estimate',
            label: 'Simple estimate',
            format: 'num2',
            help: 'Plain regression of units on price, shown to explain why it is not used',
          },
        ]}
      />
    </div>
  )
}

function Simulator({ d }: { d: Pricing }) {
  const [s, setS] = useState<Settings>(DEFAULTS)
  const [note, setNote] = useState<Note>(null)
  const [scenario, setScenario] = useState<Scenario>('Expected case')
  const [tab, setTab] = useState<Tab>('products')
  const [shock, setShock] = useState<'0.01' | '0.05' | '0.1'>('0.05')
  const [saved, setSaved] = useState<Saved[]>(() => {
    try {
      return JSON.parse(localStorage.getItem('scenarios') ?? '[]') as Saved[]
    } catch {
      return []
    }
  })
  const [name, setName] = useState('')
  const change = (c: Partial<Settings>) => setS((old) => ({ ...old, ...c }))
  const keep = (list: Saved[]) => {
    setSaved(list)
    localStorage.setItem('scenarios', JSON.stringify(list))
  }
  const elastic = useMemo(() => Object.fromEntries(d.elasticity.map((e) => [e.family, e])), [d])
  const today = useMemo(() => simulate(d.base, elastic), [d, elastic])
  const results = useMemo(
    () =>
      Object.fromEntries(
        Object.entries(d.scenarios).map(([k, x]) => [k, simulate(d.base, elastic, withScenario(s, x))]),
      ),
    [d, elastic, s],
  )
  const used = useMemo(() => withScenario(s, d.scenarios[scenario]), [s, d, scenario])
  const r = results[scenario]
  const bridge = useMemo(() => {
    const steps = simulationBridge(d.base, elastic, used)
      .filter((x) => Math.abs(x.value) > 500)
      .map((x) => ({ ...x, kind: 'step' as const }))
    return [
      { label: 'Today', value: today.total.contribution, kind: 'total' as const },
      ...steps,
      { label: scenario, value: r.total.contribution, kind: 'total' as const },
    ]
  }, [d, elastic, used, today, r, scenario])
  const low = useMemo(() => {
    let run = 0,
      least = Infinity
    for (const b of bridge) {
      run = b.kind === 'total' ? b.value : run + b.value
      least = Math.min(least, run)
    }
    const top = Math.max(...bridge.filter((b) => b.kind === 'total').map((b) => b.value))
    return Math.max(Math.floor((least - (top - least) * 0.6 - top * 0.02) / 5e6) * 5e6, 0)
  }, [bridge])
  const curve = useMemo(() => {
    const x = Array.from({ length: 21 }, (_, i) => Math.round((-0.05 + i * 0.005) * 1000) / 1000)
    const at = (reaction: Settings['reaction']) =>
      x.map(
        (p) =>
          simulate(d.base, elastic, { ...s, reaction, price: p, family_price: {}, sku_price: {} }).contribution_change,
      )
    return {
      x: x.map(String),
      series: [
        { name: 'Expected reaction', data: at('estimate') },
        { name: 'Strong reaction', data: at('low'), color: 's5' as const },
        { name: 'Weak reaction', data: at('high'), color: 's2' as const },
      ],
    }
  }, [d, elastic, s])
  const sensitivity = useMemo(() => {
    const h = Number(shock)
    const effect = (label: string, c: Partial<Settings>) => ({
      label,
      value: simulate(d.base, elastic, { ...used, ...c }).total.contribution - r.total.contribution,
    })
    const up = (v: number) => (1 + v) * (1 + h) - 1
    return [
      effect('Material cost', { material: up(used.material) }),
      effect('Conversion cost', { conversion: up(used.conversion) }),
      effect('Plant overhead', { overhead: up(used.overhead) }),
      effect('Freight cost', { freight: up(used.freight) }),
      effect('Market volume', { market: up(used.market) }),
      effect('List price', {
        price: up(used.price),
        family_price: Object.fromEntries(Object.entries(used.family_price).map(([k, v]) => [k, up(v)])),
        sku_price: Object.fromEntries(Object.entries(used.sku_price).map(([k, v]) => [k, up(v)])),
      }),
    ].sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
  }, [d, elastic, used, r, shock])
  const rows: [string, number, number, 'usd' | 'pct' | 'num', 'up' | 'down'][] = [
    ['List sales', today.total.gross_sales, r.total.gross_sales, 'usd', 'up'],
    [
      'Discounts',
      today.total.standard_discount + today.total.special_discount,
      r.total.standard_discount + r.total.special_discount,
      'usd',
      'down',
    ],
    ['Rebates', today.total.rebate, r.total.rebate, 'usd', 'down'],
    ['Net sales', today.total.net_sales, r.total.net_sales, 'usd', 'up'],
    ['Gross profit', today.total.gross_profit, r.total.gross_profit, 'usd', 'up'],
    ['Contribution', today.total.contribution, r.total.contribution, 'usd', 'up'],
    ['Gross margin', today.total.gross_margin, r.total.gross_margin, 'pct', 'up'],
    ['Contribution margin', today.total.contribution_margin, r.total.contribution_margin, 'pct', 'up'],
    ['Units', today.total.units, r.total.units, 'num', 'up'],
  ]
  const setSku = (p: ProductResult, v: number) => {
    change({ sku_price: { ...s.sku_price, [p.sku_code]: v } })
    setNote(null)
  }
  const products: Column<ProductResult>[] = [
    { key: 'product_name', label: 'Product', width: 210, wrap: true },
    {
      key: 'price_change',
      label: 'List price change',
      format: 'pct',
      width: 110,
      render: (p) => (
        <span className="inline-flex items-center justify-end gap-1">
          <input
            type="number"
            step={0.5}
            min={-30}
            max={30}
            aria-label={`List price change of ${p.product_name} in percent`}
            className="field h-8 w-[76px] text-right"
            value={+(priceOf(p, s) * 100).toFixed(2)}
            onChange={(e) => setSku(p, Math.min(Math.max(Number(e.target.value), -30), 30) / 100)}
          />
          %
        </span>
      ),
    },
    { key: 'units_change', label: 'Units', delta: 'pct', value: (p) => p.units / p.units_now - 1 },
    { key: 'net_sales', label: 'New net sales', format: 'usd' },
    { key: 'contribution_now', label: 'Contribution today', format: 'usd' },
    { key: 'contribution', label: 'New contribution', format: 'usd' },
    { key: 'gain', label: 'Change', delta: 'usd', value: (p) => p.contribution - p.contribution_now },
  ]
  const active = JSON.stringify(s) !== JSON.stringify(DEFAULTS)
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[330px_minmax(0,1fr)]">
      <div className="xl:sticky xl:top-[70px] xl:max-h-[calc(100vh-86px)] xl:overflow-y-auto xl:rounded-xl">
        <Controls d={d} s={s} change={change} note={note} setNote={setNote} />
      </div>
      <div className="min-w-0 space-y-5">
        <div className="grid gap-3 md:grid-cols-3" role="group" aria-label="Scenario">
          {(Object.keys(d.scenarios) as Scenario[]).map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={scenario === k}
              onClick={() => setScenario(k)}
              data-scenario={k}
              className={cx(
                'flex flex-col items-start rounded-xl border bg-card p-4 text-left shadow-card transition-colors',
                scenario === k ? 'border-brand ring-1 ring-brand' : 'hover:bg-soft',
              )}
            >
              <div className="font-semibold">{k}</div>
              <div className="mt-1 text-[24px] font-semibold tracking-tight">
                {Math.abs(results[k].contribution_change) < 0.5 ? '$0' : usd(results[k].contribution_change, true)}
              </div>
              <div className="text-[12.5px] text-ink2">
                contribution a year; margin {pct(results[k].total.contribution_margin)}
              </div>
              <p className="mt-2 text-[12px] leading-snug text-ink3">{d.scenarios[k].text}</p>
            </button>
          ))}
        </div>
        {!active && scenario === 'Expected case' && (
          <p className="rounded-lg bg-brandSoft px-4 py-2.5">
            Nothing is changed yet, so the expected case equals the last 12 months. Move a slider or use the recommended
            prices to see where the change comes from.
          </p>
        )}
        <div className="grid gap-5 2xl:grid-cols-2">
          <Card title={`Result: ${scenario.toLowerCase()}`} sub={`Today is ${d.label}.`}>
            <table className="num w-full text-[13px]" data-result>
              <thead>
                <tr className="border-b text-[12px] text-ink2">
                  <th className="py-1.5 text-left font-medium">Per year</th>
                  <th className="py-1.5 text-right font-medium">Today</th>
                  <th className="py-1.5 text-right font-medium">Simulated</th>
                  <th className="py-1.5 text-right font-medium">Change</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, a, b, f, good]) => (
                  <tr
                    key={label}
                    className={cx(
                      'border-b last:border-0',
                      ['Net sales', 'Gross profit', 'Contribution'].includes(label) && 'font-semibold',
                    )}
                  >
                    <td className="py-1.5">{label}</td>
                    <td className="py-1.5 text-right">{fmt(a, f)}</td>
                    <td className="py-1.5 text-right" data-new={label}>
                      {fmt(b, f)}
                    </td>
                    <td className="py-1.5 text-right">
                      <Delta
                        value={f === 'pct' ? b - a : b / a - 1}
                        kind={f === 'pct' ? 'pts' : 'pct'}
                        goodWhen={good}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 rounded-lg bg-soft px-3 py-2.5 text-[13px]" data-break-even>
              {r.break_even_volume == null ? (
                <>
                  <b>Break-even:</b> no volume can make up for these prices and costs.
                </>
              ) : Math.abs(r.break_even_volume) < 0.0005 ? (
                <>
                  <b>Break-even:</b> change a price or cost to see how much volume you could lose.
                </>
              ) : r.break_even_volume < 0 ? (
                <>
                  <b>Break-even:</b> volume may fall by {pct(-r.break_even_volume)} before contribution drops below
                  today. The model expects {pct(r.volume_change, 1, true)}.
                </>
              ) : (
                <>
                  <b>Break-even:</b> volume must grow by {pct(r.break_even_volume)} to earn the same contribution as
                  today. The model expects {pct(r.volume_change, 1, true)}.
                </>
              )}
            </p>
          </Card>
          <TrendChart
            title="Contribution and price level"
            sub="Yearly change in contribution for one list price change on all products, other settings as set."
            x={curve.x}
            months={false}
            xFormat={(v) => pct(Number(v), 1, true)}
            xName="List price change, all products"
            series={curve.series}
            format="usd"
            height={330}
            marks={[{ value: 0, label: 'Today', axis: 'y' }]}
          />
        </div>
        {bridge.length > 2 && (
          <Waterfall
            title="Where the change comes from"
            sub={`From today’s contribution to the ${scenario.toLowerCase()}. The axis starts at ${usd(low)}, so compare the steps, not the two totals.`}
            steps={bridge}
            format="usd"
            from={low}
            height={300}
          />
        )}
        <BarList
          title="Sensitivity"
          sub={`Effect on yearly contribution if one factor rises by ${pct(Number(shock), 0)}.`}
          rows={sensitivity}
          name="label"
          value="value"
          format="usd"
          diverging
          height={220}
          right={
            <Segmented
              label="Size of the change"
              value={shock}
              onChange={setShock}
              options={[
                { id: '0.01', label: '1%' },
                { id: '0.05', label: '5%' },
                { id: '0.1', label: '10%' },
              ]}
            />
          }
        />
        <Card pad={false}>
          <div className="px-5 pt-1">
            <Tabs
              label="Details"
              value={tab}
              onChange={setTab}
              options={[
                { id: 'products', label: 'By product' },
                { id: 'actions', label: 'Recommended' },
                { id: 'customers', label: 'By customer' },
                { id: 'rebates', label: 'Rebate program' },
                { id: 'elasticity', label: 'Elasticity' },
                { id: 'saved', label: saved.length ? `Saved (${saved.length})` : 'Saved' },
              ]}
            />
          </div>
          <div className="p-5">
            {tab === 'products' && (
              <Table
                name="Simulation by product"
                columns={products}
                rows={r.products}
                id={(p) => p.sku_code}
                search={['product_name', 'family', 'sku_code']}
                sort="contribution_now"
              />
            )}
            {tab === 'actions' && (
              <Table
                name="Recommended prices"
                columns={ACTIONS}
                more={ACTIONS_MORE}
                rows={d.actions}
                id={(a) => a.sku_code}
                search={['product_name', 'family', 'decision']}
                sort="contribution_effect"
              />
            )}
            {tab === 'customers' && (
              <>
                <p className="mb-3 max-w-3xl text-ink2">
                  Customers whose total discount or rush freight is well above similar customers. The suggestion closes
                  half of the discount gap, at most 2 points in one negotiation.
                </p>
                <Table
                  name="Customer prices"
                  columns={CUSTOMERS}
                  more={CUSTOMERS_MORE}
                  rows={d.customers}
                  id={(c) => c.customer_id}
                  search={['customer_name', 'channel', 'state', 'action']}
                  sort="contribution_effect"
                />
              </>
            )}
            {tab === 'rebates' && <RebateProgram d={d} />}
            {tab === 'elasticity' && <Elasticities rows={d.elasticity} />}
            {tab === 'saved' && (
              <div>
                <form
                  className="mb-4 flex flex-wrap gap-2"
                  onSubmit={(e) => {
                    e.preventDefault()
                    if (!name.trim()) return
                    keep([...saved.filter((x) => x.name !== name.trim()), { name: name.trim(), settings: s }])
                    setName('')
                  }}
                >
                  <input
                    className="field w-64"
                    aria-label="Scenario name"
                    placeholder="Name of this scenario"
                    value={name}
                    maxLength={60}
                    onChange={(e) => setName(e.target.value)}
                  />
                  <button className="btn" disabled={!name.trim()}>
                    <Save size={14} aria-hidden />
                    Save current settings
                  </button>
                </form>
                <Table
                  name="Saved scenarios"
                  empty="No scenario saved yet"
                  rows={saved.map((x) => {
                    const v = simulate(d.base, elastic, { ...DEFAULTS, ...x.settings })
                    return {
                      ...x,
                      net_sales: v.total.net_sales,
                      contribution: v.total.contribution,
                      change: v.contribution_change,
                      margin: v.total.contribution_margin,
                    }
                  })}
                  id={(x) => x.name}
                  columns={[
                    { key: 'name', label: 'Scenario' },
                    { key: 'net_sales', label: 'Net sales', format: 'usd' },
                    { key: 'contribution', label: 'Contribution', format: 'usd' },
                    { key: 'change', label: 'Change', delta: 'usd' },
                    { key: 'margin', label: 'Margin', format: 'pct' },
                    {
                      key: 'load',
                      label: '',
                      value: () => '',
                      render: (x) => (
                        <span className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            className="btn py-1"
                            onClick={() => {
                              setS({ ...DEFAULTS, ...x.settings })
                              setNote({ at: 'top', text: `Scenario "${x.name}" is loaded.` })
                            }}
                          >
                            Load
                          </button>
                          <button
                            type="button"
                            className="btn px-1.5 py-1"
                            aria-label={`Delete ${x.name}`}
                            onClick={() => keep(saved.filter((y) => y.name !== x.name))}
                          >
                            <Trash2 size={14} />
                          </button>
                        </span>
                      ),
                    },
                  ]}
                />
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}

export default function PricingPage() {
  const query = useFixed<Pricing>('pricing')
  return (
    <Ready query={query} height={640}>
      {(d) => <Simulator d={d} />}
    </Ready>
  )
}
