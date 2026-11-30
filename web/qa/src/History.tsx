import { CalendarRange, Check, Clock, X } from "lucide-react"
import { type FormEvent, useState } from "react"

import { useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { cn } from "@/lib/utils"

import { fromInput, type Period, PRESETS, presetPeriod, rangeError, toInput, when, zone } from "./time"
import Trend, { type Bar, OPS, type Pick, type Point, SOURCES, SourceGlyph, type SourceId, sourceLabel, sourceOf, togglePick } from "./Trend"
import type { Config, EvalPoint, History as HistoryData } from "./types"

const INPUT =
  "h-9 rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30"
const short = (sha: string | null) => (sha ? sha.slice(0, 7) : "unknown commit")

function evalNote(e: EvalPoint) {
  const verdict = e.passed === false ? "missed the bar" : e.passed ? "passed" : ""
  return `${e.metric}: ${e.value} ${verdict} · ${when(e.at)} · ${short(e.git_sha)} · ${e.model ?? "no model"}${
    e.judge ? `, judge ${e.judge}` : ""
  } · ${sourceLabel(sourceOf(e.source))}`
}

const barText = (b: { op: string | null; bar: number | null }) => (b.op && b.bar !== null ? `${OPS[b.op] ?? b.op} ${b.bar}` : "")

/** The metric's latest known bar in the period: older records carry none, and bars change rarely (research.md R1). */
function latestBar(rows: { metric?: string; op: string | null; bar: number | null }[]): Bar | null {
  const last = [...rows].reverse().find((r) => r.op && r.bar !== null)
  return last && !last.metric?.endsWith("(info)") ? { op: last.op!, bar: last.bar! } : null // info metrics have no target
}

function byKey<T>(rows: T[], key: (r: T) => string) {
  const out = new Map<string, T[]>()
  for (const r of rows) out.set(key(r), [...(out.get(key(r)) ?? []), r])
  return out
}

const TOGGLE = "h-auto gap-1.5 rounded-full px-2.5 py-1 text-xs font-normal aria-[pressed=false]:text-muted-foreground"
const GRID = "grid grid-cols-[repeat(auto-fill,minmax(18rem,1fr))] gap-3"

/** One row that is both the source legend and the source filter, plus the marks every chart shares. */
function SourceFilter({ present, hidden, onToggle }: { present: SourceId[]; hidden: Set<SourceId>; onToggle: (s: SourceId) => void }) {
  return (
    <div className="grid gap-2">
      <div role="group" aria-label="Sources" className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">Sources</span>
        {SOURCES.filter((s) => s.id !== "other" || present.includes("other")).map((s) => {
          const on = !hidden.has(s.id)
          return (
            <Button key={s.id} variant="outline" size="sm" aria-pressed={on} className={TOGGLE} onClick={() => onToggle(s.id)}>
              {on ? <Check aria-hidden="true" /> : <X aria-hidden="true" />}
              <SourceGlyph id={s.id} />
              <span className={cn(!on && "line-through")}>{s.label}</span>
              {s.detail && <span className="text-muted-foreground">{s.detail}</span>}
            </Button>
          )
        })}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="Chart marks">
        <li className="flex items-center gap-1.5">
          <svg width="12" height="12" aria-hidden="true">
            <circle cx="6" cy="6" r="4" fill="none" stroke="currentColor" strokeWidth="1.5" />
          </svg>
          hollow: missed its bar
        </li>
        <li className="flex items-center gap-1.5">
          <svg width="16" height="12" aria-hidden="true">
            <line x1="0" x2="16" y1="6" y2="6" stroke="currentColor" strokeDasharray="4 3" />
          </svg>
          dashed: the bar
        </li>
        <li>zoomed: the y-axis does not start at zero</li>
      </ul>
    </div>
  )
}

/** Model legend as toggles: at most three models in colour, the rest grey context (research.md R5). */
function ModelPicker({ models, picks, onToggle }: { models: string[]; picks: Pick[]; onToggle: (m: string) => void }) {
  return (
    <div role="group" aria-label="Models" className="flex flex-wrap items-center gap-2">
      <span className="text-xs text-muted-foreground">Colour up to three models:</span>
      {models.map((m) => {
        const pick = picks.find((p) => p.model === m)
        return (
          <Button key={m} variant="outline" size="sm" aria-pressed={!!pick} className={TOGGLE} onClick={() => onToggle(m)}>
            <svg width="10" height="10" aria-hidden="true">
              <circle cx="5" cy="5" r="4" fill={pick ? `var(--series-${pick.slot + 1})` : "var(--series-other)"} />
            </svg>
            {m}
          </Button>
        )
      })}
    </div>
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
  const [hidden, setHidden] = useState<Set<SourceId>>(() => new Set())
  const [chosen, setChosen] = useState<Pick[] | null>(null) // null: the first three models
  const range = `from=${new Date(period.from).toISOString()}&to=${new Date(period.to).toISOString()}`
  const { data, error, loading } = useData<HistoryData>(`history?${range}${attempt ? `&retry=${attempt}` : ""}`)
  const span = `${when(period.from)} – ${when(period.to)}`
  const order = config.data?.models ?? []

  const allEvals = data?.evals ?? []
  const present = [...new Set([...allEvals.map((e) => sourceOf(e.source)), ...(data?.production.length ? ["live" as const] : [])])]
  const evals = allEvals.filter((e) => !hidden.has(sourceOf(e.source)))
  const production = byKey(hidden.has("live") ? [] : (data?.production ?? []), (p) => p.measure)
  const models = [...new Set(allEvals.filter((e) => e.suite === "golden_live").map((e) => e.model ?? "no model"))].sort((a, b) => {
    const [i, j] = [order.indexOf(a), order.indexOf(b)]
    return (i < 0 ? 99 : i) - (j < 0 ? 99 : j) || a.localeCompare(b)
  })
  const picks = chosen ?? models.slice(0, 3).map((model, slot) => ({ model, slot }))
  const liveColors = Object.fromEntries(picks.map((p) => [p.model, `var(--series-${p.slot + 1})`]))
  const toggleSource = (id: SourceId) =>
    setHidden((h) => {
      const next = new Set(h)
      if (!next.delete(id)) next.add(id)
      return next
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
      {data && !allEvals.length && !data.production.length && <p className="text-muted-foreground">No quality records from {span}.</p>}
      {present.length > 0 && <SourceFilter present={present} hidden={hidden} onToggle={toggleSource} />}
      {present.length > 0 && !evals.length && !production.size && (
        <p className="text-muted-foreground">Every source with records is turned off. Turn one on under Sources to see its charts.</p>
      )}

      {production.size > 0 && (
        <section className="grid gap-3">
          <h2 className="font-semibold">Production, per day</h2>
          <div className={GRID}>
            {[...production].map(([measure, rows]) => (
              <Trend
                key={measure}
                title={measure}
                colors={{ [measure]: "var(--series-1)" }}
                bar={latestBar(rows)}
                daily
                points={rows.map((r) => ({
                  t: Date.parse(r.day),
                  y: r.value,
                  series: measure,
                  source: "live",
                  note: `${r.day}: ${Number(r.value.toPrecision(3))} (${r.n} records) · ${sourceLabel("live")}`, // 0.0123 USD stays 0.0123
                }))}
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
        const bars = byKey(
          allEvals.filter((e) => e.suite === suite),
          (e) => e.metric
        ) // bars from every source, so hiding one never drops the line
        return (
          <section key={suite} className="grid gap-3">
            <h2 className="font-semibold">{live ? "Live golden evals (real models)" : "Offline golden evals (no model)"}</h2>
            {live && <ModelPicker models={models} picks={picks} onToggle={(m) => setChosen(togglePick(picks, m))} />}
            <div className={GRID}>
              {[...metrics].map(([metric, rows]) => (
                <Trend
                  key={metric}
                  title={metric}
                  colors={live ? liveColors : { "no model": "var(--series-1)" }} // offline evals call no model: one series
                  bar={latestBar(bars.get(metric) ?? [])}
                  byRun
                  points={rows.map(
                    (e): Point => ({
                      t: Date.parse(e.at),
                      y: e.value,
                      series: e.model ?? "no model",
                      source: sourceOf(e.source),
                      passed: e.passed,
                      note: evalNote(e),
                    })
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
                  {["Time", "Suite", "Metric", "Value", "Bar", "Passed", "Model", "Judge", "Commit", "Source"].map((h) => (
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
                    <td className="p-1 whitespace-nowrap">{barText(e)}</td>
                    <td className="p-1">{e.passed === null ? "" : e.passed ? "yes" : "no"}</td>
                    <td className="p-1">{e.model}</td>
                    <td className="p-1">{e.judge}</td>
                    <td className="p-1 font-mono">{short(e.git_sha)}</td>
                    <td className="p-1">{SOURCES.find((x) => x.id === sourceOf(e.source))!.label}</td>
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
