import type { Inputs, Facts, Case, AssumptionName } from './ecoshield'
import type { BaseRow, Elasticity, Partner, ScenarioRule, Tier } from './pricing'

export type Row = Record<string, unknown>
export interface Meta {
  first_month: string
  last_month: string
  note: string
  size: { order_lines: number; customers: number; distributors: number; products: number; retrieved: string }
  periods: { id: string; label: string; start: string; end: string }[]
  families: string[]
  regions: string[]
  channels: string[]
  states: { state: string; state_name: string; fips: string; region: string }[]
  skus: { sku_code: string; product_name: string; product_line: string; family: string }[]
}
export interface Metric {
  value: number | null
  prior: number | null
  yoy?: number | null
  change?: number | null
  mom: number | null
  budget?: number | null
  budget_variance?: number | null
}
export type Kpis = Record<
  | 'net_sales'
  | 'gross_profit'
  | 'contribution'
  | 'units'
  | 'asp'
  | 'price_per_sqft'
  | 'gross_margin'
  | 'contribution_margin'
  | 'realization',
  Metric
>
export interface Month {
  month: string
  net_sales: number
  gross_profit: number
  contribution: number
  units: number
  gross_margin: number
  contribution_margin: number
  asp: number
  budget_net_sales: number | null
  budget_gross_profit: number | null
  prior_net_sales: number | null
  prior_gross_profit: number | null
  prior_units: number | null
  in_period: boolean
}
export interface Slice {
  name: string
  units: number
  net_sales: number
  gross_profit: number
  contribution: number
  special_discount: number
  leakage: number
  gross_sales: number
  sqft: number
  prior_net_sales: number | null
  prior_gross_profit: number | null
  prior_units: number | null
  gross_margin: number
  contribution_margin: number
  prior_gross_margin: number | null
  growth: number | null
  asp: number
}
export interface Insight {
  id: string
  tone: 'good' | 'bad' | 'neutral'
  title: string
  detail: string
  page: string
  impact_usd: number | null
}
export interface Overview {
  label: string
  kpis: Kpis
  last_month: string
  trend: Month[]
  families: Slice[]
  channels: Slice[]
  regions: Slice[]
  states: Slice[]
  insights: Insight[]
  opportunities: Insight[]
}
export interface Sales {
  label: string
  kpis: Kpis
  trend: Month[]
  season: { year: number; month: number; net_sales: number; units: number }[]
  by_region: Slice[]
  by_state: Slice[]
  by_channel: Slice[]
  by_family: Slice[]
  by_product_line: Slice[]
  by_sku: Slice[]
}
export interface Product {
  sku_id: number
  sku_code: string
  product_name: string
  product_line: string
  family: string
  coverage_sqft: number
  units: number
  net_sales: number
  gross_profit: number
  contribution: number
  returns: number
  prior_net_sales: number | null
  list_price: number
  unit_cost: number
  closing_units: number
  stock_value: number
  days_of_supply: number
  centers_below_reorder: number
  cumulative_share: number
  gross_margin: number
  contribution_margin: number
  growth: number | null
  asp: number
  return_rate: number
  price_per_sqft: number
  abc: 'A' | 'B' | 'C'
  decision: string
}
export interface PriceAction {
  sku_id: number
  sku_code: string
  product_name: string
  family: string
  list_price: number
  change_pct: number
  new_price: number
  elasticity: number
  market_gap_pct: number | null
  contribution_margin: number
  contribution_now: number
  sales_effect: number
  contribution_effect: number
  effect_low: number
  effect_high: number
  decision: string
  reason: string
}
export interface StockRow {
  dc: string
  location: string
  sku_id: number
  sku_code: string
  product_name: string
  family: string
  closing_units: number
  lead_time_days: number
  safety_stock: number
  stock_value: number
  monthly_forecast: number
  days_of_supply: number
  expedited_12m: number
  order_units: number
  status: string
}
export interface ProductDetail {
  product: Row & {
    sku_code: string
    product_name: string
    product_line: string
    family: string
    spec_url: string | null
    retrieved: string | null
  }
  history: { month: string; units: number; net_sales: number; margin: number; list_price: number; unit_cost: number }[]
  prices: Row[]
  stock: StockRow[]
  issues: Issue[]
  action: PriceAction
}
export interface CustomerPrice {
  customer_id: number
  customer_name: string
  channel: string
  state: string
  net_sales: number
  discount_rate: number
  peer_discount: number
  peer_count: number
  rush_share: number
  return_rate: number
  freight_rate: number
  peer_freight: number
  margin: number
  discount_gap: number
  discount_change: number
  sales_effect: number
  contribution_effect: number
  action: string
}
export interface Gap {
  product: string
  category: string
  own_price: number
  other_price: number | null
  brands: number | null
  gap: number | null
}
export interface Pricing {
  label: string
  base: BaseRow[]
  elasticity: Elasticity[]
  scenarios: Record<string, ScenarioRule>
  partners: Partner[]
  actions: PriceAction[]
  customers: CustomerPrice[]
  market_gap: Gap[]
  tiers: Tier[]
  policy: { channel: string; special_limit: number }[]
}
export interface Bridge {
  measure: string
  label: string
  prior_label: string
  start: number | null
  end: number | null
  change: number
  steps: { key: string; label: string; value: number }[]
  unexplained: number
}
export interface Profitability {
  label: string
  totals: Record<string, number | null>
  waterfall: { key: string; label: string; kind: 'total' | 'step'; value: number; share_of_list: number }[]
  bridge: Bridge
  bridge_contribution: Bridge
  bridge_previous: Bridge
  families: (Row & { name: string })[]
  rebate_label: string
  unit_economics: {
    month: string
    gross_sales: number
    net_sales: number
    material_cost: number
    conversion_cost: number
    overhead_cost: number
    freight_cost: number
    gross_margin: number
    contribution_margin: number
    resin_index: number | null
  }[]
  leakage: {
    month: string
    special_discount: number
    leakage: number
    gross_sales: number
    leakage_rate: number
    special_rate: number
  }[]
  leakage_by_channel: { name: string; leakage: number; special_discount: number; rate: number }[]
  rebates: {
    partner_type: string
    partner_id: number
    partner: string
    agreement_tier: string
    earned_tier: string
    eligible_sales: number
    accrued: number
    earned: number
    paid: number
    overpaid: number | null
    over_accrued: number
    open_earned: number | null
  }[]
  rebate_totals: Record<'eligible_sales' | 'accrued' | 'earned' | 'paid' | 'overpaid' | 'over_accrued', number>
}
export interface CustomerRow {
  customer_id: number
  customer_name: string
  customer_type: string
  channel: string
  state: string
  distributor_name: string | null
  segment: string
  net_sales: number
  contribution: number
  margin: number
  growth: number | null
  discount_rate: number
  rush_share: number
  returns: number
  orders: number
  last_order: string
}
export interface Distributor {
  distributor_id: number
  distributor_name: string
  state: string
  region: string
  agreement_tier: string
  net_sales: number
  gross_sales: number
  gross_profit: number
  contribution: number
  special_discount: number
  leakage: number
  rebate: number
  customers: number
  special_share: number
  special_rate: number
  margin: number
  median_rate: number
  excess_discount: number
  flagged: boolean
}
export interface Customers {
  label: string
  count: number
  segments: {
    segment: string
    customers: number
    net_sales: number
    contribution: number
    discounts: number
    gross_sales: number
    margin: number
    share: number
  }[]
  customers: CustomerRow[]
  points: [number, number, string, string][]
  top_tenth: { customers: number; share: number }
  distributors: Distributor[]
  average_margin: number | null
}
export interface CustomerDetail {
  customer: Row & {
    customer_name: string
    customer_type: string
    channel_name: string
    state_name: string
    distributor_name: string | null
    customer_since: string
    trade_discount: number
    cash_discount: number
  }
  months: { month: string; net_sales: number; contribution: number }[]
  families: { name: string; net_sales: number; margin: number }[]
  totals: Record<string, number | null>
  price: CustomerPrice | null
}
export interface StateScore {
  state: string
  state_name: string
  region: string
  division: string
  population: number
  permits_12m: number
  permits_prior_12m: number
  permit_growth: number
  permits_per_1000: number
  value_12m_musd: number
  single_family_share: number
  precip_in: number
  net_sales_12m: number
  sales_growth: number | null
  sales_per_permit: number
  penetration_index: number
  distributors: number
  permits_per_distributor: number | null
  size_score: number
  growth_score: number
  intensity_score: number
  weather_score: number
  gap_score: number
  access_score: number
  attractiveness: number
  opportunity: number
  score: number
  rank: number
  headroom_usd: number
  position: string
}
export interface Spec {
  brand: string
  product: string
  category: string
  perms: number | null
  perms_note: string | null
  water_resistance_cm: number | null
  water_note: string | null
  uv_days: number | null
  warranty: string | null
  warranty_years: number | null
  install_method: string | null
  labor_note: string | null
  distribution_note: string | null
  spec_url: string
  retrieved: string
}
export interface RetailPrice {
  brand: string
  product: string
  category: string
  size: string
  coverage_sqft: number
  retailer: string
  url: string
  price_usd: number
  usd_per_sqft: number
  retrieved: string
}
export interface Market {
  states: StateScore[]
  permits: { month: string; region: string; single: number; total: number }[]
  macro: { series_id: string; month: string; value: number }[]
  specs: Spec[]
  prices: RetailPrice[]
  gaps: Gap[]
  series: {
    series_id: string
    name: string
    source: string
    unit: string
    seasonally_adjusted: boolean
    release_lag_months: number
    url: string
    last_month: string
    retrieved: string
  }[]
}
export interface ForecastRow {
  split: 'test' | 'future' | string
  model: string
  family: string
  month: string
  forecast: number
  actual: number | null
  lo80: number | null
  hi80: number | null
  lo95: number | null
  hi95: number | null
}
export interface Forecast {
  meta: {
    champion: string
    validation_origins: string[]
    test_months: string[]
    validation_wape: Record<string, number>
    test_wape: Record<string, number>
    test_coverage: Record<string, number>
    test_wape_total: number
    test_bias: number
  }
  scores: {
    split: string
    model: string
    family: string
    mae: number
    rmse: number
    wape: number
    bias: number
    n: number
  }[]
  history: { family: string; month: string; units: number }[]
  forecast: ForecastRow[]
  importance: { feature: string; importance: number }[]
  inventory: StockRow[]
}
export interface Campaign {
  campaign_id: number
  campaign_name: string
  campaign_type: string
  family: string
  region: string
  start_month: string
  end_month: string
  budget_usd: number
  actual_spend_usd: number
  leads: number
  promo_discount: number
  baseline_sales: number
  actual_sales: number
  uplift: number
  std_error: number
  incremental_sales: number
  incremental_profit: number
  profit_low: number
  profit_high: number
  spend: number
  roi: number
  verdict: string
}
export interface CampaignType {
  campaign_type: string
  campaigns: number
  spend: number
  incremental_sales: number
  incremental_profit: number
  roi: number
  uplift: number
  leads: number
  cost_per_lead: number
}
export interface Task {
  task_id: number
  phase: string
  task: string
  department: string
  start_date: string
  due_date: string
  depends_on: number[]
  is_gate: boolean
  progress: number
  note: string
  updated_at: string
}
export interface Plan {
  positioning: string
  messages: { audience: string; message: string; proof: string }[]
  segments: { name: string; need: string; why: string; priority: number; channel: string }[]
  go_to_market: { stage: string; when: string; what: string; goal: string }[]
  pricing: string[]
  campaign: { tactic: string; share: number; measure: string }[]
  departments: string[]
  raci: { deliverable: string; R: string[]; A: string; C: string[]; I: string[] }[]
  risks: { risk: string; likelihood: number; impact: number; response: string; owner: string }[]
  gates: {
    task: number
    name: string
    decision: string
    criteria: { text: string; evidence: string; owner: string; result: string }[]
  }[]
}
export interface Commercialization {
  plan: Plan
  tasks: Task[]
  states: {
    state: string
    state_name: string
    score: number
    permits_12m: number
    penetration_index: number
    distributors: number
    position: string
  }[]
  case: {
    inputs: Inputs
    facts: Facts
    base: Case
    scenarios: Record<string, Pick<Case, 'npv' | 'irr' | 'payback_years' | 'roi' | 'investment' | 'years'>>
    npv_zero: Partial<Record<AssumptionName, number | null>>
    tornado: {
      name: AssumptionName
      label: string
      unit: string
      low_input: number
      high_input: number
      npv_low: number
      npv_high: number
      range: number
    }[]
  }
}
export interface Issue {
  issue_id: number
  listing_id: number
  system: string
  sku_code: string
  product_name: string
  issue: string
  field: string
  severity: 'High' | 'Medium' | 'Low' | string
  found: string | null
  expected: string | null
  action: string
  owner: string
  status: 'Open' | 'In review' | 'Corrected' | 'Dismissed'
  note: string | null
  updated_at: string
}
export interface SystemScore {
  system: string
  listings: number
  open_issues: number
  clean_listings: number
  score: number
}
export interface ProductData {
  systems: SystemScore[]
  issues: Issue[]
  findings: {
    finding_id: number
    product: string
    page_url: string
    check_type: string
    quoted_text: string
    observation: string
    suggested_action: string
    retrieved: string
  }[]
}
export type AnswerChart =
  | {
      kind: 'bar' | 'line'
      horizontal?: boolean
      format: string
      categories: string[]
      series: { name: string; data: (number | null)[] }[]
      band?: { low: (number | null)[]; high: (number | null)[]; name: string }
    }
  | {
      kind: 'waterfall'
      format: string
      start: { name: string; value: number }
      steps: { name: string; value: number }[]
      end: { name: string; value: number }
    }
export interface Answer {
  title: string
  headline: string
  points: string[]
  actions: string[]
  table: { columns: { key: string; label: string; format: string }[]; rows: Row[] } | null
  chart: AnswerChart | null
  sql: string[]
  scope: string
  page: string
  note?: string
  narrative?: string
}
export interface AssistantReply {
  question: string
  answered: boolean
  mode?: string
  model?: string
  message?: string
  answer?: Answer
  evidence?: { name: string; sql: string }[]
  suggestions?: string[]
  seconds?: number
}
export interface Status {
  sources: {
    dataset: string
    provider: string
    kind: 'Real' | 'Estimated' | 'Synthetic' | string
    url: string
    rows_loaded: number
    last_period: string | null
    retrieved: string | null
    used_for: string
  }[]
  checks: { check_id: number; area: string; check_name: string; passed: boolean; detail: string; checked_at: string }[]
  anomalies: {
    anomaly_id: number
    month: string
    area: string
    item: string
    measure: string
    value: number
    usual: number
    z: number
    impact_usd: number
    message: string
  }[]
}
