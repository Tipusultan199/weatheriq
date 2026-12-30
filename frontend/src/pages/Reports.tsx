import { useQuery } from '@tanstack/react-query'
import { Download, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useExport } from '../components/Layout'
import { Table } from '../components/Table'
import { Badge, Card, ErrorBox, Kpi, Out, Ready, type Tone } from '../components/ui'
import { DEMO, download, get } from '../lib/api'
import { useFixed } from '../lib/filters'
import { date, fmt, localDay, number, pct, usd } from '../lib/format'
import type { Status } from '../lib/types'

const KIND: Record<string, Tone> = { Real: 'good', Estimated: 'warn', Synthetic: 'brand' }
const TEXT: Record<string, string> = {
  excel:
    'Key figures, monthly sales, profit bridge, price waterfall, products, customers and actions, with live formulas and charts.',
  powerpoint:
    'Eight slides for a management meeting: results, reasons, opportunities, forecast and next steps, with editable charts.',
  pdf: 'Three pages to read or print: results, reasons and the recommended actions.',
}
const FILES: Record<string, string> = {
  'weatheriq_executive_report.xlsx': 'Executive report of the last 12 months with live formulas',
  'weatheriq_executive_report.pptx': 'Executive report of the last 12 months, eight slides',
  'weatheriq_executive_report.pdf': 'Executive report of the last 12 months, three pages',
  'weatheriq_financial_model.xlsx': 'Five-year EcoShield model with scenarios, sensitivity and live formulas',
  'pricing_and_rebate_simulator.xlsx': 'Price, cost, discount and rebate simulator with PivotTables',
  'launch_tracker.xlsx': 'Launch plan with roadmap, gates, responsibilities, risks and budget; delays move the dates',
  'weatheriq_executive_presentation.pptx':
    'Leadership presentation: results, prices, markets, forecast and the EcoShield decision, 15 slides',
  'market_research_report.pdf': 'Demand, costs, states, competing products and shelf prices from public data, 9 pages',
  'ecoshield_business_case.pdf':
    'Business case for the new product, from the market to the investment decision, 12 pages',
}

function Files() {
  const files = useQuery({
    queryKey: ['deliverables'],
    queryFn: () =>
      DEMO
        ? fetch('./files/index.json').then((r) => r.json() as Promise<{ name: string; size: number }[]>)
        : get<{ name: string; size: number }[]>('deliverables'),
  })
  const [error, setError] = useState<unknown>(null)
  const rows = (files.data ?? []).map((f) => ({ ...f, text: FILES[f.name] ?? '' }))
  return (
    <Card title="Finished documents" sub="Built by the pipeline from the full data set, independent of the filters.">
      {error ? (
        <div className="mb-3">
          <ErrorBox error={error} />
        </div>
      ) : null}
      <Table
        name="Finished documents"
        rows={rows}
        id={(f) => f.name}
        csv={false}
        empty={files.isPending ? 'Loading' : 'No documents yet. Run: python -m weatheriq exports'}
        columns={[
          { key: 'name', label: 'File', width: 260 },
          { key: 'text', label: 'Content', wrap: true, width: 320 },
          {
            key: 'size',
            label: 'Size',
            render: (f) => (f.size > 1e6 ? `${(f.size / 1e6).toFixed(1)} MB` : `${Math.ceil(f.size / 1000)} KB`),
            format: 'num',
          },
          {
            key: 'get',
            label: '',
            value: () => '',
            render: (f) => (
              <button
                type="button"
                className="btn py-1"
                aria-label={`Download ${f.name}`}
                onClick={() => {
                  setError(null)
                  download(DEMO ? `./files/${f.name}` : `deliverables/${f.name}`).catch(setError)
                }}
              >
                <Download size={13} aria-hidden />
                Download
              </button>
            ),
          },
        ]}
      />
    </Card>
  )
}

export default function ReportsPage() {
  const query = useFixed<Status>('status')
  const { busy, error, run, kinds } = useExport()
  return (
    <div className="space-y-5">
      <Card
        title="Executive report"
        sub={DEMO ? 'Recorded for the last 12 months, without filters.' : 'Follows the filters at the top of the page.'}
      >
        {error ? (
          <div className="mb-4">
            <ErrorBox error={error} />
          </div>
        ) : null}
        <div className="grid gap-4 md:grid-cols-3">
          {kinds.map((k) => (
            <div key={k.id} className="flex flex-col rounded-xl border p-4">
              <div className="flex items-center gap-2 font-semibold">
                <k.icon size={18} className="text-brand" aria-hidden />
                {k.label}
              </div>
              <p className="mt-1.5 flex-1 text-ink2">{TEXT[k.id]}</p>
              <button
                type="button"
                className="btn-main mt-3"
                disabled={Boolean(busy)}
                onClick={() => run(k.id)}
                data-export={k.id}
              >
                {busy === k.id ? (
                  <Loader2 size={14} className="animate-spin" aria-hidden />
                ) : (
                  <Download size={14} aria-hidden />
                )}
                {busy === k.id ? 'Creating' : 'Download'}
              </button>
            </div>
          ))}
        </div>
      </Card>
      <Files />
      <Ready query={query}>
        {(d) => {
          const passed = d.checks.filter((c) => c.passed).length
          const real = d.sources.filter((s) => s.kind === 'Real')
          return (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Kpi
                  label="Data checks passed"
                  value={passed}
                  format="num"
                  note={`of ${d.checks.length}, last run ${date(localDay(new Date(d.checks[0].checked_at)))}`}
                />
                <Kpi label="Unusual movements" value={d.anomalies.length} format="num" note="In the last 24 months" />
                <Kpi
                  label="Public data sets"
                  value={real.length}
                  format="num"
                  note={`${number(real.reduce((t, s) => t + s.rows_loaded, 0))} rows, last read ${date(real[0].retrieved ?? '')}`}
                />
                <Kpi
                  label="Synthetic data sets"
                  value={d.sources.filter((s) => s.kind === 'Synthetic').length}
                  format="num"
                  note={`${number(d.sources.filter((s) => s.kind === 'Synthetic').reduce((t, s) => t + s.rows_loaded, 0))} rows, built from a fixed seed`}
                />
              </div>
              <Card
                title="Unusual movements"
                sub="Months in which a cost, discount or return rate was far from its usual level, largest effect first."
              >
                <Table
                  name="Unusual movements"
                  rows={d.anomalies}
                  id={(a) => a.anomaly_id}
                  sort="impact_usd"
                  search={['item', 'area', 'message']}
                  page={8}
                  columns={[
                    { key: 'month', label: 'Month', format: 'month' },
                    { key: 'area', label: 'Area' },
                    { key: 'message', label: 'What happened', wrap: true, width: 420 },
                    { key: 'value', label: 'Value', format: 'pct' },
                    { key: 'usual', label: 'Usual', format: 'pct' },
                    { key: 'impact_usd', label: 'Effect', format: 'usd' },
                  ]}
                />
              </Card>
              <Card
                title="Monthly automation"
                sub="One scheduled workflow refreshes the public data, repeats all checks and builds the report. Nothing is published when a check fails."
              >
                <ol className="grid gap-3 md:grid-cols-5">
                  {[
                    [
                      'Collect',
                      'Permits, starts, prices and rates from public sources; the saved copy is kept if a source is down',
                      'ingest',
                    ],
                    [
                      'Build',
                      'Synthetic orders and customers from the fixed seed, then load PostgreSQL',
                      'generate load',
                    ],
                    ['Analyze', 'Elasticity, price actions, market scores, unusual movements', 'analyze'],
                    ['Check', `${d.checks.length} checks on totals, joins and formulas`, 'analyze'],
                    ['Report', 'Excel, PowerPoint and PDF for managers', 'exports'],
                  ].map(([t, x, c], i) => (
                    <li key={t} className="rounded-lg bg-soft p-3.5">
                      <div className="font-semibold">
                        {i + 1}. {t}
                      </div>
                      <p className="mt-1 text-[13px] text-ink2">{x}</p>
                      <code className="mt-2 block text-[11.5px] text-ink3">python -m weatheriq {c}</code>
                    </li>
                  ))}
                </ol>
              </Card>
              <Card
                title="Data sources"
                sub="Real: read from a public source. Synthetic: generated for this project. No confidential or internal data is used."
              >
                <Table
                  name="Data sources"
                  rows={d.sources}
                  id={(s) => s.dataset}
                  page={14}
                  columns={[
                    {
                      key: 'dataset',
                      label: 'Data',
                      width: 230,
                      render: (s) => (s.url.startsWith('http') ? <Out href={s.url}>{s.dataset}</Out> : s.dataset),
                    },
                    { key: 'kind', label: 'Kind', render: (s) => <Badge tone={KIND[s.kind]}>{s.kind}</Badge> },
                    { key: 'provider', label: 'Provider', wrap: true },
                    { key: 'rows_loaded', label: 'Rows', format: 'num' },
                    {
                      key: 'last_period',
                      label: 'Latest period',
                      render: (s) => fmt(s.last_period, /^\d{4}-\d{2}-/.test(s.last_period ?? '') ? 'month' : 'text'),
                    },
                    { key: 'retrieved', label: 'Read on', format: 'date' },
                    { key: 'used_for', label: 'Used for', wrap: true, width: 260 },
                  ]}
                />
              </Card>
              <Card title="Data checks" sub={`${pct(passed / d.checks.length, 0)} passed.`}>
                <Table
                  name="Data checks"
                  rows={d.checks}
                  id={(c) => c.check_id}
                  page={20}
                  columns={[
                    { key: 'area', label: 'Area' },
                    { key: 'check_name', label: 'Check', wrap: true, width: 330 },
                    {
                      key: 'passed',
                      label: 'Result',
                      value: (c) => (c.passed ? 'Passed' : 'Failed'),
                      render: (c) => (
                        <Badge tone={c.passed ? 'good' : 'bad'} icon>
                          {c.passed ? 'Passed' : 'Failed'}
                        </Badge>
                      ),
                    },
                    { key: 'detail', label: 'Detail', wrap: true, width: 360 },
                  ]}
                />
              </Card>
              <p className="text-[12.5px] text-ink3">
                Total effect of the unusual movements: {usd(d.anomalies.reduce((t, a) => t + a.impact_usd, 0))}.
              </p>
            </>
          )
        }}
      </Ready>
    </div>
  )
}
