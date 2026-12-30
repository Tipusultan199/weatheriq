/**
 * Pricing and rebate simulator. Mirrors backend/weatheriq/analytics/simulator.py; pricing.test.ts compares both.
 * The base is the last 12 months, product by product. Costs move with the units, commission with the sales.
 */
export interface BaseRow {
  sku_code: string
  product_name: string
  family: string
  units: number
  gross_sales: number
  trade_discount: number
  volume_discount: number
  promo_discount: number
  special_discount: number
  leakage: number
  invoiced_sales: number
  rebate: number
  cash_discount: number
  returns: number
  net_sales: number
  material_cost: number
  conversion_cost: number
  overhead_cost: number
  gross_profit: number
  freight_cost: number
  commission: number
  contribution: number
}
export interface Elasticity {
  family: string
  estimate: number
  std_error: number
  ci_low: number
  ci_high: number
  naive_estimate: number
  observations: number
  method: string
}
export type Reaction = 'low' | 'estimate' | 'high'
export interface Settings {
  price: number
  family_price: Record<string, number>
  sku_price: Record<string, number>
  discount_points: number
  leakage_recovered: number
  rebate_points: number
  material: number
  conversion: number
  overhead: number
  freight: number
  market: number
  reaction: Reaction
  fixed_overhead: boolean
}
export interface ScenarioRule {
  reaction: Reaction
  material: number
  market: number
  text: string
}

export const DEFAULTS: Settings = {
  price: 0,
  family_price: {},
  sku_price: {},
  discount_points: 0,
  leakage_recovered: 0,
  rebate_points: 0,
  material: 0,
  conversion: 0,
  overhead: 0,
  freight: 0,
  market: 0,
  reaction: 'estimate',
  fixed_overhead: false,
}
const STRESS = 1.5
export const RESULTS = [
  'units',
  'gross_sales',
  'standard_discount',
  'special_discount',
  'invoiced_sales',
  'rebate',
  'cash_discount',
  'returns',
  'net_sales',
  'material_cost',
  'conversion_cost',
  'overhead_cost',
  'gross_profit',
  'freight_cost',
  'commission',
  'contribution',
] as const
export type Result = Record<(typeof RESULTS)[number], number>
export type ProductResult = Result & {
  sku_code: string
  product_name: string
  family: string
  contribution_now: number
  net_sales_now: number
  units_now: number
  price_change: number
  fixed: number
  at_old_volume: number
}
export interface Simulation {
  products: ProductResult[]
  total: Result & { gross_margin: number; contribution_margin: number }
  contribution_change: number
  volume_change: number
  break_even_volume: number | null
}

export const reaction = (e: Elasticity, kind: Reaction) =>
  kind === 'low' ? Math.min(e.ci_low, STRESS * e.estimate) : kind === 'high' ? Math.min(e.ci_high, 0) : e.estimate
export const priceOf = (r: { sku_code: string; family: string }, s: Settings) =>
  s.sku_price[r.sku_code] ?? s.family_price[r.family] ?? s.price

export function product(r: BaseRow, e: Elasticity, s: Settings): ProductResult {
  const price = priceOf(r, s)
  const listed = r.gross_sales * (1 + price)
  const standard =
    listed * ((r.trade_discount + r.volume_discount + r.promo_discount) / r.gross_sales + s.discount_points)
  const special = (listed * (r.special_discount - r.leakage * s.leakage_recovered)) / r.gross_sales
  const bill = listed - standard - special
  const rebate = bill * (r.rebate / r.invoiced_sales + s.rebate_points)
  const cash = (bill * r.cash_discount) / r.invoiced_sales
  const returns = (bill * r.returns) / r.invoiced_sales
  const net = bill - rebate - cash - returns
  const k = (net / r.net_sales) ** reaction(e, s.reaction) * (1 + s.market)
  const overhead = r.overhead_cost * (1 + s.overhead)
  const material = r.material_cost * (1 + s.material)
  const conversion = r.conversion_cost * (1 + s.conversion)
  const moving = s.fixed_overhead ? 0 : overhead
  const fixed = s.fixed_overhead ? overhead : 0
  const freight = r.freight_cost * (1 + s.freight)
  const commission = (bill * r.commission) / r.invoiced_sales
  const gross_profit = k * (net - material - conversion - moving) - fixed
  return {
    sku_code: r.sku_code,
    product_name: r.product_name,
    family: r.family,
    contribution_now: r.contribution,
    net_sales_now: r.net_sales,
    units_now: r.units,
    price_change: price,
    fixed,
    units: r.units * k,
    gross_sales: listed * k,
    standard_discount: standard * k,
    special_discount: special * k,
    invoiced_sales: bill * k,
    rebate: rebate * k,
    cash_discount: cash * k,
    returns: returns * k,
    net_sales: net * k,
    material_cost: material * k,
    conversion_cost: conversion * k,
    overhead_cost: moving * k + fixed,
    gross_profit,
    freight_cost: freight * k,
    commission: commission * k,
    contribution: gross_profit - k * (freight + commission),
    at_old_volume: net - material - conversion - moving - freight - commission,
  }
}

const sum = <T>(rows: T[], f: (r: T) => number) => rows.reduce((t, r) => t + f(r), 0)

export function simulate(
  rows: BaseRow[],
  elastic: Record<string, Elasticity>,
  settings: Partial<Settings> = {},
): Simulation {
  const s = { ...DEFAULTS, ...settings }
  const products = rows.map((r) => product(r, elastic[r.family], s))
  const total = Object.fromEntries(RESULTS.map((k) => [k, sum(products, (p) => p[k])])) as Result
  const now = sum(rows, (r) => r.contribution)
  const margin = sum(products, (p) => p.at_old_volume)
  return {
    products,
    total: {
      ...total,
      gross_margin: total.gross_profit / total.net_sales,
      contribution_margin: total.contribution / total.net_sales,
    },
    contribution_change: total.contribution - now,
    volume_change: total.units / sum(rows, (r) => r.units) - 1,
    break_even_volume: margin > 0 ? (now + sum(products, (p) => p.fixed)) / margin - 1 : null,
  }
}

export const withScenario = (s: Settings, x: ScenarioRule): Settings => ({
  ...s,
  reaction: x.reaction,
  material: s.material + x.material,
  market: s.market + x.market,
})

/**
 * List price change per product that earns the most contribution, with a limit per product and a floor for total net sales.
 * With constant elasticity e < -1 the best price has a closed form; for e >= -1 profit rises with price, so the limit applies.
 * A shadow price on net sales is raised by bisection until the floor holds.
 */
export function optimise(
  rows: BaseRow[],
  elastic: Record<string, Elasticity>,
  settings: Settings,
  limit: number,
  salesFloor: number,
  capped: Set<string> = new Set(),
): { prices: Record<string, number>; reached: boolean } {
  const s = { ...settings, price: 0, family_price: {}, sku_price: {} }
  const flat = rows.map((r) => {
    const p = product(r, elastic[r.family], s)
    const k = p.units / r.units
    return {
      code: r.sku_code,
      e: reaction(elastic[r.family], s.reaction),
      net: p.net_sales / k,
      commission: p.commission / k,
      cost: p.net_sales / k - p.commission / k - p.at_old_volume,
    }
  })
  const floor = salesFloor * sum(rows, (r) => r.net_sales)
  const best = (shadow: number) =>
    Object.fromEntries(
      flat.map((p) => {
        const top = capped.has(p.code) ? 0 : limit
        const free = p.e < -1 ? ((p.e / (1 + p.e)) * p.cost) / (p.net - p.commission + shadow * p.net) - 1 : top
        return [p.code, Math.round(Math.min(Math.max(free, -limit), top) * 1000) / 1000]
      }),
    )
  const sales = (prices: Record<string, number>) => simulate(rows, elastic, { ...s, sku_price: prices }).total.net_sales
  let prices = best(0)
  if (sales(prices) >= floor) return { prices, reached: true }
  let low = 0
  let high = 1
  while (sales(best(high)) < floor && high < 64) high *= 2
  if (sales(best(high)) < floor) return { prices: best(high), reached: false }
  for (let i = 0; i < 40; i++) {
    const mid = (low + high) / 2
    if (sales(best(mid)) >= floor) high = mid
    else low = mid
  }
  prices = best(high)
  return { prices, reached: true }
}

export interface Partner {
  distributor_id: number
  partner: string
  state: string
  agreement_tier: string
  sales: number
  prior_sales: number
  earned: number
}
export interface Tier {
  tier: string
  min_yearly_sales: number
  rebate_rate: number
}
export interface RebateRules {
  growth_bonus: number
  growth_hurdle: number
  automatic: boolean
}
export const REBATE_RULES: RebateRules = { growth_bonus: 0.005, growth_hurdle: 0.05, automatic: false }

/** Yearly rebate cost of a tier table. Contracts pay the lower of the agreed tier and the reached tier, unless upgrades are automatic. */
export function rebateProgram(partners: Partner[], tiers: Tier[], rules: RebateRules = REBATE_RULES) {
  const steps = [...tiers].sort((a, b) => a.min_yearly_sales - b.min_yearly_sales)
  const rows = partners.map((p) => {
    const reached = Math.max(steps.filter((t) => p.sales >= t.min_yearly_sales).length - 1, 0)
    const level = rules.automatic
      ? reached
      : Math.min(
          reached,
          steps.findIndex((t) => t.tier === p.agreement_tier),
        )
    const grows = p.prior_sales > 0 && p.sales / p.prior_sales - 1 > rules.growth_hurdle
    const rate = steps[level].rebate_rate + (grows ? rules.growth_bonus : 0)
    return { ...p, tier: steps[level].tier, reached_tier: steps[reached].tier, rate, cost: p.sales * rate }
  })
  const sales = sum(rows, (r) => r.sales)
  const cost = sum(rows, (r) => r.cost)
  return {
    partners: rows,
    sales,
    cost,
    rate: cost / sales,
    tiers: steps.map((t) => ({
      tier: t.tier,
      partners: rows.filter((r) => r.tier === t.tier).length,
      cost: sum(
        rows.filter((r) => r.tier === t.tier),
        (r) => r.cost,
      ),
    })),
  }
}

/** Steps from today's contribution to the simulated one: volume at today's margin, then price and cost changes on the new volume. Adds up exactly. */
export function simulationBridge(
  rows: BaseRow[],
  elastic: Record<string, Elasticity>,
  s: Settings,
): { label: string; value: number }[] {
  const steps = {
    Volume: 0,
    'List price': 0,
    'Standard discounts': 0,
    'Special discounts': 0,
    'Rebates, cash, returns': 0,
    Material: 0,
    Conversion: 0,
    'Plant overhead': 0,
    Freight: 0,
    Commission: 0,
  }
  for (const r of rows) {
    const p = product(r, elastic[r.family], s)
    const k = p.units / r.units
    steps.Volume += (k - 1) * (r.contribution + (s.fixed_overhead ? r.overhead_cost : 0))
    steps['List price'] += p.gross_sales - k * r.gross_sales
    steps['Standard discounts'] -= p.standard_discount - k * (r.trade_discount + r.volume_discount + r.promo_discount)
    steps['Special discounts'] -= p.special_discount - k * r.special_discount
    steps['Rebates, cash, returns'] -=
      p.rebate + p.cash_discount + p.returns - k * (r.rebate + r.cash_discount + r.returns)
    steps.Material -= p.material_cost - k * r.material_cost
    steps.Conversion -= p.conversion_cost - k * r.conversion_cost
    steps['Plant overhead'] -= p.overhead_cost - (s.fixed_overhead ? 1 : k) * r.overhead_cost
    steps.Freight -= p.freight_cost - k * r.freight_cost
    steps.Commission -= p.commission - k * r.commission
  }
  return Object.entries(steps).map(([label, value]) => ({ label, value }))
}
