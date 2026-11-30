import { useState } from "react"

import { tick } from "./time"

export type Point = { t: number; y: number; series: string; passed?: boolean | null; note: string }

/** Colour and marker per series: the first three get the palette's slots, the rest share "other" with a square marker,
 * so identity never rests on colour alone. */
export function seriesStyle(order: string[], series: string) {
  const i = order.indexOf(series)
  return i >= 0 && i < 3 ? { color: `var(--series-${i + 1})`, square: false } : { color: "var(--series-other)", square: true }
}

const W = 320
const H = 120
const PAD = { l: 34, r: 8, t: 8, b: 20 }

const fmt = (v: number) => (Math.abs(v) >= 10 || Number.isInteger(v) ? String(Math.round(v * 10) / 10) : v.toFixed(2))

/** A small time chart: one line + dots per series, hollow dots for a missed bar, a tooltip on hover or focus.
 * `daily`: each point is a day's value, labelled by its date only. */
export default function Trend({ title, points, order, daily = false }: { title: string; points: Point[]; order: string[]; daily?: boolean }) {
  const [hover, setHover] = useState<number | null>(null)
  if (!points.length) return null
  const ts = points.map((p) => p.t)
  const ys = points.map((p) => p.y)
  const [t0, t1] = [Math.min(...ts), Math.max(...ts)]
  const lo = Math.min(0, ...ys)
  const hi = Math.max(lo + 1, ...ys) // scores live in 0..1; counts and kappa stretch the axis
  const x = (t: number) => (t1 === t0 ? (PAD.l + W - PAD.r) / 2 : PAD.l + ((t - t0) / (t1 - t0)) * (W - PAD.l - PAD.r))
  const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b)
  const series = [...new Set(points.map((p) => p.series))]
  const shown = hover === null ? null : points[hover]

  return (
    <figure className="relative rounded-xl border bg-card p-3">
      <figcaption className="mb-1 text-sm font-medium">{title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${title}: ${points.length} points`}>
        {[lo, hi].map((v) => (
          <g key={v}>
            <line x1={PAD.l} x2={W - PAD.r} y1={y(v)} y2={y(v)} stroke="var(--chart-grid)" />
            <text x={PAD.l - 4} y={y(v) + 3} textAnchor="end" className="fill-muted-foreground text-[9px]">
              {fmt(v)}
            </text>
          </g>
        ))}
        <text x={PAD.l} y={H - 4} className="fill-muted-foreground text-[9px]">
          {tick(t0, t1 - t0, daily)}
        </text>
        {t1 !== t0 && (
          <text x={W - PAD.r} y={H - 4} textAnchor="end" className="fill-muted-foreground text-[9px]">
            {tick(t1, t1 - t0, daily)}
          </text>
        )}
        {series.map((s) => {
          const line = points.filter((p) => p.series === s).sort((a, b) => a.t - b.t)
          const { color } = seriesStyle(order, s)
          return line.length > 1 ? (
            <polyline key={s} points={line.map((p) => `${x(p.t)},${y(p.y)}`).join(" ")} fill="none" stroke={color} strokeWidth={2} strokeOpacity={0.5} />
          ) : null
        })}
        {points.map((p, i) => {
          const { color, square } = seriesStyle(order, p.series)
          const fill = p.passed === false ? "var(--card)" : color
          const common = {
            fill,
            stroke: p.passed === false ? color : "var(--card)",
            strokeWidth: 2,
            tabIndex: 0,
            "aria-label": p.note,
            onPointerEnter: () => setHover(i),
            onPointerLeave: () => setHover(null),
            onFocus: () => setHover(i),
            onBlur: () => setHover(null),
            className: "outline-none focus-visible:stroke-ring",
          }
          return square ? (
            <rect key={i} {...common} x={x(p.t) - 4} y={y(p.y) - 4} width={8} height={8} rx={1} />
          ) : (
            <circle key={i} {...common} cx={x(p.t)} cy={y(p.y)} r={4} />
          )
        })}
      </svg>
      {shown && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-10 max-w-64 rounded-md border bg-popover px-2 py-1 text-xs text-popover-foreground shadow-md"
          style={{ left: `${Math.min((x(shown.t) / W) * 100, 60)}%`, top: "2.25rem" }}
        >
          {shown.note}
        </div>
      )}
    </figure>
  )
}
