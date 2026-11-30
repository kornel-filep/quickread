import { CalendarRange, Clock } from "lucide-react"
import { type FormEvent, useState } from "react"

import { useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import { fromInput, type Period, PRESETS, presetPeriod, rangeError, toInput, when, zone } from "./time"
import Trend, { type Point, seriesStyle } from "./Trend"
import type { Config, EvalPoint, History as HistoryData } from "./types"

const INPUT =
  "h-9 rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30"
const short = (sha: string | null) => (sha ? sha.slice(0, 7) : "unknown commit")

function evalNote(e: EvalPoint) {
  const verdict = e.passed === false ? "missed the bar" : e.passed ? "passed" : ""
  return `${e.metric}: ${e.value} ${verdict} · ${when(e.at)} · ${short(e.git_sha)} · ${e.model ?? "no model"}${
    e.judge ? `, judge ${e.judge}` : ""
  } · ${e.source ?? ""}`
}

function byKey<T>(rows: T[], key: (r: T) => string) {
  const out = new Map<string, T[]>()
  for (const r of rows) out.set(key(r), [...(out.get(key(r)) ?? []), r])
  return out
}

function Legend({ models, order }: { models: string[]; order: string[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Models">
      {models.map((m) => {
        const { color, square } = seriesStyle(order, m)
        return (
          <li key={m} className="flex items-center gap-1.5">
            <svg width="10" height="10" aria-hidden="true">
              {square ? <rect x="1" y="1" width="8" height="8" rx="1" fill={color} /> : <circle cx="5" cy="5" r="4" fill={color} />}
            </svg>
            {m}
          </li>
        )
      })}
      <li className="flex items-center gap-1.5">
        <svg width="10" height="10" aria-hidden="true">
          <circle cx="5" cy="5" r="3.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </svg>
        missed its bar
      </li>
    </ul>
  )
}

/** Preset buttons plus a custom range form (specs/020-history-time-ranges). Picking the current preset again refreshes it. */
function PeriodPicker({ period, onChange }: { period: Period; onChange: (p: Period) => void }) {
  const [draft, setDraft] = useState<{ from: string; to: string } | null>(null) // the open custom form
  const [problem, setProblem] = useState<string | null>(null)
  const custom = draft !== null || period.preset === "custom"
  const segment = (on: boolean) =>
    cn("h-7 rounded-md px-3 text-xs", on ? "bg-card text-foreground shadow-sm hover:bg-card dark:bg-secondary dark:hover:bg-secondary" : "text-muted-foreground")

  function apply(e: FormEvent) {
    e.preventDefault()
    const [from, to] = [fromInput(draft!.from), fromInput(draft!.to)]
    const reason = rangeError(from, to)
    setProblem(reason)
    if (reason) return
    setDraft(null)
    onChange({ preset: "custom", from, to })
  }

  return (
    <div className="relative">
      <div role="group" aria-label="Period" className="inline-flex flex-wrap gap-0.5 rounded-lg bg-muted p-1">
        {PRESETS.map((p) => (
          <Button
            key={p.id}
            variant="ghost"
            aria-pressed={!custom && period.preset === p.id}
            aria-label={p.label}
            title={p.label}
            className={segment(!custom && period.preset === p.id)}
            onClick={() => {
              setDraft(null)
              setProblem(null)
              onChange(presetPeriod(p.id))
            }}
          >
            {p.short}
          </Button>
        ))}
        <Button
          variant="ghost"
          aria-pressed={custom}
          aria-expanded={draft !== null}
          className={segment(custom)}
          onClick={() => setDraft(draft ? null : { from: toInput(period.from), to: toInput(period.to) })}
        >
          <CalendarRange />
          Custom
        </Button>
      </div>
      {draft && (
        <form
          onSubmit={apply}
          onKeyDown={(e) => e.key === "Escape" && setDraft(null)}
          aria-label="Custom period"
          className="z-20 mt-2 grid gap-2 rounded-lg border bg-popover p-3 shadow-lg sm:absolute sm:top-full sm:right-0 sm:w-max"
        >
          <div className="flex flex-wrap items-end gap-3">
            <div className="grid gap-1">
              <Label htmlFor="period-from">From</Label>
              <input id="period-from" type="datetime-local" className={INPUT} value={draft.from} onChange={(e) => setDraft({ ...draft, from: e.target.value })} />
            </div>
            <div className="grid gap-1">
              <Label htmlFor="period-to">To</Label>
              <input id="period-to" type="datetime-local" className={INPUT} value={draft.to} onChange={(e) => setDraft({ ...draft, to: e.target.value })} />
            </div>
            <Button type="submit" size="sm" className="h-9">
              Apply
            </Button>
          </div>
          {problem && (
            <p role="alert" className="text-sm text-destructive">
              {problem}
            </p>
          )}
        </form>
      )}
    </div>
  )
}

export default function History() {
  const [period, setPeriod] = useState<Period>(() => presetPeriod("30d"))
  const config = useData<Config>("config")
  const [attempt, setAttempt] = useState(0)
  const range = `from=${new Date(period.from).toISOString()}&to=${new Date(period.to).toISOString()}`
  const { data, error, loading } = useData<HistoryData>(`history?${range}${attempt ? `&retry=${attempt}` : ""}`)
  const span = `${when(period.from)} – ${when(period.to)}`
  const order = config.data?.models ?? []

  const production = byKey(data?.production ?? [], (p) => p.measure)
  const evals = data?.evals ?? []
  const models = [...new Set(evals.map((e) => e.model ?? "no model"))].sort((a, b) => {
    const [i, j] = [order.indexOf(a), order.indexOf(b)]
    return (i < 0 ? 99 : i) - (j < 0 ? 99 : j) || a.localeCompare(b)
  })

  return (
    <div className="grid gap-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-xl font-semibold">Quality over time</h1>
          <p className="text-sm text-muted-foreground">From the quality ledger: every eval run and every production check.</p>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm" aria-label="Shown period">
            <Clock className="size-4 text-muted-foreground" aria-hidden="true" />
            <span className="font-medium tabular-nums">{span}</span>
            <span className="text-xs text-muted-foreground">{zone()}</span>
          </p>
        </div>
        <PeriodPicker
          period={period}
          onChange={(p) => {
            setAttempt(0)
            setPeriod(p)
          }}
        />
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertDescription className="flex flex-wrap items-center gap-3">
            {error}
            <Button variant="outline" size="sm" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}
      {loading && <Skeleton className="h-64 w-full" />}
      {data && !evals.length && !production.size && <p className="text-muted-foreground">No quality records from {span}.</p>}

      {production.size > 0 && (
        <section className="grid gap-3">
          <h2 className="font-semibold">Production, per day</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {[...production].map(([measure, rows]) => (
              <Trend
                key={measure}
                title={measure}
                order={[measure]}
                daily
                points={rows.map((r) => ({ t: Date.parse(r.day), y: r.value, series: measure, note: `${r.day}: ${r.value.toFixed(2)} (${r.n} records)` }))}
              />
            ))}
          </div>
        </section>
      )}

      {(["golden_live", "golden_offline"] as const).map((suite) => {
        const metrics = byKey(
          evals.filter((e) => e.suite === suite),
          (e) => e.metric
        )
        if (!metrics.size) return null
        const live = suite === "golden_live"
        const sectionOrder = live ? order : ["no model"] // offline evals call no model: one series
        return (
          <section key={suite} className="grid gap-3">
            <h2 className="font-semibold">{live ? "Live golden evals (real models)" : "Offline golden evals (no model)"}</h2>
            <Legend models={live ? models.filter((m) => [...metrics.values()].flat().some((e) => e.model === m)) : []} order={order} />
            <div className="grid gap-3 sm:grid-cols-2">
              {[...metrics].map(([metric, rows]) => (
                <Trend
                  key={metric}
                  title={metric}
                  order={sectionOrder}
                  points={rows.map(
                    (e): Point => ({ t: Date.parse(e.at), y: e.value, series: e.model ?? "no model", passed: e.passed, note: evalNote(e) })
                  )}
                />
              ))}
            </div>
          </section>
        )
      })}

      {evals.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">Show eval points as a table</summary>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-muted-foreground">
                <tr>
                  {["Time", "Suite", "Metric", "Value", "Passed", "Model", "Judge", "Commit", "Source"].map((h) => (
                    <th key={h} className="p-1 font-medium">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...evals].reverse().map((e, i) => (
                  <tr key={i} className="border-t">
                    <td className="p-1 whitespace-nowrap">{when(e.at)}</td>
                    <td className="p-1">{e.suite === "golden_live" ? "live" : "offline"}</td>
                    <td className="p-1">{e.metric}</td>
                    <td className="p-1">{e.value}</td>
                    <td className="p-1">{e.passed === null ? "" : e.passed ? "yes" : "no"}</td>
                    <td className="p-1">{e.model}</td>
                    <td className="p-1">{e.judge}</td>
                    <td className="p-1 font-mono">{short(e.git_sha)}</td>
                    <td className="p-1">{e.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  )
}
