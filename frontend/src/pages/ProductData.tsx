import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo, useState } from 'react'
import { BarList } from '../components/charts'
import { Table } from '../components/Table'
import { Badge, Card, Drawer, Facts, Kpi, Out, Ready, Segmented, Select, type Tone } from '../components/ui'
import { patch } from '../lib/api'
import { useFixed } from '../lib/filters'
import { date, FIELDS, fieldValue, number, plural } from '../lib/format'
import type { Issue, ProductData, SystemScore } from '../lib/types'

const STATUS = ['Open', 'In review', 'Corrected', 'Dismissed'] as const
const STATUS_TONE: Record<string, Tone> = { Open: 'bad', 'In review': 'warn', Corrected: 'good', Dismissed: 'neutral' }
const SEVERITY: Record<string, Tone> = { High: 'bad', Medium: 'warn', Low: 'neutral' }

function Editor({ issue, onClose }: { issue: Issue; onClose: () => void }) {
  const client = useQueryClient()
  const [status, setStatus] = useState<string>(issue.status)
  const [note, setNote] = useState(issue.note ?? '')
  const save = useMutation({
    mutationFn: () =>
      patch<{ issue: Issue; systems: SystemScore[] }>(`product-data/${issue.issue_id}`, { status, note }),
    onSuccess: (r) => {
      client.setQueryData<ProductData>(
        ['product-data'],
        (old) =>
          old && {
            ...old,
            systems: r.systems,
            issues: old.issues.map((i) =>
              i.issue_id === issue.issue_id ? { ...i, ...r.issue, product_name: i.product_name } : i,
            ),
          },
      )
      onClose()
    },
  })
  return (
    <Drawer title={issue.issue} sub={`${issue.product_name}, ${issue.system}`} onClose={onClose}>
      <Card
        title="Finding"
        right={
          <Badge tone={SEVERITY[issue.severity]} icon>
            {issue.severity} severity
          </Badge>
        }
      >
        <Facts
          columns={1}
          items={[
            ['Product code', issue.sku_code],
            ['Field', FIELDS[issue.field] ?? issue.field],
            ['Found', fieldValue(issue.field, issue.found)],
            ['Expected', fieldValue(issue.field, issue.expected, 'No value')],
            ['Responsible', issue.owner],
            ['Proposed action', issue.action],
          ]}
        />
      </Card>
      <Card title="Correction">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate()
          }}
        >
          <Segmented
            label="Status"
            value={status}
            onChange={setStatus}
            options={STATUS.map((s) => ({ id: s, label: s }))}
          />
          <label className="block">
            <span className="mb-1 block text-[12.5px] text-ink2">Note for the next person</span>
            <textarea
              className="field h-24 w-full py-2"
              value={note}
              maxLength={500}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          {save.error && (
            <p role="alert" className="text-bad">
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

export default function ProductDataPage() {
  const query = useFixed<ProductData>('product-data')
  const [system, setSystem] = useState('')
  const [status, setStatus] = useState<string>('Open')
  const [open, setOpen] = useState<Issue | null>(null)
  const close = useCallback(() => setOpen(null), [])
  const d = query.data
  const kinds = useMemo(() => {
    const by = new Map<string, number>()
    for (const i of d?.issues ?? [])
      if (i.status === 'Open' || i.status === 'In review') by.set(i.issue, (by.get(i.issue) ?? 0) + 1)
    return [...by].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count)
  }, [d])
  return (
    <>
      <Ready query={query} height={640}>
        {(d) => {
          const listings = d.systems.reduce((t, s) => t + s.listings, 0)
          const score = d.systems.reduce((t, s) => t + s.score * s.listings, 0) / listings
          const left = d.issues.filter((i) => i.status === 'Open' || i.status === 'In review')
          const rows = d.issues.filter(
            (i) => (!system || i.system === system) && (status === 'All' || i.status === status),
          )
          return (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Kpi
                  label="Data quality score"
                  value={score}
                  format="num1"
                  note={`Out of 100, over ${number(listings)} listings`}
                  help="Each listing starts at 100 and loses points for every open issue: 25 for high, 12 for medium and 5 for low severity"
                />
                <Kpi
                  label="Issues still open"
                  value={left.length}
                  format="num"
                  note={`${left.filter((i) => i.severity === 'High').length} with high severity`}
                />
                <Kpi
                  label="Listings without an issue"
                  value={d.systems.reduce((t, s) => t + s.clean_listings, 0) / listings}
                  format="pct"
                  note={`${number(d.systems.reduce((t, s) => t + s.clean_listings, 0))} of ${number(listings)}`}
                />
                <Kpi
                  label="Closed issues"
                  value={d.issues.length - left.length}
                  format="num"
                  note="Corrected or dismissed"
                />
              </div>
              <div className="grid gap-5 xl:grid-cols-2">
                <BarList
                  title="Score by system"
                  sub="100 means that no listing has an open issue."
                  rows={[...d.systems].sort((a, b) => a.score - b.score)}
                  name="system"
                  value="score"
                  format="num1"
                  max={100}
                  extra={[
                    { key: 'listings', label: 'Listings', format: 'num' },
                    { key: 'open_issues', label: 'Open issues', format: 'num' },
                  ]}
                  onSelect={(s) => setSystem(s.system)}
                />
                <BarList title="Open issues by type" rows={kinds} name="name" value="count" format="num" />
              </div>
              <Card
                title="Correction list"
                sub="Select an issue to see what was found, what is expected, and to record the correction."
                right={
                  <>
                    <Select
                      label="System"
                      value={system}
                      onChange={setSystem}
                      options={[
                        { value: '', label: 'All systems' },
                        ...d.systems.map((s) => ({ value: s.system, label: s.system })),
                      ]}
                    />
                    <Segmented
                      label="Status"
                      value={status}
                      onChange={setStatus}
                      options={[...STATUS, 'All'].map((s) => ({ id: s, label: s }))}
                    />
                  </>
                }
              >
                <Table
                  name="Product data issues"
                  rows={rows}
                  id={(i) => i.issue_id}
                  onRow={setOpen}
                  search={['product_name', 'sku_code', 'issue', 'owner']}
                  empty="No issue with these filters"
                  page={12}
                  columns={[
                    { key: 'product_name', label: 'Product', width: 230 },
                    { key: 'system', label: 'System' },
                    { key: 'issue', label: 'Issue' },
                    {
                      key: 'severity',
                      label: 'Severity',
                      value: (i) => ({ High: '1 High', Medium: '2 Medium', Low: '3 Low' })[i.severity] ?? i.severity,
                      render: (i) => (
                        <Badge tone={SEVERITY[i.severity]} icon>
                          {i.severity}
                        </Badge>
                      ),
                    },
                    { key: 'field', label: 'Field', value: (i) => FIELDS[i.field] ?? i.field },
                    { key: 'found', label: 'Found', value: (i) => fieldValue(i.field, i.found) },
                    { key: 'expected', label: 'Expected', value: (i) => fieldValue(i.field, i.expected, 'No value') },
                    { key: 'owner', label: 'Responsible' },
                    {
                      key: 'status',
                      label: 'Status',
                      render: (i) => (
                        <Badge tone={STATUS_TONE[i.status]} icon>
                          {i.status}
                        </Badge>
                      ),
                    },
                  ]}
                />
              </Card>
              <Card
                title="Notes from real public pages"
                sub={`${plural(d.findings.length, 'observation')} from pages we read for this project. Everything above is synthetic; these are real, and each one links to its source.`}
              >
                <Table
                  name="Public page notes"
                  rows={d.findings}
                  id={(f) => f.finding_id}
                  csv={false}
                  page={8}
                  columns={[
                    {
                      key: 'product',
                      label: 'Product',
                      width: 150,
                      render: (f) => <Out href={f.page_url}>{f.product}</Out>,
                    },
                    { key: 'check_type', label: 'Check' },
                    { key: 'quoted_text', label: 'Text on the page', wrap: true, width: 220 },
                    { key: 'observation', label: 'Observation', wrap: true, width: 260 },
                    { key: 'suggested_action', label: 'Suggestion', wrap: true, width: 180 },
                    { key: 'retrieved', label: 'Read on', render: (f) => date(f.retrieved) },
                  ]}
                />
              </Card>
            </>
          )
        }}
      </Ready>
      {open && <Editor issue={open} onClose={close} />}
    </>
  )
}
