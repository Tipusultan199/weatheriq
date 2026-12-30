import { describe, expect, it } from 'vitest'
import { evaluate, irr, npv, type AssumptionName, type Case, type Facts, type Inputs } from './ecoshield'
import fixture from './parity.json'
import {
  DEFAULTS,
  optimise,
  rebateProgram,
  REBATE_RULES,
  RESULTS,
  simulate,
  simulationBridge,
  withScenario,
  type BaseRow,
  type Elasticity,
  type Partner,
  type ScenarioRule,
  type Settings,
  type Simulation,
  type Tier,
} from './pricing'

const base = fixture.pricing.base as BaseRow[]
const elastic = fixture.pricing.elastic as Record<string, Elasticity>
const cases = fixture.pricing.cases as unknown as {
  settings: Partial<Settings>
  result: Omit<Simulation, 'products'>
}[]
const now = base.reduce((t, r) => t + r.contribution, 0)

/** Equal to about nine digits; the two languages add up in a different order. */
const near = (got: number | null, want: number | null, name = '') => {
  if (want == null || got == null) expect(got, name).toBe(want)
  else
    expect(Math.abs(got - want), `${name}: ${got} and ${want}`).toBeLessThanOrEqual(1e-9 * Math.max(Math.abs(want), 1))
}

describe('pricing simulator', () => {
  it.each(cases)('equals Python for $settings', ({ settings, result }) => {
    const x = simulate(base, elastic, settings)
    for (const k of [...RESULTS, 'gross_margin', 'contribution_margin'] as const) near(x.total[k], result.total[k], k)
    near(x.contribution_change, result.contribution_change, 'contribution_change')
    near(x.volume_change, result.volume_change, 'volume_change')
    near(x.break_even_volume, result.break_even_volume, 'break_even_volume')
  })

  it('gives today’s result without any change', () => {
    const x = simulate(base, elastic)
    expect(x.contribution_change).toBeCloseTo(0, 4)
    near(x.volume_change, 0)
    near(x.break_even_volume, 0)
  })

  it('orders the scenarios from worst to best', () => {
    const rules = fixture.pricing.scenarios as Record<string, ScenarioRule>
    const [worst, expected, best] = ['Worst case', 'Expected case', 'Best case'].map(
      (n) => simulate(base, elastic, withScenario({ ...DEFAULTS, price: 0.03 }, rules[n])).total.contribution,
    )
    expect(worst).toBeLessThan(expected)
    expect(expected).toBeLessThan(best)
  })

  it.each(cases)('explains the whole change step by step for $settings', ({ settings }) => {
    const s = { ...DEFAULTS, ...settings }
    const steps = simulationBridge(base, elastic, s)
    expect(steps).toHaveLength(10)
    expect(steps.reduce((t, x) => t + x.value, 0)).toBeCloseTo(simulate(base, elastic, s).contribution_change, 3)
  })
})

describe('best prices', () => {
  const contribution = (prices: Record<string, number>) => simulate(base, elastic, { sku_price: prices }).total

  it('stay inside the limit and beat equal price changes', () => {
    const { prices, reached } = optimise(base, elastic, DEFAULTS, 0.05, 0)
    expect(reached).toBe(true)
    expect(Object.keys(prices)).toHaveLength(base.length)
    expect(Math.max(...Object.values(prices).map(Math.abs))).toBeLessThanOrEqual(0.05)
    const best = contribution(prices).contribution
    for (const flat of [-0.05, -0.02, 0, 0.02, 0.05])
      expect(best).toBeGreaterThanOrEqual(
        contribution(Object.fromEntries(base.map((r) => [r.sku_code, flat]))).contribution - 1,
      )
  })

  it('are optimal: moving any single price earns less', () => {
    const { prices } = optimise(base, elastic, DEFAULTS, 0.05, 0)
    const best = contribution(prices).contribution
    for (const r of base) {
      for (const step of [-0.005, 0.005]) {
        const moved = Math.min(Math.max(prices[r.sku_code] + step, -0.05), 0.05)
        expect(contribution({ ...prices, [r.sku_code]: moved }).contribution).toBeLessThanOrEqual(best + 60) // prices are rounded to 0.1%
      }
    }
  })

  it('keep the sales floor, and say when it cannot be reached', () => {
    const today = base.reduce((t, r) => t + r.net_sales, 0)
    const free = contribution(optimise(base, elastic, DEFAULTS, 0.05, 0).prices)
    const floor = free.net_sales / today + 0.004
    const held = optimise(base, elastic, DEFAULTS, 0.05, floor)
    expect(held.reached).toBe(true)
    expect(contribution(held.prices).net_sales).toBeGreaterThanOrEqual(floor * today - 1)
    expect(contribution(held.prices).contribution).toBeLessThanOrEqual(free.contribution)
    expect(optimise(base, elastic, DEFAULTS, 0.05, 1.5).reached).toBe(false)
  })

  it('never raise a product that is already far above other brands', () => {
    const capped = new Set(base.filter((r) => r.family === 'Residential Wraps').map((r) => r.sku_code))
    const { prices } = optimise(base, elastic, DEFAULTS, 0.05, 0, capped)
    for (const code of capped) expect(prices[code]).toBeLessThanOrEqual(0)
  })
})

describe('rebate program', () => {
  const partners = fixture.pricing.partners as Partner[]
  const tiers = fixture.pricing.tiers as Tier[]
  it.each(fixture.pricing.programs)('equals Python for $rules', ({ rules, result }) => {
    const x = rebateProgram(partners, tiers, { ...REBATE_RULES, ...rules })
    near(x.cost, result.cost, 'cost')
    near(x.sales, result.sales, 'sales')
    near(x.rate, result.rate, 'rate')
    x.tiers.forEach((t, i) => {
      expect([t.tier, t.partners]).toEqual([result.tiers[i].tier, result.tiers[i].partners])
      near(t.cost, result.tiers[i].cost, t.tier)
    })
  })
})

describe('EcoShield business case', () => {
  const inputs = fixture.ecoshield.inputs as unknown as Inputs
  const facts = fixture.ecoshield.facts as Facts
  it.each(fixture.ecoshield.cases as unknown as { changes: Partial<Record<AssumptionName, number>>; result: Case }[])(
    'equals Python for $changes',
    ({ changes, result }) => {
      const x = evaluate(inputs, facts, changes)
      const { years, ...totals } = result
      for (const [k, v] of Object.entries(totals)) near(x[k as keyof typeof totals], v as number | null, k)
      years.forEach((y, i) => {
        for (const [k, v] of Object.entries(y)) near(x.years[i][k as keyof typeof y], v, `${y.year} ${k}`)
      })
    },
  )

  it('solves net present value and internal rate of return by hand', () => {
    expect(npv(0.1, [-100, 110])).toBeCloseTo(0, 10)
    expect(irr([-100, 60, 60])).toBeCloseTo(0.13066, 5)
    expect(irr([100, 10])).toBeNull()
  })
})

it('compares with the contribution that was booked', () => {
  expect(now).toBeGreaterThan(60_000_000)
})
