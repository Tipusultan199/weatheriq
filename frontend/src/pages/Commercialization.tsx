import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Circle, CircleAlert, Diamond, RotateCcw } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { Tornado, TrendChart } from '../components/charts'
import { Table } from '../components/Table'
import {
  Badge,
  Card,
  cx,
  Drawer,
  Facts,
  Kpi,
  Ready,
  Segmented,
  Select,
  Slider,
  Tabs,
  type Tone,
} from '../components/ui'
import { patch } from '../lib/api'
import { evaluate, type AssumptionName, type Case } from '../lib/ecoshield'
import { useFixed } from '../lib/filters'
import { date, fmt, localDay, month, number, pct, plural, usd } from '../lib/format'
import type { Commercialization, Task } from '../lib/types'

const DAY = 86_400_000
const at = (v: string) => new Date(`${v}T00:00:00`).getTime()
const input = (v: number, unit: string) =>
  unit === '%' ? pct(v) : unit === '$' ? usd(v) : `${number(v * 100, 0)}% of plan`

function BusinessCase({ d }: { d: Commercialization }) {
  const { inputs, facts } = d.case
  const [changes, setChanges] = useState<Partial<Record<AssumptionName, number>>>({})
  const names = Object.keys(inputs.assumptions) as AssumptionName[]
  const c = useMemo(() => evaluate(inputs, facts, changes), [inputs, facts, changes])
  const active = Object.entries(inputs.scenarios).find(([, v]) => JSON.stringify(v) === JSON.stringify(changes))?.[0]
  const tornado = useMemo(
    () =>
      names
        .map((n) => {
          const a = inputs.assumptions[n]
          return {
            label: a.label,
            low: evaluate(inputs, facts, { ...changes, [n]: a.low }).npv,
            high: evaluate(inputs, facts, { ...changes, [n]: a.high }).npv,
            low_text: `Unfavorable: ${input(a.low, a.unit)}`,
            high_text: `Favorable: ${input(a.high, a.unit)}`,
          }
        })
        .sort((a, b) => Math.abs(b.high - b.low) - Math.abs(a.high - a.low)),
    [inputs, facts, changes, names],
  )
  const rate = changes.discount_rate ?? inputs.assumptions.discount_rate.value
  const total = useMemo(() => {
    let t = 0
    return c.years.map((y) => (t += y.cash_flow))
  }, [c])
  const verdict: { tone: Tone; title: string; text: string } =
    c.npv <= 0 || c.irr == null
      ? {
          tone: 'bad',
          title: 'Do not release the capital',
          text: 'With these assumptions the project earns less than its cost of capital.',
        }
      : c.irr < rate + 0.03
        ? {
            tone: 'warn',
            title: 'Too close to call',
            text: 'The return is only just above the cost of capital. Improve price or cost before Gate 2.',
          }
        : {
            tone: 'good',
            title: 'Go to the next gate, with conditions',
            text: 'The project earns more than its cost of capital, but not with much room. Release money in steps.',
          }
  const zero = d.case.npv_zero
  const lines: [string, keyof Case['years'][number], 'num' | 'usd', number][] = [
    ['Rolls sold', 'rolls', 'num', 1],
    ['Net sales', 'net_sales', 'usd', 1],
    ['Contribution', 'contribution', 'usd', 1],
    ['Lost contribution on own wraps', 'cannibalized', 'usd', -1],
    ['Marketing', 'marketing', 'usd', -1],
    ['Team', 'team', 'usd', -1],
    ['Development', 'development', 'usd', -1],
    ['Depreciation', 'depreciation', 'usd', -1],
    ['Operating profit', 'operating_profit', 'usd', 1],
    ['Tax', 'tax', 'usd', -1],
    ['Working capital', 'working_capital', 'usd', -1],
    ['Capital investment', 'capex', 'usd', -1],
    ['Free cash flow', 'cash_flow', 'usd', 1],
  ]
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[330px_minmax(0,1fr)]">
      <Card
        title="Assumptions"
        right={
          <button type="button" className="btn py-1" onClick={() => setChanges({})}>
            <RotateCcw size={13} aria-hidden />
            Reset
          </button>
        }
      >
        <div className="mb-4">
          <Segmented
            label="Scenario"
            value={active ?? ''}
            onChange={(k) => setChanges(inputs.scenarios[k] ?? {})}
            options={Object.keys(inputs.scenarios).map((k) => ({ id: k, label: k.replace(' case', '') }))}
          />
        </div>
        <div className="space-y-4">
          {names.map((n) => {
            const a = inputs.assumptions[n],
              span = Math.abs(a.high - a.low)
            const lo = Math.min(a.low, a.high) - span * 0.5,
              hi = Math.max(a.low, a.high) + span * 0.5,
              step = a.unit === '$' ? 50000 : 0.005
            return (
              <Slider
                key={n}
                label={a.label}
                value={changes[n] ?? a.value}
                min={
                  n === 'market_growth' || n === 'price_premium' || n === 'unit_cost_premium'
                    ? Math.round(lo * 100) / 100
                    : Math.max(Math.round(lo * 20) / 20, 0)
                }
                max={a.unit === '$' ? Math.round(hi / 1e5) * 1e5 : Math.round(hi * 100) / 100}
                step={step}
                format={(v) => input(v, a.unit)}
                onChange={(v) => setChanges({ ...changes, [n]: v })}
                hint={a.basis}
              />
            )
          })}
        </div>
      </Card>
      <div className="min-w-0 space-y-5">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Kpi label="Net present value" value={c.npv} format="usd" note={`At a discount rate of ${pct(rate)}`} />
          <Kpi
            label="Internal rate of return"
            value={c.irr}
            format="pct"
            note={
              c.irr == null
                ? 'Cash flows never pay back'
                : `${number(Math.abs(c.irr - rate) * 100, 1)} points ${c.irr < rate ? 'below' : 'above'} the discount rate`
            }
          />
          <Kpi
            label="Payback"
            value={c.payback_years}
            format="num1"
            note={c.payback_years == null ? 'Not within five years of sales' : 'Years after the start of spending'}
          />
          <Kpi
            label="Return on investment"
            value={c.roi}
            format="pct0"
            note={`${usd(c.investment)} invested before the first sale`}
          />
        </div>
        <Card
          title="Recommendation"
          right={
            <Badge tone={verdict.tone} icon>
              {verdict.title}
            </Badge>
          }
        >
          <p>{verdict.text}</p>
          <ul className="mt-3 list-disc space-y-1.5 pl-4 text-ink2">
            <li>
              Break-even:{' '}
              {c.break_even_rolls == null
                ? 'no volume covers the yearly fixed cost at this price and cost'
                : `${number(c.break_even_rolls)} rolls a year cover the running cost`}
              . The plan reaches {number(c.years[1].rolls)} rolls in {c.years[1].year} and{' '}
              {number(c.years.at(-1)!.rolls)} in {c.years.at(-1)!.year}.
            </li>
            {zero.volume_factor && zero.price_premium && zero.cannibalization && (
              <li>
                With the planned assumptions, the value falls to zero at {pct(zero.volume_factor, 0)} of planned volume,
                a price premium of {pct(zero.price_premium)}, or if {pct(zero.cannibalization, 0)} of sales replace our
                own wraps.
              </li>
            )}
            <li>
              Gate 2 releases the {usd(changes.capex ?? inputs.assumptions.capex.value)} for the line only if the dealer
              price test confirms the premium and the home trial shows equal installation time.
            </li>
          </ul>
        </Card>
        <div className="grid gap-5 2xl:grid-cols-2">
          <TrendChart
            title="Cash flow"
            sub="Free cash flow per year and running total."
            months={false}
            x={c.years.map((y) => String(y.year))}
            series={[
              { name: 'Per year', type: 'bar', data: c.years.map((y) => y.cash_flow) },
              { name: 'Running total', data: total, color: 's2' },
            ]}
            format="usd"
            height={300}
            marks={[{ value: 0, label: '' }]}
          />
          <Tornado
            title="What the value depends on"
            sub="Net present value when one assumption moves to its unfavorable or favorable value."
            rows={tornado}
            base={c.npv}
            format="usd"
            lowName="Unfavorable"
            highName="Favorable"
            name="Net present value"
            height={300}
          />
        </div>
        <Card title="Five-year plan">
          <div className="overflow-x-auto">
            <table className="num w-full min-w-[720px] text-[13px]" data-plan>
              <thead>
                <tr className="border-b text-[12px] text-ink2">
                  <th className="py-2 text-left font-medium">Year</th>
                  {c.years.map((y, i) => (
                    <th key={y.year} className="py-2 text-right font-medium">
                      {y.year}
                      {i === 0 && ' (build)'}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {lines.map(([label, k, f, sign]) => (
                  <tr
                    key={k}
                    className={cx(
                      'border-b last:border-0',
                      ['Net sales', 'Operating profit', 'Free cash flow'].includes(label) && 'font-semibold',
                    )}
                  >
                    <td className="py-1.5">{label}</td>
                    {c.years.map((y) => (
                      <td key={y.year} className="py-1.5 text-right">
                        {fmt(y[k] === 0 ? 0 : sign * y[k], f)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-[12.5px] text-ink3">
            {inputs.note} The first permits count is {number(facts.units_1)} single-family homes in the last 12 months.
            In the last year the working capital is released.
          </p>
        </Card>
      </div>
    </div>
  )
}

function Positioning({ d }: { d: Commercialization }) {
  return (
    <div className="space-y-5">
      <Card title="Positioning statement">
        <p className="max-w-3xl text-[15px] leading-relaxed">{d.plan.positioning}</p>
      </Card>
      <Card title="Customer segments">
        <Table
          name="Customer segments"
          rows={d.plan.segments}
          id={(s) => s.name}
          csv={false}
          columns={[
            { key: 'name', label: 'Segment', width: 220 },
            {
              key: 'priority',
              label: 'Priority',
              value: (s) => s.priority || 9,
              render: (s) =>
                s.priority ? (
                  <Badge tone={s.priority === 1 ? 'good' : s.priority === 2 ? 'brand' : 'neutral'}>
                    Priority {s.priority}
                  </Badge>
                ) : (
                  <Badge tone="bad">Not a target</Badge>
                ),
            },
            { key: 'need', label: 'What they need', wrap: true, width: 230 },
            { key: 'why', label: 'Why this segment', wrap: true, width: 240 },
            { key: 'channel', label: 'Channel' },
          ]}
        />
      </Card>
      <div className="grid gap-5 xl:grid-cols-3">
        {d.plan.messages.map((m) => (
          <Card key={m.audience} title={m.audience}>
            <p className="text-[14.5px] font-medium">{m.message}</p>
            <p className="mt-2 text-ink2">Proof: {m.proof}.</p>
          </Card>
        ))}
      </div>
    </div>
  )
}

function GoToMarket({ d }: { d: Commercialization }) {
  const total = d.case.inputs.fixed.marketing.slice(0, 3).reduce((t, v) => t + v, 0)
  return (
    <div className="space-y-5">
      <Card title="Market entry in four stages">
        <Table
          name="Go-to-market stages"
          rows={d.plan.go_to_market}
          id={(s) => s.stage}
          csv={false}
          columns={[
            { key: 'stage', label: 'Stage' },
            { key: 'when', label: 'When' },
            { key: 'what', label: 'What', wrap: true, width: 320 },
            { key: 'goal', label: 'Goal', wrap: true, width: 240 },
          ]}
        />
      </Card>
      <div className="grid gap-5 lg:grid-cols-2 2xl:grid-cols-4">
        <Card
          title="Focus states"
          sub="Strong markets where we sell little: a new product replaces fewer of our own rolls there."
        >
          <Table
            name="Focus states"
            rows={d.states}
            id={(s) => s.state}
            csv={false}
            columns={[
              { key: 'state_name', label: 'State' },
              { key: 'permits_12m', label: 'Permits, 12 months', format: 'num' },
              { key: 'distributors', label: 'Distributors', format: 'num' },
            ]}
          />
        </Card>
        <Card title="Pricing rules">
          <ul className="list-disc space-y-2 pl-4">
            {d.plan.pricing.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
          <p className="mt-3 text-ink2">
            Planned list price: {fmt(d.case.base.list_price, 'usd2')} per roll. Planned net price:{' '}
            {fmt(d.case.base.net_price, 'usd2')}.
          </p>
        </Card>
        <Card className="lg:col-span-2" title="Launch campaign" sub={`${usd(total)} in the first three years.`}>
          <Table
            name="Launch campaign"
            rows={d.plan.campaign}
            id={(c) => c.tactic}
            csv={false}
            columns={[
              { key: 'tactic', label: 'Tactic' },
              { key: 'share', label: 'Share', format: 'pct0' },
              { key: 'budget', label: 'Budget', format: 'usd', value: (c) => c.share * total },
              { key: 'measure', label: 'Measured by', wrap: true, width: 170 },
            ]}
          />
        </Card>
      </div>
    </div>
  )
}

type State = 'done' | 'late' | 'running' | 'blocked' | 'planned'
const STATE: Record<State, { label: string; tone: Tone }> = {
  done: { label: 'Done', tone: 'good' },
  late: { label: 'Late', tone: 'bad' },
  running: { label: 'In progress', tone: 'brand' },
  blocked: { label: 'Waiting', tone: 'warn' },
  planned: { label: 'Planned', tone: 'neutral' },
}

function TaskEditor({ task, tasks, onClose }: { task: Task; tasks: Task[]; onClose: () => void }) {
  const client = useQueryClient()
  const [progress, setProgress] = useState(task.progress)
  const [note, setNote] = useState(task.note ?? '')
  const save = useMutation({
    mutationFn: () => patch<{ task: Task }>(`launch/${task.task_id}`, { progress, note }),
    onSuccess: (r) => {
      client.setQueryData<Commercialization>(
        ['commercialization'],
        (old) => old && { ...old, tasks: old.tasks.map((t) => (t.task_id === task.task_id ? { ...t, ...r.task } : t)) },
      )
      onClose()
    },
  })
  const before = tasks.filter((t) => task.depends_on.includes(t.task_id)),
    after = tasks.filter((t) => t.depends_on.includes(task.task_id))
  return (
    <Drawer title={task.task} sub={`${task.phase}, ${task.department}`} onClose={onClose}>
      <Card title="Plan">
        <Facts
          columns={1}
          items={[
            ['Start', date(task.start_date)],
            ['Due', date(task.due_date)],
            ['Needs first', before.length ? before.map((t) => `${t.task} (${t.progress}%)`).join('; ') : 'Nothing'],
            ['Unlocks', after.length ? after.map((t) => t.task).join('; ') : 'Nothing'],
          ]}
        />
      </Card>
      <Card title="Update">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate()
          }}
        >
          <Slider
            label="Progress"
            value={progress}
            min={0}
            max={100}
            step={task.is_gate ? 100 : 5}
            format={(v) => `${v}%`}
            onChange={setProgress}
            hint={task.is_gate ? 'A gate is either open or passed.' : undefined}
          />
          <label className="block">
            <span className="mb-1 block text-[12.5px] text-ink2">Note</span>
            <textarea
              className="field h-20 w-full py-2"
              value={note}
              maxLength={500}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          {save.error && (
            <p role="alert" className="flex gap-2 rounded-lg bg-badSoft px-3 py-2 text-bad">
              <CircleAlert size={16} className="mt-0.5 shrink-0" aria-hidden />
              {save.error.message}
            </p>
          )}
          <button className="btn-main" disabled={save.isPending}>
            {save.isPending ? 'Saving' : 'Save'}
          </button>
        </form>
      </Card>
    </Drawer>
  )
}

function Tracker({ d }: { d: Commercialization }) {
  const [department, setDepartment] = useState('')
  const [open, setOpen] = useState<Task | null>(null)
  const close = useCallback(() => setOpen(null), [])
  const today = Date.now()
  const progress = useMemo(() => new Map(d.tasks.map((t) => [t.task_id, t.progress])), [d])
  const state = (t: Task): State =>
    t.progress >= 100
      ? 'done'
      : at(t.due_date) + DAY < today
        ? 'late'
        : t.progress > 0
          ? 'running'
          : t.depends_on.some((k) => (progress.get(k) ?? 0) < 100)
            ? 'blocked'
            : 'planned'
  const first = Math.min(...d.tasks.map((t) => at(t.start_date))),
    last = Math.max(...d.tasks.map((t) => at(t.due_date)))
  const x = (time: number) => ((time - first) / (last - first)) * 100
  const quarters: { label: string; at: number }[] = []
  for (
    let q = new Date(new Date(first).getFullYear(), Math.ceil((new Date(first).getMonth() + 1) / 3) * 3, 1);
    q.getTime() < last;
    q = new Date(q.getFullYear(), q.getMonth() + 3, 1)
  )
    quarters.push({ label: `Q${q.getMonth() / 3 + 1} ’${String(q.getFullYear()).slice(2)}`, at: q.getTime() })
  const length = (t: Task) => Math.max(at(t.due_date) - at(t.start_date), DAY) / DAY
  const done =
    d.tasks.reduce((s, t) => s + (t.progress / 100) * length(t), 0) / d.tasks.reduce((s, t) => s + length(t), 0)
  const gate = d.tasks.find((t) => t.is_gate && t.progress < 100)
  const late = d.tasks.filter((t) => state(t) === 'late'),
    due = d.tasks.filter(
      (t) => state(t) !== 'done' && at(t.due_date) - today < 60 * DAY && at(t.due_date) + DAY > today,
    )
  const shown = d.tasks.filter((t) => !department || t.department === department)
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          label="Plan completed"
          value={done}
          format="pct0"
          note={`${d.tasks.filter((t) => t.progress >= 100).length} of ${d.tasks.length} tasks done, weighted by length`}
        />
        <Kpi
          label="Late tasks"
          value={late.length}
          format="num"
          note={late.length ? late[0].task : 'Everything is on time'}
        />
        <Kpi
          label="Due in the next 60 days"
          value={due.length}
          format="num"
          note={due[0] ? `First: ${due[0].task}, ${date(due[0].due_date)}` : 'Nothing due'}
        />
        <Kpi
          label="Days to the next gate"
          value={gate ? Math.max(Math.ceil((at(gate.due_date) - today) / DAY), 0) : 0}
          format="num"
          note={gate ? gate.task : 'All gates passed'}
        />
      </div>
      <Card
        title="Launch roadmap"
        sub="Select a task to update its progress. A task can only start when the tasks it depends on are done."
        right={
          <Select
            label="Department"
            value={department}
            onChange={setDepartment}
            options={[
              { value: '', label: 'All departments' },
              ...d.plan.departments.map((v) => ({ value: v, label: v })),
            ]}
          />
        }
      >
        <div className="mb-3 flex flex-wrap gap-2">
          {(Object.keys(STATE) as State[]).map((k) => (
            <Badge key={k} tone={STATE[k].tone} icon>
              {STATE[k].label}: {shown.filter((t) => state(t) === k).length}
            </Badge>
          ))}
        </div>
        <div className="overflow-x-auto">
          <div className="min-w-[900px]" data-roadmap>
            <div className="grid grid-cols-[330px_1fr] border-b pb-1 text-[12px] text-ink2">
              <span>Task and department</span>
              <div className="relative h-4">
                {quarters.map((q) => (
                  <span
                    key={q.at}
                    className="absolute -translate-x-1/2 whitespace-nowrap"
                    style={{ left: `${x(q.at)}%` }}
                  >
                    {q.label}
                  </span>
                ))}
              </div>
            </div>
            {[...new Set(shown.map((t) => t.phase))].map((phase) => (
              <div key={phase}>
                <div className="pt-3 text-[12.5px] font-semibold">{phase}</div>
                {shown
                  .filter((t) => t.phase === phase)
                  .map((t) => {
                    const s = state(t)
                    return (
                      <button
                        key={t.task_id}
                        type="button"
                        data-task={t.task_id}
                        onClick={() => setOpen(t)}
                        className="grid w-full grid-cols-[330px_1fr] items-center rounded-md py-1 text-left hover:bg-soft"
                      >
                        <span className="flex min-w-0 items-center gap-2 pr-4">
                          {t.is_gate ? (
                            <Diamond size={13} className="shrink-0 text-s3" aria-hidden />
                          ) : s === 'done' ? (
                            <Check size={14} className="shrink-0 text-good" aria-hidden />
                          ) : (
                            <span
                              className={cx(
                                'ml-0.5 h-2 w-2 shrink-0 rounded-full',
                                s === 'late' ? 'bg-bad' : s === 'running' ? 'bg-s1' : 'bg-muted',
                              )}
                              aria-hidden
                            />
                          )}
                          <span className="min-w-0">
                            <span className="block truncate font-medium" title={t.task}>
                              {t.task}
                            </span>
                            <span className="block text-[12px] text-ink3">
                              {t.department}, {STATE[s].label.toLowerCase()}
                            </span>
                          </span>
                        </span>
                        <span className="relative block h-7">
                          {quarters.map((q) => (
                            <span
                              key={q.at}
                              className="absolute inset-y-0 w-px bg-line"
                              style={{ left: `${x(q.at)}%` }}
                              aria-hidden
                            />
                          ))}
                          {today > first && today < last && (
                            <span
                              className="absolute inset-y-0 w-0 border-l-[1.5px] border-dashed border-ink3"
                              style={{ left: `${x(today)}%` }}
                              aria-hidden
                            />
                          )}
                          {t.is_gate ? (
                            <span
                              className={cx(
                                'absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rotate-45 rounded-[2px]',
                                s === 'done' ? 'bg-s1' : 'bg-s3',
                              )}
                              style={{ left: `${x(at(t.due_date))}%` }}
                            />
                          ) : (
                            <span
                              className={cx(
                                'absolute top-1/2 h-3 -translate-y-1/2 overflow-hidden rounded',
                                s === 'late' ? 'bg-badSoft' : 'bg-muted',
                              )}
                              style={{
                                left: `${x(at(t.start_date))}%`,
                                width: `max(${x(at(t.due_date)) - x(at(t.start_date))}%, 6px)`,
                              }}
                            >
                              <span
                                className={cx('block h-full', s === 'late' ? 'bg-s5' : 'bg-s1')}
                                style={{ width: `${t.progress}%` }}
                              />
                            </span>
                          )}
                        </span>
                      </button>
                    )
                  })}
              </div>
            ))}
          </div>
        </div>
        <p className="mt-3 text-[12.5px] text-ink3">
          Teal: finished part of a task. Gray: remaining part. Orange diamond: decision gate. Dashed line: today,{' '}
          {date(localDay(new Date()))}.
        </p>
      </Card>
      <Card
        title="Decision gates"
        sub="A gate is passed only when every criterion is met. Until then the money stays where it is."
      >
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-4" data-gates>
          {d.plan.gates.map((g) => {
            const met = g.criteria.filter((c) => c.result === 'Met').length
            return (
              <section key={g.name} className="rounded-xl border p-4" aria-label={g.name}>
                <h3 className="font-semibold">{g.name}</h3>
                <p className="mt-0.5 text-[12.5px] text-ink2">
                  {date(d.tasks.find((t) => t.task_id === g.task)!.due_date)}. {g.decision}.
                </p>
                <div className="mt-2">
                  <Badge tone={met === g.criteria.length ? 'good' : 'neutral'}>
                    {met} of {g.criteria.length} met
                  </Badge>
                </div>
                <ul className="mt-3 space-y-2.5">
                  {g.criteria.map((c) => (
                    <li key={c.text} className="flex gap-2">
                      {c.result === 'Met' ? (
                        <Check size={15} className="mt-0.5 shrink-0 text-good" aria-label="Met" />
                      ) : (
                        <Circle size={13} className="mt-1 shrink-0 text-ink3" aria-label="Open" />
                      )}
                      <span>
                        {c.text}
                        <span className="block text-[12px] text-ink3">
                          {c.owner}: {c.evidence.charAt(0).toLowerCase() + c.evidence.slice(1)}
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      </Card>
      {open && <TaskEditor task={open} tasks={d.tasks} onClose={close} />}
    </div>
  )
}

const ROLE: Record<string, { tone: string; text: string }> = {
  R: { tone: 'bg-s1 text-[#06201f]', text: 'Responsible: does the work' },
  A: { tone: 'bg-navy2 text-onNavy', text: 'Accountable: decides' },
  C: { tone: 'bg-brandSoft text-brand', text: 'Consulted' },
  I: { tone: 'bg-soft text-ink2', text: 'Informed' },
}
function Responsibilities({ d }: { d: Commercialization }) {
  return (
    <Card
      title="Who does what"
      sub={
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          {Object.entries(ROLE).map(([k, v]) => (
            <span key={k} className="inline-flex items-center gap-1.5">
              <span
                className={cx(
                  'inline-flex h-5 w-5 items-center justify-center rounded text-[11px] font-semibold',
                  v.tone,
                )}
              >
                {k}
              </span>
              {v.text}
            </span>
          ))}
        </span>
      }
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-[13px]" data-raci>
          <thead>
            <tr className="border-b text-[12px] text-ink2">
              <th className="py-2 pr-3 text-left font-medium">Deliverable</th>
              {d.plan.departments.map((v) => (
                <th key={v} className="px-1 py-2 text-center align-bottom font-medium">
                  {v}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.plan.raci.map((r) => (
              <tr key={r.deliverable} className="border-b last:border-0">
                <td className="py-2 pr-3 font-medium">{r.deliverable}</td>
                {d.plan.departments.map((v) => {
                  const roles = [
                    r.R.includes(v) && 'R',
                    r.A === v && 'A',
                    r.C.includes(v) && 'C',
                    r.I.includes(v) && 'I',
                  ].filter(Boolean) as string[]
                  return (
                    <td key={v} className="px-1 py-2 text-center">
                      <span className="inline-flex gap-1">
                        {roles.map((k) => (
                          <span
                            key={k}
                            title={ROLE[k].text}
                            className={cx(
                              'inline-flex h-6 w-6 items-center justify-center rounded text-[12px] font-semibold',
                              ROLE[k].tone,
                            )}
                          >
                            {k}
                          </span>
                        ))}
                      </span>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Risks({ d }: { d: Commercialization }) {
  const rows = d.plan.risks
    .map((r, i) => ({ ...r, no: i + 1, level: r.likelihood * r.impact }))
    .sort((a, b) => b.level - a.level)
  const tone = (v: number): Tone => (v >= 12 ? 'bad' : v >= 8 ? 'warn' : 'neutral')
  return (
    <div className="grid gap-5 xl:grid-cols-5">
      <Card className="xl:col-span-2" title="Risk map" sub="Numbers refer to the list.">
        <div className="grid grid-cols-[auto_repeat(5,1fr)] gap-1 text-center text-[12px]" data-risk-map>
          {[5, 4, 3, 2, 1].map((l) => [
            <span key={`l${l}`} className="flex items-center pr-2 text-ink2">
              {l}
            </span>,
            ...[1, 2, 3, 4, 5].map((i) => (
              <span
                key={`${l}${i}`}
                className={cx(
                  'flex h-14 flex-wrap items-center justify-center gap-1 rounded-md font-semibold',
                  l * i >= 12 ? 'bg-badSoft text-bad' : l * i >= 8 ? 'bg-warnSoft text-warn' : 'bg-soft text-ink2',
                )}
              >
                {rows
                  .filter((r) => r.likelihood === l && r.impact === i)
                  .map((r) => (
                    <span
                      key={r.no}
                      className="inline-flex h-6 w-6 items-center justify-center rounded-full border bg-card text-ink"
                    >
                      {r.no}
                    </span>
                  ))}
              </span>
            )),
          ])}
          <span />
          {[1, 2, 3, 4, 5].map((i) => (
            <span key={i} className="pt-1 text-ink2">
              {i}
            </span>
          ))}
        </div>
        <p className="mt-2 text-center text-[12px] text-ink2">Across: impact. Up: likelihood.</p>
      </Card>
      <Card className="xl:col-span-3" title="Risks and responses">
        <Table
          name="Launch risks"
          rows={rows}
          id={(r) => r.no}
          sort="level"
          csv={false}
          columns={[
            { key: 'no', label: 'No.', format: 'num' },
            { key: 'risk', label: 'Risk', wrap: true, width: 190, note: (r) => `Responsible: ${r.owner}` },
            {
              key: 'level',
              label: 'Level',
              render: (r) => (
                <Badge tone={tone(r.level)} icon>
                  {r.level >= 12 ? 'High' : r.level >= 8 ? 'Medium' : 'Low'} ({r.level})
                </Badge>
              ),
            },
            { key: 'response', label: 'Response', wrap: true, width: 240 },
          ]}
        />
      </Card>
    </div>
  )
}

type Tab = 'case' | 'positioning' | 'gtm' | 'tracker' | 'raci' | 'risks'
export default function CommercializationPage() {
  const query = useFixed<Commercialization>('commercialization')
  const [tab, setTab] = useState<Tab>('case')
  return (
    <Ready query={query} height={640}>
      {(d) => (
        <>
          <Tabs
            label="Commercialization views"
            value={tab}
            onChange={setTab}
            options={[
              { id: 'case', label: 'Business case' },
              { id: 'positioning', label: 'Positioning' },
              { id: 'gtm', label: 'Go-to-market' },
              { id: 'tracker', label: `Launch tracker (${plural(d.tasks.length, 'task')})` },
              { id: 'raci', label: 'Responsibilities' },
              { id: 'risks', label: 'Risks' },
            ]}
          />
          {tab === 'case' && <BusinessCase d={d} />}
          {tab === 'positioning' && <Positioning d={d} />}
          {tab === 'gtm' && <GoToMarket d={d} />}
          {tab === 'tracker' && <Tracker d={d} />}
          {tab === 'raci' && <Responsibilities d={d} />}
          {tab === 'risks' && <Risks d={d} />}
          <p className="text-[12.5px] text-ink3">
            EcoShield is an invented product for this case study. Plan start: {month(d.tasks[0].start_date)}.
          </p>
        </>
      )}
    </Ready>
  )
}
