import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, ChevronDown, Database, Send, ShieldCheck, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { BarList, TrendChart, Waterfall } from '../components/charts'
import { Table } from '../components/Table'
import { Badge, Card, cx, ErrorBox, Tabs } from '../components/ui'
import { get, post } from '../lib/api'
import { useFilters, useMeta } from '../lib/filters'
import { usd, type Format } from '../lib/format'
import type { Answer, AnswerChart, AssistantReply, Row } from '../lib/types'
import { pagePath, pageTitle } from '../pages'

const format = (f: string) => (f === 'int' ? 'num' : f) as Format

function AnswerFigure({ chart, title }: { chart: AnswerChart; title: string }) {
  const view = useMemo(() => {
    if (chart.kind === 'waterfall') {
      const steps = [
        { label: chart.start.name, value: chart.start.value, kind: 'total' as const },
        ...chart.steps.map((s) => ({ label: s.name, value: s.value, kind: 'step' as const })),
        { label: chart.end.name, value: chart.end.value, kind: 'total' as const },
      ]
      let run = chart.start.value,
        least = Math.min(run, chart.end.value),
        most = Math.max(run, chart.end.value)
      for (const s of chart.steps) {
        run += s.value
        least = Math.min(least, run)
        most = Math.max(most, run)
      }
      const unit = 10 ** Math.floor(Math.log10(Math.abs(most) || 1)) / 10
      return {
        kind: 'waterfall' as const,
        steps,
        from: Math.max(Math.floor((least - (most - least) * 0.5) / unit) * unit, 0),
      }
    }
    if (chart.kind === 'line')
      return {
        kind: 'line' as const,
        series: chart.series.map((s, i) => ({
          name: s.name,
          data: s.data,
          color: (i ? 'muted' : 's1') as 'muted' | 's1',
        })),
      }
    const rows = chart.categories
      .map((name, i) => ({ name, value: chart.series[0].data[i] }))
      .sort((a, b) => Math.abs(b.value ?? 0) - Math.abs(a.value ?? 0))
    return { kind: 'bar' as const, rows, two: rows.some((r) => (r.value ?? 0) < 0) }
  }, [chart])
  if (view.kind === 'waterfall')
    return (
      <Waterfall
        bare
        list
        title={title}
        sub={view.from ? `The axis starts at ${usd(view.from)}.` : undefined}
        steps={view.steps}
        format={format(chart.format)}
        from={view.from}
        height={280}
      />
    )
  if (view.kind === 'line' && chart.kind !== 'waterfall')
    return (
      <TrendChart
        bare
        title={title}
        months={false}
        x={chart.categories}
        series={view.series}
        format={format(chart.format)}
        height={260}
      />
    )
  if (view.kind === 'bar' && chart.kind !== 'waterfall')
    return (
      <BarList
        bare
        title={chart.series[0].name}
        rows={view.rows}
        name="name"
        value="value"
        format={format(chart.format)}
        diverging={view.two}
      />
    )
  return null
}

function AnswerCard({ reply }: { reply: AssistantReply }) {
  const { search } = useLocation()
  const [sql, setSql] = useState(false)
  if (!reply.answered || !reply.answer)
    return (
      <Card>
        <p className="max-w-3xl" data-answer="refused">
          {reply.message}
        </p>
      </Card>
    )
  const a: Answer = reply.answer
  return (
    <Card>
      <div data-answer="ok">
        <div className="flex flex-wrap items-center gap-2 text-[12.5px] text-ink2">
          <Badge tone="good" icon>
            Numbers from the database
          </Badge>
          <span>{a.scope}</span>
          {reply.mode === 'model' && <Badge tone="brand">Worded by {reply.model}</Badge>}
        </div>
        <p className="mt-3 max-w-4xl text-[16.5px] font-semibold leading-snug" data-headline>
          {a.headline || a.title}
        </p>
        {a.narrative && <p className="mt-2 max-w-4xl whitespace-pre-line leading-relaxed">{a.narrative}</p>}
        <div className="mt-3 grid gap-x-8 gap-y-4 lg:grid-cols-2">
          {a.points.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">Why</h3>
              <ul className="list-disc space-y-1.5 pl-4">
                {a.points.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          )}
          {a.actions.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">What to do</h3>
              <ul className="list-disc space-y-1.5 pl-4">
                {a.actions.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
        {a.chart && (
          <div className="mt-5">
            <AnswerFigure chart={a.chart} title={a.title} />
          </div>
        )}
        {a.table && a.table.rows.length > 0 && (
          <div className="mt-5">
            <Table<Row>
              name={a.title}
              rows={a.table.rows}
              id={(r) => a.table!.rows.indexOf(r)}
              page={12}
              columns={a.table.columns.map((c) => ({
                key: c.key,
                label: c.label,
                format: format(c.format),
                wrap: c.format === 'text',
              }))}
            />
          </div>
        )}
        {a.note && <p className="mt-3 text-[12.5px] text-ink3">{a.note}</p>}
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t pt-3 text-[13px]">
          <button type="button" className="btn py-1" aria-expanded={sql} onClick={() => setSql(!sql)}>
            <Database size={14} aria-hidden />
            How this was calculated
            <ChevronDown size={14} className={cx('transition-transform', sql && 'rotate-180')} aria-hidden />
          </button>
          {a.page && (
            <Link className="link inline-flex items-center gap-1" to={{ pathname: pagePath(a.page), search }}>
              Open {pageTitle(a.page)}
              <ArrowRight size={13} aria-hidden />
            </Link>
          )}
        </div>
        {sql && (
          <div className="mt-3 space-y-3">
            {(reply.evidence ?? []).map((e) => (
              <div key={e.name}>
                <div className="mb-1 text-[12.5px] font-medium">{e.name}</div>
                <pre className="max-h-72 overflow-auto rounded-lg bg-soft p-3 text-[12px] leading-relaxed">{e.sql}</pre>
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  )
}

function Chat() {
  const { params, period, active } = useFilters()
  const [text, setText] = useState('')
  const [log, setLog] = useState<AssistantReply[]>([])
  const end = useRef<HTMLDivElement>(null)
  const start = useQuery({
    queryKey: ['assistant'],
    queryFn: () => get<{ suggestions: string[]; mode: string }>('assistant'),
  })
  const ask = useMutation({
    mutationFn: (question: string) =>
      post<AssistantReply>('assistant', { question, ...(period !== 'last_12' || active.length ? params : {}) }),
    onSuccess: (r) => {
      setLog((l) => [...l, r])
      setText('')
    },
  })
  useEffect(() => {
    if (log.length) end.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [log])
  const send = (q: string) => {
    if (q.trim().length > 1 && !ask.isPending) ask.mutate(q.trim())
  }
  const asked = new Set(log.map((l) => l.question))
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
      <div className="min-w-0 space-y-4">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            send(text)
          }}
        >
          <input
            className="field h-11 min-w-0 flex-1 text-[15px]"
            aria-label="Your question"
            placeholder="Ask about profit, prices, customers, states, demand or stock"
            value={text}
            maxLength={500}
            onChange={(e) => setText(e.target.value)}
          />
          <button className="btn-main h-11 px-4" disabled={text.trim().length < 2 || ask.isPending}>
            <Send size={15} aria-hidden />
            {ask.isPending ? 'Checking' : 'Ask'}
          </button>
        </form>
        {ask.error && <ErrorBox error={ask.error} />}
        {log.length === 0 && !ask.isPending && (
          <Card title="Questions managers ask">
            <div className="grid gap-2 md:grid-cols-2">
              {(start.data?.suggestions ?? []).map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => send(q)}
                  className="flex items-center justify-between gap-3 rounded-lg border px-3.5 py-2.5 text-left hover:border-brand hover:bg-soft"
                >
                  <span>{q}</span>
                  <ArrowRight size={14} className="shrink-0 text-brand" aria-hidden />
                </button>
              ))}
            </div>
          </Card>
        )}
        {log.map((r, i) => (
          <div key={i} ref={i === log.length - 1 ? end : undefined} className="scroll-mt-20 space-y-2">
            <h2 className="text-[14.5px] font-medium text-ink2">{r.question}</h2>
            <AnswerCard reply={r} />
          </div>
        ))}
      </div>
      <aside className="space-y-5">
        <Card title="How it stays correct">
          <ul className="space-y-2.5 text-[13px] text-ink2">
            {[
              'Each question is matched to a tested calculation. The assistant does not write numbers itself.',
              'The database connection can only read.',
              'A language model is optional. If its text contains a number that is not in the query results, the text is thrown away.',
              'It refuses questions about real company results or market shares.',
            ].map((t) => (
              <li key={t} className="flex gap-2">
                <ShieldCheck size={15} className="mt-0.5 shrink-0 text-brand" aria-hidden />
                {t}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[12.5px] text-ink3">
            Mode:{' '}
            {start.data?.mode === 'model' ? 'language model with checked numbers' : 'built-in rules, no API key needed'}
            .{' '}
            {active.length || period !== 'last_12'
              ? 'The filters above apply to your question.'
              : 'Set filters above to narrow a question.'}
          </p>
        </Card>
        {log.length > 0 && (
          <Card title="Ask next">
            <div className="space-y-1.5">
              {(start.data?.suggestions ?? [])
                .filter((q) => !asked.has(q))
                .slice(0, 6)
                .map((q) => (
                  <button key={q} type="button" className="link block text-left text-[13px]" onClick={() => send(q)}>
                    {q}
                  </button>
                ))}
            </div>
            <button type="button" className="btn mt-4 w-full" onClick={() => setLog([])}>
              <Trash2 size={13} aria-hidden />
              Clear answers
            </button>
          </Card>
        )}
      </aside>
    </div>
  )
}

const examples = (from: string) => [
  {
    name: 'Net sales by family, last 12 months',
    sql: `SELECT family, round(sum(net_sales)) AS net_sales, round(sum(contribution) / sum(net_sales), 3) AS contribution_margin\nFROM mart.sales_cube\nWHERE month >= '${from}-01'\nGROUP BY family\nORDER BY net_sales DESC`,
  },
  {
    name: 'States with the most permits per distributor',
    sql: 'SELECT state_name, permits_12m, distributors, round(permits_per_distributor) AS permits_per_distributor\nFROM mart.market_scores\nORDER BY permits_per_distributor DESC\nLIMIT 10',
  },
  {
    name: 'Price recommendations',
    sql: "SELECT product_name, decision, change_pct, round(contribution_effect) AS contribution_a_year\nFROM mart.price_actions\nWHERE decision <> 'Hold'\nORDER BY contribution_effect DESC",
  },
]
function SqlConsole({ from }: { from: string }) {
  const list = examples(from)
  const [sql, setSql] = useState(list[0].sql)
  const run = useMutation({
    mutationFn: () => post<{ columns: string[]; rows: Row[]; truncated?: boolean }>('assistant/sql', { sql }),
  })
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
      <Card
        title="Read-only SQL"
        sub="One SELECT statement on the market, core and mart schemas. Changes, system tables and long-running queries are blocked."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault()
            run.mutate()
          }}
        >
          <textarea
            aria-label="SQL statement"
            spellCheck={false}
            className="field h-44 w-full py-2.5 font-mono text-[12.5px] leading-relaxed"
            value={sql}
            onChange={(e) => setSql(e.target.value)}
          />
          <button className="btn-main mt-3" disabled={run.isPending || sql.trim().length < 6}>
            <Database size={14} aria-hidden />
            {run.isPending ? 'Running' : 'Run query'}
          </button>
        </form>
        {run.error && (
          <div className="mt-4">
            <ErrorBox error={run.error} />
          </div>
        )}
        {run.data && (
          <div className="mt-5">
            <Table<Row>
              name="Query result"
              rows={run.data.rows}
              id={(r) => run.data!.rows.indexOf(r)}
              columns={run.data.columns.map((c) => ({
                key: c,
                label: c,
                render: (r) => {
                  const v = r[c]
                  return typeof v === 'number'
                    ? v.toLocaleString('en-US', { maximumFractionDigits: 4 })
                    : String(v ?? '–')
                },
              }))}
              empty="The query returned no rows"
            />
            {run.data.truncated && <p className="mt-2 text-[12.5px] text-ink3">Only the first rows are shown.</p>}
          </div>
        )}
      </Card>
      <Card title="Examples">
        <div className="space-y-2">
          {list.map((e) => (
            <button key={e.name} type="button" className="link block text-left" onClick={() => setSql(e.sql)}>
              {e.name}
            </button>
          ))}
        </div>
      </Card>
    </div>
  )
}

export default function AssistantPage() {
  const [tab, setTab] = useState<'ask' | 'sql'>('ask')
  const from = useMeta().data?.periods.find((p) => p.id === 'last_12')?.start
  return (
    <div className="space-y-5">
      <Tabs
        label="Assistant views"
        value={tab}
        onChange={setTab}
        options={[
          { id: 'ask', label: 'Ask a question' },
          { id: 'sql', label: 'SQL console' },
        ]}
      />
      {tab === 'ask' ? <Chat /> : from && <SqlConsole from={from} />}
    </div>
  )
}
