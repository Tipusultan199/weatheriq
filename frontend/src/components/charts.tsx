import {
  BarChart as BarSeries,
  HeatmapChart,
  LineChart as LineSeries,
  MapChart,
  ScatterChart as ScatterSeries,
} from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'
import { BarChart3, Table2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { feature } from 'topojson-client'
import type { GeometryCollection, Topology } from 'topojson-specification'
import atlas from 'us-atlas/states-albers-10m.json'
import { axis, compact, fmt, month, monthShort, type Format } from '../lib/format'
import { useTheme, type Tokens } from '../lib/theme'
import type { Meta, Row } from '../lib/types'
import { Table, type Column } from './Table'
import { Card, Empty } from './ui'

echarts.use([
  BarSeries,
  HeatmapChart,
  LineSeries,
  MapChart,
  ScatterSeries,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
  VisualMapComponent,
  SVGRenderer,
])

type Option = echarts.EChartsCoreOption
type Drawing = Option | ((width: number) => Option)
type Params = { name: string; value: unknown; color?: string; seriesName?: string; dataIndex: number; data?: unknown }
export type Color = 's1' | 's2' | 's3' | 's4' | 's5' | 'muted' | 'ink3'

const esc = (s: unknown) =>
  String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)
const tip = (title: string, rows: [string | null, string, string][], foot = '') =>
  `<div style="min-width:160px;max-width:320px;white-space:normal"><div style="font-weight:600;margin-bottom:3px">${esc(title)}</div>${rows
    .map(
      ([c, n, v]) =>
        `<div style="display:flex;justify-content:space-between;gap:20px;line-height:1.65"><span>${c ? `<span style="display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:6px;background:${c}"></span>` : ''}${esc(n)}</span><b style="font-variant-numeric:tabular-nums">${esc(v)}</b></div>`,
    )
    .join('')}${foot ? `<div style="margin-top:4px;opacity:.75">${esc(foot)}</div>` : ''}</div>`

const font = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif'
const base = (t: Tokens): Option => ({
  animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  animationDuration: 300,
  animationDurationUpdate: 300,
  textStyle: { fontFamily: font, color: t.ink2, fontSize: 12 },
  tooltip: {
    confine: true,
    backgroundColor: t.card,
    borderColor: t.line,
    borderWidth: 1,
    padding: [8, 11],
    textStyle: { color: t.ink, fontSize: 12.5, fontFamily: font },
    extraCssText: 'box-shadow:0 6px 22px rgba(11,31,58,.18);border-radius:8px;',
  },
})
const grid = (over: object = {}) => ({
  left: 2,
  right: 14,
  top: 12,
  bottom: 2,
  outerBoundsMode: 'same',
  outerBoundsContain: 'all',
  ...over,
})
const valueAxis = (t: Tokens, f: Format, over: object = {}) => ({
  type: 'value',
  axisLabel: { color: t.ink3, formatter: axis(f), fontSize: 11.5 },
  splitLine: { lineStyle: { color: t.grid, width: 1 } },
  axisLine: { show: false },
  axisTick: { show: false },
  ...over,
})
const nameAxis = (t: Tokens, data: string[], over: object = {}) => ({
  type: 'category',
  data,
  axisLabel: { color: t.ink2, fontSize: 11.5, hideOverlap: true },
  axisLine: { lineStyle: { color: t.axis } },
  axisTick: { show: false },
  ...over,
})
/** Labels for every month, or every 2nd, 3rd, 6th or 12th if they need the space. The last month always has one. */
const monthLabels = (months: number, width: number) => {
  const step = [1, 2, 3, 6, 12].find((s) => s * (width - 60) >= 54 * months) ?? 24
  return Array.from({ length: months }, (_, i) => i).filter((i) => (months - 1 - i) % step === 0)
}
/** Extra height when the legend needs more than one row on a phone. */
const legendRows = (names: string[], narrow: boolean) =>
  narrow ? 22 * (Math.ceil(names.reduce((w, n) => w + n.length * 6.6 + 34, 0) / 300) - 1) : 0
const legend = (t: Tokens, over: object = {}) => ({
  top: 0,
  left: 0,
  itemWidth: 14,
  itemHeight: 8,
  itemGap: 16,
  icon: 'roundRect',
  textStyle: { color: t.ink2, fontSize: 12, fontFamily: font },
  ...over,
})
const halo = (t: Tokens) => ({ textBorderColor: t.card, textBorderWidth: 3 })
const refLine = (
  t: Tokens,
  lines: { value: number; label: string; axis?: 'x' | 'y' }[],
  top: 'start' | 'end' = 'end',
) => ({
  silent: true,
  symbol: 'none',
  lineStyle: { color: t.ink3, type: [6, 4], width: 1.5 },
  label: { color: t.ink2, fontSize: 11.5, formatter: '{b}', position: 'insideEndTop', fontFamily: font, ...halo(t) },
  data: lines.map((l) =>
    l.axis === 'x'
      ? { name: l.label, xAxis: l.value, label: { position: top, distance: 4 } }
      : { name: l.label, yAxis: l.value },
  ),
})
/** Step of 1, 2 or 5 times a power of ten that divides the span into about `parts`. */
const niceStep = (span: number, parts: number) => {
  const raw = span / parts || 1,
    unit = 10 ** Math.floor(Math.log10(raw))
  return unit * ([1, 2, 5].find((k) => k * unit >= raw) ?? 10)
}

function useNarrow() {
  const query = '(max-width: 640px)'
  const [narrow, setNarrow] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const m = window.matchMedia(query),
      on = () => setNarrow(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  return narrow
}

/** Thin React wrapper around ECharts: fills free height in its card, draws only while it has a size, forwards clicks. */
export function EChart({
  option,
  height,
  label,
  onClick,
}: {
  option: Drawing
  height: number
  label: string
  onClick?: (p: Params) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const drawn = useRef('')
  const latest = useRef({ option, onClick })
  latest.current = { option, onClick }
  const draw = useCallback(() => {
    const el = box.current,
      c = chart.current
    if (!c || !el?.clientWidth || !el.clientHeight) return // no size yet: the observer below draws later
    if (c.getWidth() !== el.clientWidth || c.getHeight() !== el.clientHeight) c.resize()
    const now = latest.current.option,
      picture = typeof now === 'function' ? now(el.clientWidth) : now
    const signature = JSON.stringify(picture) // same picture: do not redraw
    if (signature === drawn.current) return
    drawn.current = signature
    c.setOption(picture, { notMerge: true })
  }, [])
  useEffect(() => {
    const c = echarts.init(box.current!, null, { renderer: 'svg' })
    chart.current = c
    drawn.current = ''
    c.on('click', (p) => latest.current.onClick?.(p as unknown as Params))
    const watch = new ResizeObserver(draw)
    watch.observe(box.current!)
    return () => {
      watch.disconnect()
      c.dispose()
      chart.current = null
    }
  }, [draw])
  useEffect(draw)
  return (
    <div className="relative flex-1" style={{ minHeight: height, maxHeight: height * 1.6 }}>
      <div
        ref={box}
        role="img"
        aria-label={`${label}: chart. The button "Show the numbers" gives the same data as a table.`}
        className="absolute inset-0"
        style={{ cursor: onClick ? 'pointer' : undefined }}
        data-chart
      />
    </div>
  )
}

export interface View {
  columns: { key: string; label: string; format?: Format }[]
  rows: Row[]
}
export interface Frame {
  title: string
  sub?: ReactNode
  right?: ReactNode
  height?: number
  className?: string
  children?: ReactNode
  bare?: boolean
}

/** Card with a chart and the same numbers as a table. */
function Framed({
  title,
  sub,
  right,
  height = 280,
  className,
  children,
  bare,
  option,
  view,
  onClick,
  empty,
}: Frame & { option: Drawing; view: View; onClick?: (p: Params) => void; empty?: boolean }) {
  const [asTable, setAsTable] = useState(false)
  const Icon = asTable ? BarChart3 : Table2
  const toggle = (
    <button
      type="button"
      className="btn px-2"
      aria-pressed={asTable}
      title={asTable ? 'Show the chart' : 'Show the numbers'}
      aria-label={asTable ? `Show the chart: ${title}` : `Show the numbers: ${title}`}
      onClick={() => setAsTable(!asTable)}
    >
      <Icon size={15} aria-hidden />
    </button>
  )
  const body = (
    <>
      {empty ? (
        <Empty />
      ) : asTable ? (
        <Table
          name={title}
          columns={view.columns as Column<Row>[]}
          rows={view.rows}
          id={(r) => view.rows.indexOf(r)}
          page={14}
        />
      ) : (
        <EChart option={option} height={height} label={title} onClick={onClick} />
      )}
      {children}
    </>
  )
  if (bare)
    return (
      <div className={className}>
        <div className="mb-2 flex items-start justify-between gap-3">
          <div>
            <h3 className="font-semibold">{title}</h3>
            {sub && <p className="text-[12.5px] text-ink2">{sub}</p>}
          </div>
          <div className="flex items-center gap-2">
            {right}
            {toggle}
          </div>
        </div>
        {body}
      </div>
    )
  return (
    <Card
      title={title}
      sub={sub}
      right={
        <>
          {right}
          {toggle}
        </>
      }
      className={className}
    >
      {body}
    </Card>
  )
}

export interface Series {
  name: string
  data: (number | null)[]
  color?: Color
  type?: 'line' | 'bar'
  dash?: boolean
  light?: boolean
  endLabel?: boolean
}

/** Values over time or over an ordered scale. One axis: all series share the unit. */
export function TrendChart({
  x,
  months = true,
  series,
  format,
  marks = [],
  band,
  from,
  zero = false,
  xName,
  xFormat,
  smooth = false,
  ...frame
}: Frame & {
  x: string[]
  months?: boolean
  series: Series[]
  format: Format
  marks?: { value: number; label: string; axis?: 'x' | 'y' }[]
  band?: {
    name: string
    low: (number | null)[]
    high: (number | null)[]
    light?: { low: (number | null)[]; high: (number | null)[]; name: string }
  }
  from?: number
  zero?: boolean
  xName?: string
  xFormat?: (v: string) => string
  smooth?: boolean
}) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const label = xFormat ?? (months ? monthShort : (v: string) => v)
  const color = (s: Series, i: number) => (s.color ? t[s.color] : t.series[i])
  const hasBars = series.some((s) => s.type === 'bar')
  const option = useMemo<Drawing>(() => {
    const areas = band ? [band, ...(band.light ? [{ ...band.light, light: undefined }] : [])] : []
    return (width) => ({
      ...base(t),
      grid: grid({
        top:
          (series.length > 1 || band ? 34 : 12) +
          legendRows(
            [...series, ...areas].map((s) => s.name),
            narrow && (series.length > 1 || Boolean(band)),
          ),
        right: series.some((s) => s.endLabel) ? 70 : 14,
      }),
      ...(series.length > 1 || band
        ? { legend: legend(t, { data: [...series.map((s) => s.name), ...areas.map((a) => a.name)] }) }
        : {}),
      xAxis: nameAxis(t, x, {
        boundaryGap: hasBars,
        axisLabel: {
          color: t.ink3,
          fontSize: 11.5,
          formatter: label,
          ...(months ? { customValues: monthLabels(x.length, width) } : { hideOverlap: true, alignMaxLabel: 'right' }),
        },
        ...(xName ? { name: xName, nameLocation: 'middle', nameGap: 26, nameTextStyle: { color: t.ink2 } } : {}),
      }),
      yAxis: valueAxis(t, format, { scale: !zero && !hasBars, ...(from != null ? { min: from } : {}) }),
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'axis',
        axisPointer: {
          type: hasBars ? 'shadow' : 'line',
          lineStyle: { color: t.axis, width: 1 },
          shadowStyle: { color: t.dark ? 'rgba(255,255,255,.05)' : 'rgba(16,33,58,.05)' },
        },
        formatter: (ps: Params[]) => {
          const i = ps[0].dataIndex
          const rows: [string | null, string, string][] = series
            .map((s, k) => [color(s, k), s.name, fmt(s.data[i], format)] as [string, string, string])
            .filter((r) => r[2] !== '–')
          areas.forEach(
            (a) =>
              a.low[i] != null && rows.push([null, a.name, `${fmt(a.low[i], format)} to ${fmt(a.high[i], format)}`]),
          )
          return tip(months ? month(x[i]) : label(x[i]), rows)
        },
      },
      series: [
        ...areas.flatMap((a, k) => [
          {
            type: 'line',
            name: `${a.name} low`,
            stack: `band${k}`,
            data: a.low,
            symbol: 'none',
            lineStyle: { opacity: 0 },
            silent: true,
            z: 1,
          },
          {
            type: 'line',
            name: a.name,
            stack: `band${k}`,
            data: a.low.map((v, i) => (v == null || a.high[i] == null ? null : a.high[i]! - v)),
            symbol: 'none',
            lineStyle: { opacity: 0 },
            itemStyle: { color: t.s1, opacity: k ? 0.12 : 0.26 },
            areaStyle: { color: t.s1, opacity: k ? 0.1 : 0.2 },
            silent: true,
            z: 1,
          },
        ]),
        ...series.map((s, i) => ({
          name: s.name,
          type: s.type ?? 'line',
          data: s.data,
          z: s.type === 'bar' ? 2 : 3,
          smooth: smooth ? 0.2 : false,
          connectNulls: false,
          ...(s.type === 'bar'
            ? { barMaxWidth: 24, barCategoryGap: '30%', itemStyle: { color: color(s, i), borderRadius: [4, 4, 0, 0] } }
            : {
                symbol: 'circle',
                symbolSize: 8,
                showSymbol: false,
                itemStyle: { color: color(s, i), borderColor: t.card, borderWidth: 2 },
                lineStyle: {
                  color: color(s, i),
                  width: 2,
                  type: s.dash ? [6, 4] : 'solid',
                  cap: 'round',
                  join: 'round',
                },
              }),
          ...(s.endLabel ? { endLabel: { show: true, formatter: s.name, color: t.ink2, fontSize: 11.5 } } : {}),
          ...(i === 0 && marks.length ? { markLine: refLine(t, marks) } : {}),
        })),
      ],
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, x, series, band, marks, format, from, zero, narrow])
  const view: View = {
    columns: [
      { key: 'x', label: months ? 'Month' : (xName ?? ''), format: months ? 'month' : 'text' },
      ...series.map((s) => ({ key: s.name, label: s.name, format })),
      ...(band
        ? [
            { key: 'low', label: `${band.name}: low`, format },
            { key: 'high', label: `${band.name}: high`, format },
          ]
        : []),
    ],
    rows: x.map((v, i) => ({
      x: months ? v : label(v),
      ...Object.fromEntries(series.map((s) => [s.name, s.data[i]])),
      ...(band ? { low: band.low[i], high: band.high[i] } : {}),
    })),
  }
  return <Framed {...frame} option={option} view={view} empty={x.length === 0} />
}

/** Ranked horizontal bars with the value at the end. With `diverging`, positive and negative values get two colors. */
export function BarList<T extends object>({
  rows,
  name,
  value,
  format,
  color = 's1',
  diverging,
  onSelect,
  highlight,
  range,
  extra = [],
  marks = [],
  max,
  ...frame
}: Frame & {
  max?: number
  rows: T[]
  name: keyof T & string
  value: keyof T & string
  format: Format
  color?: Color
  diverging?: boolean
  onSelect?: (row: T) => void
  highlight?: (row: T) => boolean
  range?: [keyof T & string, keyof T & string]
  extra?: { key: keyof T & string; label: string; format: Format }[]
  marks?: { value: number; label: string }[]
}) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const height = frame.height ?? Math.max(rows.length * 30 + 34, 120)
  const option = useMemo<Option>(() => {
    const of = (r: T, k: keyof T) => Number(r[k] ?? 0)
    const negative = rows.some((r) => of(r, value) < 0)
    return {
      ...base(t),
      grid: grid({ right: 58, left: negative ? 8 : 2, top: marks.length ? 22 : 4 }),
      xAxis: valueAxis(t, format, {
        splitNumber: 3,
        max,
        interval: max && max / 5,
        ...(negative ? { boundaryGap: narrow ? ['45%', '20%'] : ['12%', 0] } : {}),
        axisLabel: { color: t.ink3, formatter: axis(format), fontSize: 11.5, hideOverlap: true },
      }),
      yAxis: nameAxis(
        t,
        rows.map((r) => String(r[name])),
        {
          inverse: true,
          axisLabel: { color: t.ink, fontSize: 12, width: narrow ? 130 : 190, overflow: 'truncate' },
          axisLine: { show: !negative, lineStyle: { color: t.axis } },
        },
      ),
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'item',
        formatter: (p: Params) => {
          const r = rows[p.dataIndex]
          return tip(String(r[name]), [
            [null, 'Value', fmt(r[value], format)],
            ...(range
              ? [
                  [null, 'Likely range', `${fmt(r[range[0]], format)} to ${fmt(r[range[1]], format)}`] as [
                    null,
                    string,
                    string,
                  ],
                ]
              : []),
            ...extra.map((e) => [null, e.label, fmt(r[e.key], e.format)] as [null, string, string]),
          ])
        },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 18,
          barCategoryGap: '35%',
          ...(marks.length
            ? {
                markLine: refLine(
                  t,
                  marks.map((m) => ({ ...m, axis: 'x' as const })),
                  'start',
                ),
              }
            : {}),
          data: rows.map((r) => {
            const v = of(r, value)
            return {
              value: v,
              itemStyle: {
                color: diverging ? (v < 0 ? t.s5 : t.s1) : highlight && !highlight(r) ? t.muted : t[color],
                borderRadius: v < 0 ? [4, 0, 0, 4] : [0, 4, 4, 0],
              },
              label: {
                show: true,
                position: v < 0 ? 'left' : 'right',
                color: t.ink,
                fontSize: 12,
                formatter: fmt(v, format),
              },
            }
          }),
        },
      ],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, rows, name, value, format, color, diverging, narrow])
  const view: View = {
    columns: [
      { key: name, label: 'Name' },
      { key: value, label: 'Value', format },
      ...(range
        ? [
            { key: range[0], label: 'Low', format },
            { key: range[1], label: 'High', format },
          ]
        : []),
      ...extra,
    ],
    rows: rows as Row[],
  }
  return (
    <Framed
      {...frame}
      height={height}
      option={option}
      view={view}
      empty={rows.length === 0}
      onClick={onSelect && ((p) => onSelect(rows[p.dataIndex]))}
    />
  )
}

export interface Step {
  label: string
  value: number
  kind: 'total' | 'step'
}
/** Waterfall. `from` cuts the axis so small steps stay visible; the subtitle must then say so. Many steps or a small screen: drawn sideways. */
export function Waterfall({
  steps,
  format,
  from = 0,
  costsAreNeutral,
  list = false,
  ...frame
}: Frame & { steps: Step[]; format: Format; from?: number; costsAreNeutral?: boolean; list?: boolean }) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const sideways = list || narrow || steps.length > 12
  const option = useMemo<Option>(() => {
    let run = 0
    const bars = steps.map((s) => {
      const start = s.kind === 'total' ? 0 : run
      run = s.kind === 'total' ? s.value : run + s.value
      return { low: Math.min(start, run), high: Math.max(start, run), end: run }
    })
    const fill = (s: Step) => (s.kind === 'total' ? t.s2 : s.value >= 0 ? t.s1 : costsAreNeutral ? t.muted : t.s5)
    return {
      ...base(t),
      grid: grid(sideways ? { top: 4, right: 62 } : { top: 24, bottom: 4 }),
      ...(sideways
        ? {
            xAxis: valueAxis(t, format, {
              min: from,
              splitNumber: narrow ? 3 : 6,
              axisLabel: { color: t.ink3, formatter: axis(format), fontSize: 11.5, hideOverlap: true },
            }),
            yAxis: nameAxis(
              t,
              steps.map((s) => s.label),
              {
                inverse: true,
                axisLabel: { color: t.ink, fontSize: 12, width: narrow ? 104 : 170, overflow: 'truncate' },
              },
            ),
          }
        : {
            xAxis: nameAxis(
              t,
              steps.map((s) => s.label),
              {
                axisLabel: { color: t.ink2, fontSize: 11.5, interval: 0, width: 84, overflow: 'break', lineHeight: 14 },
              },
            ),
            yAxis: valueAxis(t, format, { min: from }),
          }),
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'axis',
        axisPointer: {
          type: 'shadow',
          shadowStyle: { color: t.dark ? 'rgba(255,255,255,.05)' : 'rgba(16,33,58,.05)' },
        },
        formatter: (ps: Params[]) => {
          const i = ps[0].dataIndex
          return tip(steps[i].label, [
            [fill(steps[i]), steps[i].kind === 'total' ? 'Total' : 'Change', fmt(steps[i].value, format)],
            ...(steps[i].kind === 'step'
              ? [[null, 'Running total', fmt(bars[i].end, format)] as [null, string, string]]
              : []),
          ])
        },
      },
      series: [
        {
          type: 'bar',
          stack: 'w',
          silent: true,
          itemStyle: { color: 'transparent' },
          data: bars.map((b) => Math.max(b.low, from)),
          barMaxWidth: sideways ? 18 : 44,
          barCategoryGap: '25%',
          animation: false,
        },
        {
          type: 'bar',
          stack: 'w',
          barMaxWidth: sideways ? 18 : 44,
          data: steps.map((s, i) => ({
            value: bars[i].high - Math.max(bars[i].low, from),
            itemStyle: {
              color: fill(s),
              borderRadius: s.kind !== 'total' ? 3 : sideways ? [0, 4, 4, 0] : [4, 4, 0, 0],
            },
            label: {
              show: true,
              position: sideways ? 'right' : 'top',
              color: t.ink,
              fontSize: 11.5,
              formatter: fmt(s.value, format),
            },
          })),
        },
      ],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, steps, from, format, narrow, list])
  return (
    <Framed
      {...frame}
      height={sideways ? steps.length * 26 + 30 : frame.height}
      option={option}
      view={{
        columns: [
          { key: 'label', label: 'Step' },
          { key: 'value', label: 'Amount', format },
        ],
        rows: steps as unknown as Row[],
      }}
      empty={steps.length === 0}
    />
  )
}

export interface Dots {
  name: string
  color: Color
  points: { x: number; y: number; size?: number; label: string; id: string | number }[]
}
export function Scatter({
  groups,
  xFormat,
  yFormat,
  xName,
  yName,
  sizeName,
  marks = [],
  log,
  onSelect,
  labels = [],
  ...frame
}: Frame & {
  groups: Dots[]
  xFormat: Format
  yFormat: Format
  xName: string
  yName: string
  sizeName?: string
  marks?: { value: number; label: string; axis: 'x' | 'y' }[]
  log?: boolean
  onSelect?: (id: string | number) => void
  labels?: (string | number)[]
}) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const option = useMemo<Option>(() => {
    const largest = Math.max(...groups.flatMap((g) => g.points.map((p) => p.size ?? 0)), 1)
    return {
      ...base(t),
      grid: grid({
        top:
          groups.length > 1
            ? 46 +
              legendRows(
                groups.map((g) => g.name),
                narrow,
              )
            : 18,
        left: 6,
      }),
      ...(groups.length > 1 ? { legend: legend(t, { icon: 'circle', itemWidth: 9, itemHeight: 9 }) } : {}),
      xAxis: valueAxis(t, xFormat, {
        type: log ? 'log' : 'value',
        scale: true,
        name: xName,
        nameLocation: 'middle',
        nameGap: 28,
        nameTextStyle: { color: t.ink2 },
        axisLine: { show: true, onZero: false, lineStyle: { color: t.axis } },
        splitLine: { show: false },
      }),
      yAxis: valueAxis(t, yFormat, {
        scale: true,
        axisLine: { show: false, onZero: false },
        name: yName,
        nameLocation: 'end',
        nameGap: 8,
        nameTextStyle: { color: t.ink2, align: 'left', padding: [0, 0, 0, -34] },
      }),
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'item',
        formatter: (p: Params) => {
          const d = (p.data as { point: Dots['points'][0] }).point
          return tip(
            d.label,
            [
              [null, xName, fmt(d.x, xFormat)],
              [null, yName, fmt(d.y, yFormat)],
              ...(sizeName ? [[null, sizeName, fmt(d.size, 'usd')] as [null, string, string]] : []),
            ],
            groups.length > 1 ? p.seriesName : '',
          )
        },
      },
      series: groups.map((g, i) => ({
        type: 'scatter',
        name: g.name,
        labelLayout: { hideOverlap: true },
        itemStyle: {
          color: t[g.color],
          opacity: g.color === 'muted' ? 0.55 : 0.88,
          borderColor: t.card,
          borderWidth: 1,
        },
        z: g.color === 'muted' ? 2 : 3,
        data: g.points.map((p) => ({
          value: [p.x, p.y],
          point: p,
          symbolSize: p.size == null ? 8 : 9 + 34 * Math.sqrt(p.size / largest),
          label: {
            show: !narrow && labels.includes(p.id),
            formatter: String(p.id),
            position: 'top',
            distance: 3,
            color: t.ink,
            fontSize: 11,
            ...halo(t),
          },
        })),
        ...(i === 0 && marks.length ? { markLine: refLine(t, marks) } : {}),
      })),
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, groups, marks, labels, narrow])
  const rows = groups.flatMap((g) => g.points.map((p) => ({ group: g.name, ...p })))
  return (
    <Framed
      {...frame}
      option={option}
      empty={rows.length === 0}
      onClick={onSelect && ((p) => onSelect((p.data as { point: { id: string | number } }).point.id))}
      view={{
        columns: [
          { key: 'label', label: 'Name' },
          ...(groups.length > 1 ? [{ key: 'group', label: 'Group' }] : []),
          { key: 'x', label: xName, format: xFormat },
          { key: 'y', label: yName, format: yFormat },
          ...(sizeName ? [{ key: 'size', label: sizeName, format: 'usd' as Format }] : []),
        ],
        rows,
      }}
    />
  )
}

export function Heatmap({
  x,
  y,
  values,
  format,
  name,
  ...frame
}: Frame & { x: string[]; y: string[]; values: (number | null)[][]; format: Format; name: string }) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const option = useMemo<Option>(() => {
    const flat = values.flat().filter((v): v is number => v != null)
    return {
      ...base(t),
      grid: grid({ top: 4, bottom: 44 }),
      xAxis: nameAxis(t, x, {
        axisLine: { show: false },
        axisLabel: {
          color: t.ink2,
          fontSize: 11.5,
          interval: 0,
          formatter: (v: string) => (narrow ? v.slice(0, 1) : v),
        },
      }),
      yAxis: nameAxis(t, y, { inverse: true, axisLine: { show: false } }),
      visualMap: {
        type: 'continuous',
        min: Math.min(...flat),
        max: Math.max(...flat),
        orient: 'horizontal',
        left: 'center',
        bottom: 0,
        itemWidth: 10,
        itemHeight: 150,
        calculable: false,
        inRange: { color: t.seq },
        text: [
          compact(Math.max(...flat), format.startsWith('usd')),
          compact(Math.min(...flat), format.startsWith('usd')),
        ],
        textStyle: { color: t.ink2, fontSize: 11.5 },
      },
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'item',
        formatter: (p: Params) => {
          const [i, j, v] = p.value as number[]
          return tip(`${x[i]} ${y[j]}`, [[null, name, fmt(v, format)]])
        },
      },
      series: [
        {
          type: 'heatmap',
          data: values.flatMap((r, j) => r.map((v, i) => [i, j, v ?? '-'])),
          itemStyle: { borderColor: t.card, borderWidth: 2, borderRadius: 4 },
          emphasis: { itemStyle: { borderColor: t.ink } },
        },
      ],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, values, format, narrow])
  return (
    <Framed
      {...frame}
      option={option}
      view={{
        columns: [{ key: 'y', label: '' }, ...x.map((v) => ({ key: v, label: v, format }))],
        rows: y.map((v, j) => ({ y: v, ...Object.fromEntries(x.map((k, i) => [k, values[j][i]])) })),
      }}
    />
  )
}

const topology = atlas as unknown as Topology<{ states: GeometryCollection<{ name: string }> }>
const shapes = feature(topology, topology.objects.states)
let mapReady = false
function registerMap(states: Meta['states']) {
  if (mapReady) return
  const code = Object.fromEntries(states.map((s) => [s.fips, s.state]))
  const features = shapes.features
    .filter((f) => code[String(f.id)])
    .map((f) => ({ ...f, properties: { name: code[String(f.id)] } }))
  echarts.registerMap('us', { type: 'FeatureCollection', features } as never)
  mapReady = true
}

/** US map. Sequential colors for amounts, two-sided colors around zero (or `middle`) for changes. */
export function UsMap({
  states,
  values,
  format,
  name,
  middle,
  selected,
  onSelect,
  details,
  ...frame
}: Frame & {
  states: Meta['states']
  values: Record<string, number | null>
  format: Format
  name: string
  middle?: number
  selected?: string | null
  onSelect?: (state: string) => void
  details?: (state: string) => [string, string][]
}) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  registerMap(states)
  const names = useMemo(() => Object.fromEntries(states.map((s) => [s.state, s.state_name])), [states])
  const option = useMemo<Option>(() => {
    const flat = Object.values(values)
      .filter((v): v is number => v != null)
      .sort((a, b) => a - b)
    const reach =
      middle == null
        ? 0
        : Math.max(
            Math.abs(flat[Math.floor(flat.length * 0.04)] - middle),
            Math.abs(flat[Math.floor(flat.length * 0.96)] - middle),
          )
    const [lo, hi] = middle == null ? [flat[0] ?? 0, flat[flat.length - 1] ?? 1] : [middle - reach, middle + reach]
    const end = (v: number) => axis(format)(format === 'num' ? Math.round(v) : v)
    return {
      ...base(t),
      visualMap: {
        type: 'continuous',
        min: lo,
        max: hi,
        orient: 'horizontal',
        left: 0,
        bottom: 0,
        itemWidth: 10,
        itemHeight: 130,
        calculable: false,
        text: [
          `${middle != null && flat[flat.length - 1] > hi ? '≥ ' : ''}${end(hi)}`,
          `${middle != null && flat[0] < lo ? '≤ ' : ''}${end(lo)}`,
        ],
        inRange: { color: middle == null ? t.seq : t.div },
        textStyle: { color: t.ink2, fontSize: 11.5 },
      },
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'item',
        formatter: (p: Params) =>
          tip(names[p.name] ?? p.name, [
            [null, name, fmt(values[p.name], format)],
            ...(details?.(p.name) ?? []).map(([a, b]) => [null, a, b] as [null, string, string]),
          ]),
      },
      series: [
        {
          type: 'map',
          map: 'us',
          projection: { project: (p: number[]) => p, unproject: (p: number[]) => p },
          left: 0,
          right: 0,
          top: 2,
          bottom: 36,
          preserveAspect: 'contain',
          aspectScale: 1,
          selectedMode: false,
          label: { show: false },
          itemStyle: { borderColor: t.card, borderWidth: 1.2, areaColor: t.soft },
          emphasis: {
            label: { show: false },
            itemStyle: { borderColor: t.ink, borderWidth: 1.6, areaColor: 'inherit' },
          },
          data: states.map((s) => ({
            name: s.state,
            value: values[s.state] ?? NaN,
            ...(selected === s.state ? { itemStyle: { borderColor: t.ink, borderWidth: 2.4 } } : {}),
          })),
        },
      ],
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, values, format, selected, name])
  return (
    <Framed
      {...frame}
      height={frame.height ?? (narrow ? 230 : 380)}
      option={option}
      onClick={onSelect && ((p) => p.name && onSelect(p.name))}
      view={{
        columns: [
          { key: 'name', label: 'State' },
          { key: 'region', label: 'Region' },
          { key: 'value', label: name, format },
        ],
        rows: states.map((s) => ({ name: s.state_name, region: s.region, value: values[s.state] })),
      }}
    />
  )
}

/** Effect of a low and a high value of each input on one result, around the base case. */
export function Tornado({
  rows,
  base: center,
  format,
  lowName,
  highName,
  name,
  ...frame
}: Frame & {
  rows: { label: string; low: number; high: number; low_text: string; high_text: string }[]
  base: number
  format: Format
  lowName: string
  highName: string
  name: string
}) {
  const { tokens: t } = useTheme()
  const narrow = useNarrow()
  const option = useMemo<Option>(() => {
    // bars start at the base case, so the axis runs relative to it; the labels show round absolute values
    const all = rows.flatMap((r) => [r.low, r.high]),
      step = niceStep(Math.max(...all) - Math.min(...all), narrow ? 3 : 6)
    const first = Math.floor(Math.min(...all) / step),
      last = Math.ceil(Math.max(...all) / step)
    const customValues = Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step - center)
    return {
      ...base(t),
      grid: grid({ top: 54, right: 18 }),
      legend: legend(t),
      xAxis: valueAxis(t, format, {
        min: customValues[0],
        max: customValues[customValues.length - 1],
        axisTick: { show: false, customValues },
        axisLabel: { customValues, color: t.ink3, fontSize: 11.5, formatter: (v: number) => axis(format)(v + center) },
      }),
      yAxis: nameAxis(
        t,
        rows.map((r) => r.label),
        {
          inverse: true,
          axisLine: { show: false },
          axisLabel: { color: t.ink, fontSize: 12, width: narrow ? 120 : 210, overflow: 'truncate' },
        },
      ),
      tooltip: {
        ...(base(t).tooltip as object),
        trigger: 'axis',
        axisPointer: {
          type: 'shadow',
          shadowStyle: { color: t.dark ? 'rgba(255,255,255,.05)' : 'rgba(16,33,58,.05)' },
        },
        formatter: (ps: Params[]) => {
          const r = rows[ps[0].dataIndex]
          return tip(
            r.label,
            [
              [t.s5, r.low_text, fmt(r.low, format)],
              [t.s1, r.high_text, fmt(r.high, format)],
            ],
            `Base case: ${fmt(center, format)}`,
          )
        },
      },
      series: (
        [
          ['low', lowName, t.s5],
          ['high', highName, t.s1],
        ] as const
      ).map(([k, title, color], i) => ({
        type: 'bar',
        stack: 't',
        name: title,
        barMaxWidth: 18,
        itemStyle: { color },
        ...(i
          ? {}
          : { markLine: refLine(t, [{ value: 0, label: `Base case ${fmt(center, format)}`, axis: 'x' }], 'start') }),
        data: rows.map((r) => ({
          value: r[k] - center,
          itemStyle: { color, borderRadius: r[k] < center ? [4, 0, 0, 4] : [0, 4, 4, 0] },
        })),
      })),
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, rows, center, format, narrow])
  return (
    <Framed
      {...frame}
      height={frame.height ?? rows.length * 30 + 90}
      option={option}
      view={{
        columns: [
          { key: 'label', label: 'Input' },
          { key: 'low_text', label: lowName },
          { key: 'low', label: name, format },
          { key: 'high_text', label: highName },
          { key: 'high', label: name, format },
        ],
        rows,
      }}
    />
  )
}
