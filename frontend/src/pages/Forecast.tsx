import { useMemo, useState } from 'react'
import { BarList, TrendChart, type Series } from '../components/charts'
import { Table } from '../components/Table'
import { Badge, Card, Kpi, Ready, Segmented, Select } from '../components/ui'
import { useFixed } from '../lib/filters'
import { month, number, pct, plural, usd } from '../lib/format'
import type { Forecast, StockRow } from '../lib/types'
import { STOCK } from './Products'

const TOTAL = 'Total'
const FEATURES: Record<string, string> = {
  nonresidential_spending_trend: 'Nonresidential spending, trend',
  month_cos: 'Season, winter and summer',
  month_sin: 'Season, spring and fall',
  yearly_growth: 'Own growth in the last year',
  resin_price_trend: 'Plastic resin price, trend',
  two_years_shape: 'Same month two years earlier',
  last_year_shape: 'Same month one year earlier',
  momentum: 'Own sales in the last months',
  mortgage_rate: 'Mortgage rate',
  single_family_starts_trend: 'Single-family starts, trend',
  horizon: 'Months ahead',
  mortgage_rate_change: 'Mortgage rate, change',
  permits_trend: 'Building permits, trend',
}
const MODEL: Record<string, string> = {
  'Seasonal naive': 'Same month last year',
  SARIMA: 'Seasonal time series model',
  Prophet: 'Trend and yearly season',
  XGBoost: 'Decision trees with public indicators',
  Average: 'Mean of SARIMA, Prophet and XGBoost',
  'XGBoost without indicators': 'Shows what the public indicators add',
}

function View({ d }: { d: Forecast }) {
  const [family, setFamily] = useState(TOTAL)
  const [model, setModel] = useState(d.meta.champion)
  const [status, setStatus] = useState('Stock-out risk')
  const families = useMemo(
    () =>
      [...new Set(d.forecast.map((f) => f.family))].sort((a, b) =>
        a === TOTAL ? -1 : b === TOTAL ? 1 : a.localeCompare(b),
      ),
    [d],
  )
  const models = useMemo(() => [...new Set(d.forecast.map((f) => f.model))], [d])
  const future = useMemo(
    () => d.forecast.filter((f) => f.split === 'future' && f.model === model && f.family === family),
    [d, model, family],
  )
  const test = useMemo(
    () => d.forecast.filter((f) => f.split === 'test' && f.model === model && f.family === family),
    [d, model, family],
  )
  const past = useMemo(() => d.history.filter((h) => h.family === family), [d, family])
  const main = useMemo(() => {
    const recent = past.slice(-36),
      n = recent.length
    const pad = Array<null>(n - 1).fill(null),
      last = recent[n - 1].units
    const x = [...recent.map((h) => h.month), ...future.map((f) => f.month)]
    const series: Series[] = [
      { name: 'Sold', data: [...recent.map((h) => h.units), ...future.map(() => null)], color: 's2' },
      { name: 'Forecast', data: [...pad, last, ...future.map((f) => f.forecast)], color: 's1' },
    ]
    const range = (k: 'lo80' | 'hi80' | 'lo95' | 'hi95') => [...pad, last, ...future.map((f) => f[k])]
    return {
      x,
      series,
      band: {
        name: '80% range',
        low: range('lo80'),
        high: range('hi80'),
        light: { name: '95% range', low: range('lo95'), high: range('hi95') },
      },
    }
  }, [past, future])
  const check = useMemo(
    () => ({
      x: test.map((f) => f.month),
      series: [
        { name: 'Sold', data: test.map((f) => f.actual), type: 'bar' as const, color: 's2' as const },
        { name: 'Forecast', data: test.map((f) => f.forecast), color: 's1' as const },
      ],
    }),
    [test],
  )
  const group = family === TOTAL ? 'All families' : family
  const scores = useMemo(() => {
    const pick = (split: string) =>
      new Map(d.scores.filter((s) => s.split === split && s.family === group).map((s) => [s.model, s]))
    const v = pick('validation'),
      t = pick('test')
    return [...t.keys()].map((m) => ({
      model: m,
      text: MODEL[m] ?? '',
      validation: v.get(m)?.wape ?? null,
      wape: t.get(m)!.wape,
      mae: t.get(m)!.mae,
      rmse: t.get(m)!.rmse,
      bias: t.get(m)!.bias,
    }))
  }, [d, group])
  const sum = future.reduce((t, f) => t + f.forecast, 0)
  const before = past.slice(-12).reduce((t, h) => t + h.units, 0)
  const peak = future.reduce((a, b) => (b.forecast > a.forecast ? b : a))
  const own = scores.find((s) => s.model === model)
  const byStatus = (s: string) => d.inventory.filter((r) => r.status === s && (family === TOTAL || r.family === family))
  const stock = status === 'All' ? d.inventory.filter((r) => family === TOTAL || r.family === family) : byStatus(status)
  const over = byStatus('Overstock'),
    risk = byStatus('Stock-out risk')
  const error = d.meta.validation_wape,
    inside = d.meta.test_coverage['80']
  const importance = useMemo(
    () =>
      d.importance
        .filter((f) => FEATURES[f.feature])
        .slice(0, 10)
        .map((f) => ({ name: FEATURES[f.feature], value: Math.expm1(f.importance) })),
    [d],
  )
  return (
    <>
      <div className="flex flex-wrap gap-3 rounded-xl border bg-soft px-4 py-3">
        <Select
          label="Product family"
          value={family}
          onChange={setFamily}
          options={families.map((f) => ({ value: f, label: f === TOTAL ? 'All product families' : f }))}
        />
        <Select
          label="Model"
          value={model}
          onChange={setModel}
          options={models.map((m) => ({ value: m, label: m === d.meta.champion ? `${m} (chosen)` : m }))}
        />
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          label="Expected units, next 12 months"
          value={sum}
          format="num"
          note={`${pct(sum / before - 1, 1, true)} vs. the last 12 months`}
        />
        <Kpi
          label="Strongest month"
          value={peak.forecast}
          format="num"
          note={`${month(peak.month)}, likely ${number(peak.lo80)} to ${number(peak.hi80)}`}
        />
        <Kpi
          label="Average error in the test year"
          value={own?.wape}
          format="pct"
          note={
            family === TOTAL
              ? `By family and month; ${pct(d.meta.test_wape_total)} on the total`
              : 'Share of units sold'
          }
          help={`WAPE: sum of absolute errors divided by the units sold, ${month(d.meta.test_months[0])} to ${month(d.meta.test_months[1])}`}
        />
        <Kpi
          label="Bias in the test year"
          value={own?.bias}
          format="change"
          note={(own?.bias ?? 0) > 0 ? 'Forecasts were slightly too high' : 'Forecasts were slightly too low'}
        />
      </div>
      <TrendChart
        title="Units per month"
        sub={`${family === TOTAL ? 'All product families' : family}: last 36 months and the next 12.`}
        x={main.x}
        series={main.series}
        band={main.band}
        format="num"
        height={340}
        zero
      />
      <div className="grid gap-5 xl:grid-cols-2">
        <TrendChart
          title="Test year: forecast against sales"
          sub="These 12 months were never used to build or choose a model."
          x={check.x}
          series={check.series}
          format="num"
          height={290}
        />
        <Card
          title="Model comparison"
          sub={`${group === 'All families' ? 'Average over all families' : group}. The model was chosen by validation error only.`}
        >
          <Table
            name="Model comparison"
            rows={scores}
            id={(r) => r.model}
            sort="validation"
            ascending
            csv={false}
            columns={[
              {
                key: 'model',
                label: 'Model',
                width: 190,
                render: (r) => (
                  <span>
                    {r.model}{' '}
                    {r.model === d.meta.champion && (
                      <Badge tone="good" icon>
                        Chosen
                      </Badge>
                    )}
                    <span className="block text-[12px] font-normal text-ink3">{r.text}</span>
                  </span>
                ),
              },
              { key: 'validation', label: 'Validation WAPE', format: 'pct' },
              { key: 'wape', label: 'Test WAPE', format: 'pct' },
              { key: 'mae', label: 'MAE', format: 'num' },
              { key: 'rmse', label: 'RMSE', format: 'num' },
              { key: 'bias', label: 'Bias', format: 'change' },
            ]}
          />
        </Card>
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <BarList
          title="What moves the XGBoost forecast"
          sub="How far each input moves the forecast up or down on average (TreeSHAP). Product family effects are left out."
          rows={importance}
          name="name"
          value="value"
          format="pct"
        />
        <Card title="What this means">
          <ul className="list-disc space-y-2.5 pl-4">
            <li>
              Expect {number(sum)} units in the next 12 months. The strongest month is {month(peak.month)}, so material
              and shifts for the peak should be booked about three months earlier.
            </li>
            {d.meta.champion === 'Seasonal naive' ? (
              <li>
                No model beat the simple rule “same month last year” in validation ({pct(error['Seasonal naive'])}{' '}
                error), so the forecast uses this rule.
              </li>
            ) : (
              <li>
                The simple rule “same month last year” is hard to beat: {pct(error['Seasonal naive'])} error in
                validation against {pct(error[d.meta.champion])} for the chosen model.
              </li>
            )}
            <li>
              {error.XGBoost < error['XGBoost without indicators']
                ? 'Public construction indicators help'
                : 'Public construction indicators do not help here'}
              : XGBoost has an error of {pct(error.XGBoost)} with them and {pct(error['XGBoost without indicators'])}{' '}
              without them in validation.
            </li>
            <li>
              In the test year, {pct(d.meta.test_coverage['80'], 0)} of sales fell inside the 80% range and{' '}
              {pct(d.meta.test_coverage['95'], 0)} inside the 95% range,{' '}
              {inside >= 0.75
                ? 'so the ranges can be used for safety stock'
                : 'so the ranges were too narrow: add a reserve to the safety stock'}
              .
            </li>
            <li>
              The forecasts were {pct(Math.abs(d.meta.test_bias))} too {d.meta.test_bias > 0 ? 'high' : 'low'} on
              average.{' '}
              {d.meta.test_bias > 0 ? 'A high forecast ends in overstock' : 'A low forecast ends in stock-outs'}, so
              check it every month.
            </li>
          </ul>
          <p className="mt-4 text-[12.5px] text-ink3">
            Validation: five starting points between {month(d.meta.validation_origins[0])} and{' '}
            {month(d.meta.validation_origins.at(-1)!)}, each predicting 12 months. Every indicator is used only from the
            month in which it was published. The indicator files hold today’s revised values, not the first releases.
          </p>
        </Card>
      </div>
      <Card
        title="Inventory recommendations"
        sub={`${plural(risk.length, 'position')} could run out before the next delivery. ${usd(over.reduce((t, r) => t + r.stock_value, 0))} is tied up in ${plural(over.length, 'overstocked position')}.`}
        right={
          <Segmented
            label="Stock status"
            value={status}
            onChange={setStatus}
            options={['Stock-out risk', 'Order now', 'Overstock', 'Healthy', 'All'].map((s) => ({ id: s, label: s }))}
          />
        }
      >
        <Table<StockRow>
          name="Inventory recommendations"
          rows={stock}
          id={(r) => `${r.dc}${r.sku_id}`}
          sort={status === 'Overstock' ? 'stock_value' : 'order_units'}
          search={['product_name', 'location', 'family', 'sku_code']}
          empty="No position with this status"
          columns={[
            { key: 'product_name', label: 'Product', width: 220 },
            { key: 'location', label: 'Distribution center' },
            {
              key: 'status',
              label: 'Status',
              render: (r) => (
                <Badge tone={STOCK[r.status]} icon>
                  {r.status}
                </Badge>
              ),
            },
            { key: 'closing_units', label: 'Units in stock', format: 'num' },
            { key: 'monthly_forecast', label: 'Forecast per month', format: 'num' },
            { key: 'days_of_supply', label: 'Days of supply', format: 'num' },
            { key: 'lead_time_days', label: 'Lead time (days)', format: 'num' },
            {
              key: 'order_units',
              label: 'Order proposal',
              format: 'num',
              help: 'Forecast for the lead time plus one month, plus safety stock, minus stock',
            },
            { key: 'stock_value', label: 'Stock value', format: 'usd' },
          ]}
        />
      </Card>
    </>
  )
}

export default function ForecastPage() {
  const query = useFixed<Forecast>('forecast')
  return (
    <Ready query={query} height={640}>
      {(d) => <View d={d} />}
    </Ready>
  )
}
