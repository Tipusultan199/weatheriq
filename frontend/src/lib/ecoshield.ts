/** Business case for the hypothetical EcoShield wrap. Mirrors backend/weatheriq/analytics/ecoshield.py; pricing.test.ts compares both. */
export interface Assumption {
  value: number
  low: number
  high: number
  label: string
  unit: string
  basis: string
}
export type AssumptionName =
  | 'market_growth'
  | 'volume_factor'
  | 'price_premium'
  | 'unit_cost_premium'
  | 'cannibalization'
  | 'capex'
  | 'marketing_factor'
  | 'discount_rate'
export interface Inputs {
  product: string
  note: string
  first_sales_year: number
  assumptions: Record<AssumptionName, Assumption>
  scenarios: Record<string, Partial<Record<AssumptionName, number>>>
  fixed: {
    wall_area_single_family: number
    wall_area_2to4: number
    wall_area_5plus: number
    roll_sqft: number
    waste: number
    green_spec_share: number[]
    capture: number[]
    development_cost: number
    development_phase_gate: number
    marketing: number[]
    team_cost: number
    working_capital_share: number
    tax_rate: number
    depreciation_years: number
    learning_rate: number
    price_growth: number
    cost_growth: number
  }
}
export interface Facts {
  units_1: number
  units_2to4: number
  units_5plus: number
  realization: number
  selling_rate: number
  unit_contribution: number
  list_price: number
  unit_cost: number
}
export interface Year {
  year: number
  rolls: number
  net_sales: number
  contribution: number
  cannibalized: number
  marketing: number
  team: number
  development: number
  depreciation: number
  operating_profit: number
  tax: number
  working_capital: number
  capex: number
  cash_flow: number
}
export interface Case {
  years: Year[]
  npv: number
  irr: number | null
  payback_years: number | null
  roi: number
  investment: number
  addressable_sqft: number
  net_price: number
  list_price: number
  unit_cost: number
  unit_contribution: number
  break_even_rolls: number | null
}
export const YEARS = 5

export const npv = (rate: number, flows: number[]) => flows.reduce((t, v, i) => t + v / (1 + rate) ** i, 0)

/** Bisection between -90% and +300%. Null when the flows never change sign in that range. */
export function irr(flows: number[]): number | null {
  let lo = -0.9
  let hi = 3
  if (npv(lo, flows) * npv(hi, flows) > 0) return null
  for (let i = 0; i < 200; i++) {
    const mid = (lo + hi) / 2
    if (npv(lo, flows) * npv(mid, flows) <= 0) hi = mid
    else lo = mid
  }
  return (lo + hi) / 2
}

export function evaluate(inputs: Inputs, facts: Facts, changes: Partial<Record<AssumptionName, number>> = {}): Case {
  const f = inputs.fixed
  const value = Object.fromEntries(Object.entries(inputs.assumptions).map(([k, v]) => [k, v.value])) as Record<
    AssumptionName,
    number
  >
  const a = { ...value, ...changes }
  const area =
    facts.units_1 * f.wall_area_single_family +
    facts.units_2to4 * f.wall_area_2to4 +
    facts.units_5plus * f.wall_area_5plus
  const price0 = facts.list_price * (1 + a.price_premium) * facts.realization
  const cost0 = facts.unit_cost * (1 + a.unit_cost_premium)
  const depreciation = a.capex / f.depreciation_years
  const marketing = f.marketing.map((m) => m * a.marketing_factor)
  const start = f.development_cost + marketing[0]
  const years: Year[] = [
    {
      year: inputs.first_sales_year - 1,
      rolls: 0,
      net_sales: 0,
      contribution: 0,
      cannibalized: 0,
      marketing: marketing[0],
      team: 0,
      development: f.development_cost,
      depreciation: 0,
      operating_profit: -start,
      tax: -start * f.tax_rate,
      working_capital: 0,
      capex: a.capex,
      cash_flow: -start * (1 - f.tax_rate) - a.capex,
    },
  ]
  let held = 0
  for (let t = 1; t <= YEARS; t++) {
    const market = area * (1 + a.market_growth) ** t * f.waste
    const rolls = (market * f.green_spec_share[t - 1] * f.capture[t - 1] * a.volume_factor) / f.roll_sqft
    const sales = rolls * price0 * (1 + f.price_growth) ** t
    const contribution = sales * (1 - facts.selling_rate) - rolls * cost0 * (1 + f.cost_growth - f.learning_rate) ** t
    const cannibalized = rolls * a.cannibalization * facts.unit_contribution * (1 + f.price_growth) ** t
    const profit = contribution - cannibalized - marketing[t] - f.team_cost - depreciation
    const need = sales * f.working_capital_share
    const change = need - held
    held = need
    const release = t === YEARS ? held : 0
    years.push({
      year: inputs.first_sales_year + t - 1,
      rolls,
      net_sales: sales,
      contribution,
      cannibalized,
      marketing: marketing[t],
      team: f.team_cost,
      development: 0,
      depreciation,
      operating_profit: profit,
      tax: profit * f.tax_rate,
      working_capital: change - release,
      capex: 0,
      cash_flow: profit * (1 - f.tax_rate) + depreciation - change + release,
    })
  }
  const flows = years.map((y) => y.cash_flow)
  let total = 0
  let payback: number | null = null
  flows.forEach((v, t) => {
    if (t && total < 0 && total + v >= 0) payback = t - 1 + -total / v
    total += v
  })
  const investment = a.capex + start
  const unit = price0 * (1 - facts.selling_rate) - cost0 - a.cannibalization * facts.unit_contribution
  return {
    years,
    npv: npv(a.discount_rate, flows),
    irr: irr(flows),
    payback_years: payback,
    roi: total / investment,
    investment,
    addressable_sqft: area,
    net_price: price0,
    list_price: facts.list_price * (1 + a.price_premium),
    unit_cost: cost0,
    unit_contribution: unit,
    break_even_rolls: unit > 0 ? (f.team_cost + marketing[YEARS] + depreciation) / unit : null,
  }
}
