import { CheckCircle2, Info, TrendingDown, TrendingUp, XCircle } from "lucide-react"
import { useContext, useEffect, useState } from "react"

import { api, SignedOut, SignedOutContext } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import { agentName, promptsSummary, StatusBadge, switchText, when } from "./Run"
import type { Metric, Run, RunDetail } from "./types"

// specs/018-compare-runs: data-model.md is the source of every rule below.
const RUN_ID = /^[0-9a-f-]{36}$/
export const MAX_RUNS = 4 // the palette keeps four bar colours apart for colour-blind viewers (research R3)
const LETTERS = "ABCD"

export type Compared = { id: string; letter: string; color: string; detail?: RunDetail; error?: string; metrics: Metric[] }
type Cell = Metric | undefined
export type Row = { name: string; cells: Cell[]; info: boolean; max: number; shared: boolean; differs: boolean }

/** The ids in a /compare/<ids> address, or null when they are not 2-4 distinct run ids. */
export function parseIds(param: string) {
  const ids = param.split(",")
  const ok = ids.length >= 2 && ids.length <= MAX_RUNS && new Set(ids).size === ids.length && ids.every((i) => RUN_ID.test(i))
  return ok ? ids : null
}

/** Letters A..D oldest first (no start time last); colour follows the letter. */
export function letter(loaded: Omit<Compared, "letter" | "color">[]): Compared[] {
  const start = (c: (typeof loaded)[number]) => c.detail?.run.started ?? "~" // "~" sorts after any ISO time in code-point order
  return [...loaded]
    .sort((a, b) => (start(a) < start(b) ? -1 : start(a) > start(b) ? 1 : 0)) // not localeCompare: it puts "~" before digits
    .map((c, i) => ({ ...c, letter: LETTERS[i], color: `var(--series-${i + 1})` }))
}

export const metricsOf = (d: RunDetail) => [...(d.reports.live?.metrics ?? []), ...(d.reports.offline?.metrics ?? [])]
const isInfo = (name: string) => name.endsWith("(info)")

/** One row per metric any run produced, in first-seen order walking the runs A..D, info metrics last. */
export function buildRows(runs: Compared[]): Row[] {
  const live = runs.filter((r) => !r.error)
  const seen = [...new Set(live.flatMap((r) => r.metrics.map((m) => m.name)))]
  const names = [...seen.filter((n) => !isInfo(n)), ...seen.filter(isInfo)]
  return names.map((name) => {
    const cells = runs.map((r) => r.metrics.find((m) => m.name === name))
    const have = cells.filter((c): c is Metric => !!c)
    const info = isInfo(name)
    const top = Math.max(...have.flatMap((c) => [c.value, c.bar ?? 0]))
    const unit = !info && have.every((c) => c.value >= 0 && c.value <= 1 && (c.bar ?? 0) <= 1)
    return {
      name,
      cells,
      info,
      max: unit ? 1 : top > 0 ? top : 1,
      shared: runs.every((r, i) => r.error || cells[i]),
      differs: !info && new Set(have.map((c) => c.passed)).size > 1,
    }
  })
}

/** Per run after A that loaded: shared metrics with a bar that newly missed or newly met it. */
export function changes(runs: Compared[], rows: Row[]) {
  return runs.slice(1).flatMap((run, j) => {
    const i = j + 1
    if (run.error) return []
    const both = rows.filter((r) => !r.info && r.cells[0] && r.cells[i])
    return [{
      run,
      compared: both.length,
      missed: both.filter((r) => r.cells[0]!.passed && !r.cells[i]!.passed).map((r) => r.name),
      met: both.filter((r) => !r.cells[0]!.passed && r.cells[i]!.passed).map((r) => r.name),
    }]
  })
}

export type DiffLine = { op: " " | "-" | "+"; text: string }

/** Line diff of b against a (longest common subsequence); removals come before additions at a change. */
export function lineDiff(a: string, b: string): DiffLine[] {
  const x = a.split("\n")
  const y = b.split("\n")
  const lcs = Array.from({ length: x.length + 1 }, () => Array.from({ length: y.length + 1 }, () => 0))
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--) lcs[i][j] = x[i] === y[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1])
  const out: DiffLine[] = []
  let i = 0
  let j = 0
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) {
      out.push({ op: " ", text: x[i++] })
      j++
    } else if (i < x.length && (j >= y.length || lcs[i + 1][j] >= lcs[i][j + 1])) out.push({ op: "-", text: x[i++] })
    else out.push({ op: "+", text: y[j++] })
  }
  return out
}

/** Changed lines with `context` unchanged lines around them; longer unchanged stretches become one "⋯ N" line. */
export function fold(diff: DiffLine[], context = 1): (DiffLine | { op: "⋯"; text: string })[] {
  const near = (k: number) => diff.slice(Math.max(0, k - context), k + context + 1).some((d) => d.op !== " ")
  const out: (DiffLine | { op: "⋯"; text: string })[] = []
  let skipped = 0
  const gap = () => skipped && out.push({ op: "⋯", text: `${skipped} unchanged line${skipped > 1 ? "s" : ""}` })
  diff.forEach((d, k) => {
    if (near(k)) {
      gap()
      skipped = 0
      out.push(d)
    } else skipped++
  })
  gap()
  return out
}

const promptsOf = (c: Compared) => c.detail?.reports.live?.prompts

const fmt = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(3))
function delta(c: Cell, base: Cell) {
  if (!c || !base) return ""
  const d = c.value - base.value
  if (Math.abs(d) < 5e-4) return "±0"
  return `${d > 0 ? "+" : "−"}${fmt(Math.abs(d))}`
}
const barText = (m: Metric) => (m.op === undefined || m.bar === undefined ? "" : `${m.op} ${m.bar}`)
const short = (id: string) => id.slice(0, 8)

function Swatch({ run }: { run: Compared }) {
  return (
    <span
      // blue (A) takes white; orange, aqua and yellow are too light for white and take near-black
      className={`flex size-5 shrink-0 items-center justify-center rounded text-[11px] font-semibold ${run.letter === "A" ? "text-white" : "text-neutral-950"}`}
      style={{ background: run.color }}
      aria-hidden="true"
    >
      {run.letter}
    </span>
  )
}

const SETUP: { label: string; key?: (r: Run, c: Compared) => string; show: (r: Run, c: Compared) => React.ReactNode }[] = [
  { label: "Label", show: (r) => r.label ?? "—" }, // a name, not a set-up: never marked as differing
  { label: "Status", key: (r) => r.status, show: (r) => <StatusBadge status={r.status} /> },
  { label: "Evals", key: (r) => [...r.suites].sort().join(","), show: (r) => r.suites.join(", ") },
  { label: "Model", key: (r) => r.model ?? "", show: (r) => r.model },
  { label: "Judge", key: (r) => r.judge ?? "", show: (r) => r.judge },
  { label: "Guardrail", key: (r) => String(r.guardrail), show: (r) => (r.guardrail ? "on" : "off") },
  { label: "Prompt caching", key: (r) => switchText(r.prompt_cache), show: (r) => switchText(r.prompt_cache) },
  { label: "AgentCore Evaluations", key: (r) => switchText(r.agentcore), show: (r) => switchText(r.agentcore) },
  { label: "Prompts", key: (_, c) => JSON.stringify(promptsOf(c) ?? null), show: (_, c) => promptsSummary(c.detail?.reports.live) },
  { label: "Commit", key: (r) => r.git_sha ?? "", show: (r) => <span className="font-mono">{r.git_sha?.slice(0, 7) ?? "unknown"}</span> },
  { label: "When", show: (r) => when(r) },
  {
    label: "Bars met",
    show: (_, c) => {
      const scored = c.metrics.filter((m) => !isInfo(m.name))
      return scored.length ? `${scored.filter((m) => m.passed).length} / ${scored.length}` : "no results"
    },
  },
]

function Setup({ runs }: { runs: Compared[] }) {
  const loaded = runs.filter((r) => r.detail)
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b">
            <th className="p-3 font-medium text-muted-foreground">Set-up</th>
            {loaded.map((c) => (
              <th key={c.id} className="p-3 font-medium">
                <a href={`/runs/${c.id}`} className="flex items-center gap-2 underline-offset-4 hover:underline">
                  <Swatch run={c} />
                  Run {c.letter} <span className="font-mono text-xs text-muted-foreground">{short(c.id)}</span>
                </a>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {SETUP.map(({ label, key, show }) => {
            const differs = key !== undefined && new Set(loaded.map((c) => key(c.detail!.run, c))).size > 1
            return (
              <tr key={label} className="border-t first:border-t-0">
                <th scope="row" className="p-3 align-top font-normal whitespace-nowrap text-muted-foreground">
                  <span className="flex items-center gap-2">
                    {label}
                    {differs && <Badge variant="secondary">differs</Badge>}
                  </span>
                </th>
                {loaded.map((c) => (
                  <td key={c.id} className={`p-3 align-top break-all ${differs ? "font-medium" : ""}`}>
                    {show(c.detail!.run, c)}
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Changes({ runs, rows }: { runs: Compared[]; rows: Row[] }) {
  const list = changes(runs, rows)
  if (!list.length) return null
  return (
    <ul className="grid gap-3 sm:grid-cols-2" aria-label="Changes against A">
      {list.map(({ run, compared, missed, met }) => (
        <li key={run.id} className="grid gap-2 rounded-xl border bg-card p-4">
          <p className="flex items-center gap-2 font-medium">
            <Swatch run={run} />
            {run.letter} vs A
            <span className="ml-auto text-sm font-normal text-muted-foreground">{compared} shared metrics with a bar</span>
          </p>
          <p className="flex items-baseline gap-4 text-sm">
            <span className="flex items-center gap-1.5">
              <TrendingDown className="size-4 self-center text-destructive" aria-hidden="true" />
              <span className="text-2xl font-semibold">{missed.length}</span> newly missed
            </span>
            <span className="flex items-center gap-1.5">
              <TrendingUp className="size-4 self-center text-muted-foreground" aria-hidden="true" />
              <span className="text-2xl font-semibold">{met.length}</span> newly met
            </span>
          </p>
          {(missed.length > 0 || met.length > 0) && (
            <ul className="grid gap-0.5 text-sm text-muted-foreground">
              {missed.map((n) => (
                <li key={n}>missed: {n}</li>
              ))}
              {met.map((n) => (
                <li key={n}>met: {n}</li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  )
}

function PromptChanges({ runs }: { runs: Compared[] }) {
  const base = promptsOf(runs[0])
  const others = runs.slice(1).filter((c) => promptsOf(c))
  if (!base) return null // no baseline prompts to diff against: notes() says so
  const agents = [...new Set(others.flatMap((c) => Object.keys(promptsOf(c)!)))].filter((a) => others.some((c) => promptsOf(c)![a] !== base[a]))
  if (!agents.length) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Prompt changes</CardTitle>
        <p className="text-sm text-muted-foreground">Lines each run removed (−) and added (+) compared with run A.</p>
      </CardHeader>
      <CardContent className="grid gap-5">
        {agents.map((a) => (
          <section key={a} className="grid gap-2" aria-label={`${agentName(a)} prompt changes`}>
            <h3 className="font-medium">{agentName(a)}</h3>
            {others
              .filter((c) => promptsOf(c)![a] !== base[a])
              .map((c) => (
                <div key={c.id} className="grid gap-1">
                  <p className="flex items-center gap-2 text-sm">
                    <Swatch run={c} />
                    {c.letter} vs A
                  </p>
                  <pre className="overflow-x-auto rounded-lg border font-mono text-xs leading-relaxed">
                    {fold(lineDiff(base[a] ?? "", promptsOf(c)![a] ?? "")).map((d, k) => (
                      <div
                        key={k}
                        className={`px-3 whitespace-pre-wrap ${d.op === "-" ? "bg-destructive/10" : d.op === "⋯" ? "text-muted-foreground italic" : ""}`}
                        style={d.op === "+" ? { background: "color-mix(in oklab, var(--series-3) 16%, transparent)" } : undefined}
                      >
                        <span aria-hidden="true" className="mr-2 inline-block w-3 font-semibold">
                          {d.op === "-" ? "−" : d.op === "+" ? "+" : ""}
                        </span>
                        <span className="sr-only">{d.op === "-" ? "removed: " : d.op === "+" ? "added: " : ""}</span>
                        {d.text}
                      </div>
                    ))}
                  </pre>
                </div>
              ))}
          </section>
        ))}
      </CardContent>
    </Card>
  )
}

function notes(runs: Compared[]) {
  const loaded = runs.filter((r) => r.detail).map((r) => ({ c: r, run: r.detail!.run }))
  const out: string[] = []
  if (new Set(loaded.map(({ run }) => [...run.suites].sort().join(","))).size > 1)
    out.push("These runs ran different evals. A metric a run did not produce shows “not run” and is left out of its changes.")
  if (new Set(loaded.map(({ run }) => run.judge)).size > 1)
    out.push("The judges differ: metrics marked (judge) were scored by different judges, so a gap there can come from the judge as well as the model.")
  for (const { c, run } of loaded)
    if (run.judge && run.judge === run.model) out.push(`Run ${c.letter} graded itself: its judge is the model under test.`)
  const unknown = loaded.filter(({ c }) => !promptsOf(c)).map(({ c }) => c.letter)
  if (unknown.length && unknown.length < loaded.length)
    out.push(`Run${unknown.length > 1 ? "s" : ""} ${unknown.join(", ")} recorded no prompts, so prompt changes cannot be shown for ${unknown.length > 1 ? "them" : "it"}.`)
  return out
}

const FILTERS = [
  { id: "all", label: "All metrics", keep: () => true },
  { id: "shared", label: "Shared by every run", keep: (r: Row) => r.shared },
  { id: "differs", label: "Met / missed differs", keep: (r: Row) => r.differs },
] as const

function MetricRow({ row, runs }: { row: Row; runs: Compared[] }) {
  const [tip, setTip] = useState<number | null>(null)
  const bars = new Set(row.cells.filter(Boolean).map((c) => barText(c!)))
  const base = row.cells[0]
  return (
    <li className="grid gap-x-6 gap-y-2 border-t py-3 first:border-t-0 sm:grid-cols-[15rem_1fr]">
      <div className="text-sm">
        <p className="font-medium">{row.name}</p>
        {!row.info && <p className="text-xs text-muted-foreground">{bars.size === 1 ? `bar ${[...bars][0]}` : "bars differ between runs"}</p>}
      </div>
      <div className="grid gap-1.5">
        {runs.map((run, i) => {
          if (run.error) return null
          const c = row.cells[i]
          const d = i > 0 ? delta(c, base) : ""
          const label = c
            ? `${run.letter} · ${run.detail?.run.model ?? ""} · ${fmt(c.value)}${row.info ? "" : ` · bar ${barText(c)} ${c.passed ? "met" : "missed"}`}${d ? ` · ${d} vs A` : ""}`
            : `${run.letter} · not run`
          return (
            <div
              key={run.id}
              tabIndex={0}
              aria-label={label}
              onPointerEnter={() => setTip(i)}
              onPointerLeave={() => setTip(null)}
              onFocus={() => setTip(i)}
              onBlur={() => setTip(null)}
              className="relative grid grid-cols-[1.25rem_1fr_9.5rem] items-center gap-3 rounded outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Swatch run={run} />
              {c ? (
                <div className="relative h-3.5 rounded-r bg-muted">
                  {c.value > 0 && (
                    <div
                      className={`h-full rounded-r transition-[filter] ${tip === i ? "brightness-110" : ""}`}
                      style={{ width: `${Math.min(c.value / row.max, 1) * 100}%`, background: run.color }}
                    />
                  )}
                  {!row.info && c.bar !== undefined && c.bar > 0 && (
                    <div
                      className="absolute -top-1 h-[calc(100%+0.5rem)] w-0.5 -translate-x-1/2 rounded bg-foreground"
                      style={{ left: `${Math.min(c.bar / row.max, 1) * 100}%` }}
                      aria-hidden="true"
                    />
                  )}
                </div>
              ) : (
                <p className="text-xs text-muted-foreground italic">not run</p>
              )}
              <p className="flex items-center justify-end gap-2 text-sm tabular-nums">
                {c && <span className="font-medium">{fmt(c.value)}</span>}
                {c && !row.info && (c.passed ? (
                  <CheckCircle2 className="size-4 text-muted-foreground" aria-label="met" />
                ) : (
                  <XCircle className="size-4 text-destructive" aria-label="missed" />
                ))}
                <span className="w-14 text-right text-xs text-muted-foreground">{d}</span>
              </p>
              {tip === i && (
                <div role="tooltip" className="pointer-events-none absolute top-full right-0 z-10 mt-1 rounded-md border bg-popover px-2 py-1 text-xs text-popover-foreground shadow-md">
                  {label}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </li>
  )
}

export default function Compare({ param, go }: { param: string; go: (path: string) => void }) {
  const signedOut = useContext(SignedOutContext)
  const ids = parseIds(param)
  const key = ids?.join(",") ?? ""
  const [runs, setRuns] = useState<Compared[]>()
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("all")

  useEffect(() => {
    if (!key) return
    let live = true
    Promise.all(
      key.split(",").map((id) =>
        api<RunDetail>(`runs/${id}`).then(
          (detail) => ({ id, detail, metrics: metricsOf(detail) }),
          (e: Error) => {
            if (e instanceof SignedOut) signedOut()
            return { id, error: e.message, metrics: [] }
          }
        )
      )
    ).then((loaded) => live && setRuns(letter(loaded)))
    return () => {
      live = false
    }
  }, [key, signedOut])

  if (!ids) {
    return (
      <Alert>
        <AlertDescription>
          Pick two to four runs to compare.{" "}
          <a href="/runs" onClick={(e) => (e.preventDefault(), go("/runs"))} className="underline underline-offset-4">
            Back to runs
          </a>
        </AlertDescription>
      </Alert>
    )
  }
  if (!runs) return <Skeleton className="h-96 w-full" />

  const rows = buildRows(runs)
  const shown = rows.filter(FILTERS.find((f) => f.id === filter)!.keep)
  return (
    <div className="grid gap-6">
      <div className="grid gap-1">
        <h1 className="text-xl font-semibold">Compare runs</h1>
        <p className="text-sm text-muted-foreground">A is the oldest run and the baseline; differences are against A.</p>
      </div>
      {runs
        .filter((r) => r.error)
        .map((r) => (
          <Alert key={r.id} variant="destructive">
            <AlertDescription>
              Run {short(r.id)}: {r.error}
            </AlertDescription>
          </Alert>
        ))}
      <Setup runs={runs} />
      <Changes runs={runs} rows={rows} />
      <PromptChanges runs={runs} />
      {notes(runs).map((n) => (
        <Alert key={n}>
          <Info />
          <AlertDescription>{n}</AlertDescription>
        </Alert>
      ))}
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>Metrics</CardTitle>
          <div role="radiogroup" aria-label="Show" className="flex flex-wrap gap-1 rounded-lg bg-muted p-1">
            {FILTERS.map((f) => (
              <Button
                key={f.id}
                role="radio"
                aria-checked={filter === f.id}
                size="sm"
                variant={filter === f.id ? "outline" : "ghost"}
                onClick={() => setFilter(f.id)}
              >
                {f.label}
              </Button>
            ))}
          </div>
        </CardHeader>
        <CardContent>
          <p className="mb-2 text-xs text-muted-foreground">
            Each metric has its own scale; the tick on a bar is the bar that run had to meet. A missed bar shows ✕.
          </p>
          {shown.length ? (
            <ul aria-label="Metrics">
              {shown.map((r) => (
                <MetricRow key={r.name} row={r} runs={runs} />
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{rows.length ? "No metric matches this filter." : "None of these runs wrote results."}</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
