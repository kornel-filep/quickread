import { useState } from "react"

import { tick } from "./time"

export type Point = { t: number; y: number; series: string; source: SourceId; passed?: boolean | null; note: string }
export type Bar = { op: string; bar: number }

/** Where a ledger record came from, drawn as the marker's shape (specs/021-history-chart-clarity, data-model.md Source). */
export const SOURCES = [
  { id: "live", label: "Production", detail: "live judge, owner feedback, agent checks", shape: "diamond" },
  { id: "ci", label: "Main", detail: "evals after each deploy", shape: "square" },
  { id: "qa", label: "Manual", detail: "QA run tool", shape: "circle" },
  { id: "other", label: "Other source", detail: "", shape: "triangle" },
] as const
export type SourceId = (typeof SOURCES)[number]["id"]
const SOURCE = Object.fromEntries(SOURCES.map((s) => [s.id, s])) as Record<SourceId, (typeof SOURCES)[number]>
export const sourceOf = (s: string | null): SourceId => (s === "live" || s === "ci" || s === "qa" ? s : "other")
export const sourceLabel = (id: SourceId) => (SOURCE[id].detail ? `${SOURCE[id].label} (${SOURCE[id].detail})` : SOURCE[id].label)

/** SVG path for a marker of `shape` centred on (x, y); every shape covers about the same area. */
export function marker(shape: (typeof SOURCES)[number]["shape"], x: number, y: number, r = 4.5) {
  if (shape === "square") return `M${x - r * 0.9},${y - r * 0.9}h${r * 1.8}v${r * 1.8}h${-r * 1.8}Z`
  if (shape === "diamond") return `M${x},${y - r * 1.25}L${x + r * 1.25},${y}L${x},${y + r * 1.25}L${x - r * 1.25},${y}Z`
  if (shape === "triangle") return `M${x},${y - r * 1.2}L${x + r * 1.15},${y + r * 0.8}L${x - r * 1.15},${y + r * 0.8}Z`
  return `M${x - r},${y}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`
}

export function SourceGlyph({ id }: { id: SourceId }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className="shrink-0">
      <path d={marker(SOURCE[id].shape, 6, 6, 4)} fill="currentColor" />
    </svg>
  )
}

/** Highlighted models, in pick order, each holding one of the three palette slots (data-model.md Model picks). A model
 * keeps its slot while highlighted; a fourth pick replaces the earliest one and takes its slot. */
export type Pick = { model: string; slot: number }
export function togglePick(picks: Pick[], model: string): Pick[] {
  if (picks.some((p) => p.model === model)) return picks.filter((p) => p.model !== model)
  if (picks.length < 3) return [...picks, { model, slot: [0, 1, 2].find((s) => !picks.some((p) => p.slot === s))! }]
  return [...picks.slice(1), { model, slot: picks[0].slot }]
}

const round = (v: number) => Number(v.toFixed(10)) // 0.6000000000000001 -> 0.6

/** A y-axis fitted to `values` with about three rounded steps (research.md R2). Values all in 0..1 never get an axis
 * beyond 0..1; equal values start at zero (nothing to zoom into). `zoomed`: the axis leaves zero out. */
export function domain(values: number[]) {
  let [lo, hi] = [Math.min(...values), Math.max(...values)]
  if (lo === hi) [lo, hi] = [Math.min(0, lo), Math.max(hi, Math.min(0, lo) + 1)]
  const raw = (hi - lo) / 3
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].find((s) => s * mag >= raw)! * mag
  let [a, b] = [round(Math.floor(round(lo / step)) * step), round(Math.ceil(round(hi / step)) * step)]
  if (lo >= 0 && hi <= 1) [a, b] = [Math.max(a, 0), Math.min(b, 1)]
  const ticks: number[] = []
  for (let v = a; v <= b + step / 1e6; v = round(v + step)) ticks.push(v)
  return { lo: a, hi: b, ticks, zoomed: a > 0 || b < 0 }
}

const W = 320
const H = 140
const PAD = { l: 34, r: 10, t: 10, b: 26 }

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 })
// 10000 and up as "600K": the y-axis gutter fits about five characters (.specify/bugs/qa-history-axis-labels-clipped)
const fmt = (v: number) =>
  Math.abs(v) >= 10_000 ? compact.format(v) : Math.abs(v) >= 10 || Number.isInteger(v) ? String(Math.round(v * 10) / 10) : String(round(v))
export const OPS: Record<string, string> = { ">=": "≥", "<=": "≤", "==": "=" }

/** A small chart of one metric: fitted y-axis (marked when zoomed), the bar as a dashed line, one shape per source, a
 * line per coloured series, grey context dots for the rest, hollow marks for a missed bar, a tooltip on hover or focus.
 * `byRun`: each distinct time gets its own evenly spaced column; otherwise x is time. `daily`: labels show the date only. */
export default function Trend({
  title,
  points,
  colors,
  bar,
  byRun = false,
  daily = false,
}: {
  title: string
  points: Point[]
  colors: Record<string, string>
  bar?: Bar | null
  byRun?: boolean
  daily?: boolean
}) {
  const [hover, setHover] = useState<number | null>(null)
  if (!points.length) return null
  const slots = [...new Set(points.map((p) => p.t))].sort((a, b) => a - b)
  const [t0, t1] = [slots[0], slots[slots.length - 1]]
  const d = domain([...points.map((p) => p.y), ...(bar ? [bar.bar] : [])])
  const plotW = W - PAD.l - PAD.r
  const x = (t: number) =>
    byRun ? PAD.l + ((slots.indexOf(t) + 0.5) / slots.length) * plotW : t1 === t0 ? PAD.l + plotW / 2 : PAD.l + ((t - t0) / (t1 - t0)) * plotW
  const y = (v: number) => PAD.t + (1 - (v - d.lo) / (d.hi - d.lo)) * (H - PAD.t - PAD.b)
  const base = H - PAD.b
  const shown = hover === null ? null : points[hover]
  const sources = SOURCES.filter((s) => points.some((p) => p.source === s.id))
  // context (uncoloured) marks first, so coloured series sit on top
  const order = points.map((_, i) => i).sort((i, j) => Number(points[i].series in colors) - Number(points[j].series in colors))

  return (
    <figure className="relative min-w-0 rounded-xl border bg-card p-3">
      <figcaption className="mb-1 grid gap-0.5">
        <span className="text-sm font-medium">{title}</span>
        <span className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs text-muted-foreground">
          {sources.map((s) => (
            <span key={s.id} className="flex items-center gap-1">
              <SourceGlyph id={s.id} />
              {s.label}
            </span>
          ))}
          {byRun && <span>{slots.length === 1 ? "1 run" : `${slots.length} runs`}</span>}
          {bar && (
            <span>
              bar {OPS[bar.op] ?? bar.op} {fmt(bar.bar)}
            </span>
          )}
          {d.zoomed && (
            <span className="rounded bg-muted px-1 font-medium text-foreground">
              zoomed {fmt(d.lo)}–{fmt(d.hi)}
            </span>
          )}
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${title}: ${points.length} points`}>
        {d.ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} stroke="var(--chart-grid)" />
            <text x={PAD.l - 5} y={y(v) + 3} textAnchor="end" className="fill-muted-foreground text-[9px] tabular-nums">
              {fmt(v)}
            </text>
          </g>
        ))}
        <line x1={PAD.l} x2={PAD.l} y1={PAD.t} y2={base} stroke="var(--muted-foreground)" strokeOpacity={0.4} />
        {d.zoomed && ( // axis break: the scale does not start at zero
          <g stroke="var(--muted-foreground)" strokeWidth={1.25}>
            <line x1={PAD.l - 5} x2={PAD.l + 5} y1={base + 6} y2={base + 2} />
            <line x1={PAD.l - 5} x2={PAD.l + 5} y1={base + 10} y2={base + 6} />
          </g>
        )}
        {bar && (
          <line x1={PAD.l} x2={W - PAD.r} y1={y(bar.bar)} y2={y(bar.bar)} stroke="var(--foreground)" strokeOpacity={0.55} strokeDasharray="4 3" />
        )}
        <text x={PAD.l} y={H - 4} className="fill-muted-foreground text-[9px]">
          {tick(t0, t1 - t0, daily)}
        </text>
        {t1 !== t0 && (
          <text x={W - PAD.r} y={H - 4} textAnchor="end" className="fill-muted-foreground text-[9px]">
            {tick(t1, t1 - t0, daily)}
          </text>
        )}
        {Object.entries(colors).map(([s, color]) => {
          const line = points.filter((p) => p.series === s).sort((a, b) => a.t - b.t)
          return line.length > 1 ? (
            <polyline key={s} points={line.map((p) => `${x(p.t)},${y(p.y)}`).join(" ")} fill="none" stroke={color} strokeWidth={2} strokeOpacity={0.6} />
          ) : null
        })}
        {order.map((i) => {
          const p = points[i]
          const color = colors[p.series] ?? "var(--series-other)"
          const context = !(p.series in colors)
          return (
            <path
              key={i}
              d={marker(SOURCE[p.source].shape, x(p.t), y(p.y), context ? 3.5 : 4.5)}
              fill={p.passed === false ? "var(--card)" : color}
              stroke={p.passed === false ? color : "var(--card)"}
              strokeWidth={p.passed === false ? 1.75 : 2}
              opacity={context ? 0.7 : 1}
              tabIndex={0}
              aria-label={p.note}
              onPointerEnter={() => setHover(i)}
              onPointerLeave={() => setHover(null)}
              onFocus={() => setHover(i)}
              onBlur={() => setHover(null)}
              className="outline-none focus-visible:stroke-ring"
            />
          )
        })}
      </svg>
      {shown && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-10 max-w-64 rounded-md border bg-popover px-2 py-1 text-xs text-popover-foreground shadow-md"
          style={{ left: `${Math.min((x(shown.t) / W) * 100, 60)}%`, top: "3.25rem" }}
        >
          {shown.note}
        </div>
      )}
    </figure>
  )
}
