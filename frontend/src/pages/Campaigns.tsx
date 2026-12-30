import { useMemo, useState } from 'react'
import { BarList, Scatter, type Dots } from '../components/charts'
import { Table, type Column } from '../components/Table'
import { Badge, Card, Kpi, Ready, Slider, type Tone } from '../components/ui'
import { useFixed } from '../lib/filters'
import { listing, month, number, pct, usd } from '../lib/format'
import type { Campaign, CampaignType } from '../lib/types'

const VERDICT: Record<string, Tone> = {
  Repeat: 'good',
  'Promising, test again': 'brand',
  'Unproven, test again': 'warn',
  'Stop or redesign': 'bad',
}
const COLUMNS: Column<Campaign>[] = [
  { key: 'campaign_name', label: 'Campaign', width: 210, wrap: true },
  { key: 'campaign_type', label: 'Type', width: 110, wrap: true },
  { key: 'start_month', label: 'Start', format: 'month' },
  { key: 'actual_spend_usd', label: 'Spend', format: 'usd' },
  {
    key: 'budget_gap',
    label: 'Against budget',
    delta: 'pct',
    goodWhen: 'down',
    value: (c) => c.actual_spend_usd / c.budget_usd - 1,
  },
  { key: 'uplift', label: 'Extra orders', format: 'change' },
  { key: 'incremental_sales', label: 'Extra net sales', format: 'usd' },
  { key: 'incremental_profit', label: 'Extra contribution', format: 'usd' },
  { key: 'profit_low', label: 'Likely low', format: 'usd' },
  { key: 'profit_high', label: 'Likely high', format: 'usd' },
  { key: 'roi', label: 'Return on spend', format: 'change' },
  { key: 'leads', label: 'Leads', format: 'num' },
  { key: 'verdict', label: 'Decision', render: (c) => <Badge tone={VERDICT[c.verdict]}>{c.verdict}</Badge> },
]

function View({ campaigns, types }: { campaigns: Campaign[]; types: CampaignType[] }) {
  const [moved, setMoved] = useState(0.5)
  const [type, setType] = useState<string | null>(null)
  const spend = types.reduce((t, x) => t + x.spend, 0),
    gain = types.reduce((t, x) => t + x.incremental_profit, 0),
    leads = types.reduce((t, x) => t + x.leads, 0)
  const good = types.filter((t) => t.roi > 0),
    bad = types.filter((t) => t.roi < 0)
  const rate = (list: CampaignType[]) =>
    list.reduce((t, x) => t + x.incremental_profit, 0) / list.reduce((t, x) => t + x.spend, 0)
  const starts = campaigns.map((c) => c.start_month).sort()
  const amount = bad.reduce((t, x) => t + x.spend, 0) * moved
  const groups = useMemo<Dots[]>(() => {
    const point = (c: Campaign) => ({ x: c.spend, y: c.incremental_profit, label: c.campaign_name, id: c.campaign_id })
    return [
      { name: 'Paid back', color: 's1', points: campaigns.filter((c) => c.incremental_profit >= c.spend).map(point) },
      {
        name: 'Did not pay back',
        color: 's5',
        points: campaigns.filter((c) => c.incremental_profit < c.spend).map(point),
      },
    ]
  }, [campaigns])
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          label="Spend, all campaigns"
          value={spend}
          format="usd"
          note={`${number(campaigns.length)} campaigns since ${starts[0].slice(0, 4)}`}
        />
        <Kpi label="Extra contribution" value={gain} format="usd" note="Measured against comparable regions" />
        <Kpi
          label="Return on spend"
          value={(gain - spend) / spend}
          format="change"
          note="Extra contribution minus spend, divided by spend"
        />
        <Kpi label="Cost per lead" value={spend / leads} format="usd2" note={`${number(leads)} leads`} />
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <BarList
          title="Return on spend by campaign type"
          sub="0% means the campaign earned back exactly what it cost. Select a bar to filter the list below."
          rows={types}
          name="campaign_type"
          value="roi"
          format="change"
          diverging
          onSelect={(t) => setType(type === t.campaign_type ? null : t.campaign_type)}
          extra={[
            { key: 'campaigns', label: 'Campaigns', format: 'num' },
            { key: 'spend', label: 'Spend', format: 'usd' },
            { key: 'incremental_profit', label: 'Extra contribution', format: 'usd' },
            { key: 'cost_per_lead', label: 'Cost per lead', format: 'usd' },
          ]}
          height={260}
        />
        <Scatter
          title="Spend and extra contribution of each campaign"
          sub="Contribution in dollars, before the cost of the campaign."
          groups={groups}
          xFormat="usd"
          yFormat="usd"
          xName="Spend"
          yName="Extra contribution"
          height={300}
        />
      </div>
      <div className="grid gap-5 xl:grid-cols-5">
        {good.length > 0 && bad.length > 0 && (
          <Card
            className="xl:col-span-2"
            title="Move budget to what works"
            sub={`From ${listing(bad.map((t) => t.campaign_type.toLowerCase()))}, to ${listing(good.map((t) => t.campaign_type.toLowerCase()))}.`}
          >
            <Slider
              label="Share of the weak budget moved"
              value={moved}
              min={0}
              max={1}
              step={0.05}
              format={(v) => pct(v, 0)}
              onChange={setMoved}
            />
            <p className="mt-4 text-[26px] font-semibold tracking-tight">
              {usd(amount * (rate(good) - rate(bad)), true)}
            </p>
            <p className="text-ink2">
              more contribution from the campaigns of {month(starts[0])} to {month(starts.at(-1)!)}, by moving{' '}
              {usd(amount)}.
            </p>
            <p className="mt-3 text-[12.5px] text-ink3">
              This assumes that extra money earns the same return as before. In practice the return falls when a tactic
              is scaled up, so move the budget in steps and measure again.
            </p>
          </Card>
        )}
        <Card className="xl:col-span-3" title="How the effect is measured">
          <p className="mb-4 text-ink2">
            Each campaign ran in one region for one product family. Its orders are compared with the same family in the
            other regions in the same months, after removing the usual season and the yearly trend of each region. A
            single campaign gives a noisy result, so results are pulled toward the average of their type. The likely
            range shows what is left of the uncertainty.
          </p>
          <Table
            name="Campaign types"
            rows={types}
            id={(t) => t.campaign_type}
            sort="roi"
            csv={false}
            columns={[
              { key: 'campaign_type', label: 'Type', width: 180 },
              { key: 'campaigns', label: 'Campaigns', format: 'num' },
              { key: 'uplift', label: 'Extra orders', format: 'change' },
              { key: 'spend', label: 'Spend', format: 'usd' },
              { key: 'incremental_profit', label: 'Extra contribution', format: 'usd' },
              { key: 'roi', label: 'Return', format: 'change' },
            ]}
          />
        </Card>
      </div>
      <Card
        title={type ? `Campaigns: ${type}` : 'All campaigns'}
        right={
          type && (
            <button type="button" className="btn" onClick={() => setType(null)}>
              Show all types
            </button>
          )
        }
      >
        <Table
          name="Campaigns"
          columns={COLUMNS}
          rows={type ? campaigns.filter((c) => c.campaign_type === type) : campaigns}
          id={(c) => c.campaign_id}
          sort="start_month"
          search={['campaign_name', 'campaign_type', 'family', 'region', 'verdict']}
        />
      </Card>
    </>
  )
}

export default function CampaignsPage() {
  const query = useFixed<{ campaigns: Campaign[]; types: CampaignType[] }>('marketing')
  return (
    <Ready query={query} height={640}>
      {(d) => <View {...d} />}
    </Ready>
  )
}
