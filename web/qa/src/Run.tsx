import { CheckCircle2, ExternalLink, Play, XCircle } from "lucide-react"
import { useContext, useEffect, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"

import type { AgentCore, Metric, Report, Run as RunT, RunDetail, Status } from "./types"

const LABEL: Record<Status, string> = { queued: "Queued", running: "Running", passed: "Passed", failed: "Failed", errored: "Errored" }
const VARIANT = { queued: "secondary", running: "secondary", passed: "outline", failed: "destructive", errored: "destructive" } as const
const REFRESH_MS = 15000
const AGENTS: Record<string, string> = { digest: "Digest agent", podcast: "Podcast agent", topics: "Topics chat agent" }
export const agentName = (agent: string) => AGENTS[agent] ?? agent

/** "production", "edited: digest, topics" or "not recorded" (specs/019-prompt-experiments). */
export function promptsSummary(report?: Report) {
  if (!report?.prompts) return "not recorded"
  return report.edited_prompts?.length ? `edited: ${report.edited_prompts.join(", ")}` : "production"
}

/** A run switch as "on", "off" or "not recorded" (a run from before the switch: specs/022 caching, specs/023 AgentCore). */
export const switchText = (on: boolean | null | undefined) => (on === true ? "on" : on === false ? "off" : "not recorded")

/** "Digest agent, AgentCore faithfulness", "off" or "not recorded" (specs/024-agentcore-optimization). */
export function recommendText(r: RunT, report?: Report) {
  if (!r.recommend) return r.recommend === false ? "off" : "not recorded"
  return `${agentName(r.recommend.agent)}, ${report?.recommendation?.label ?? r.recommend.signal}`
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

/** A prompt's line difference against another, long unchanged stretches folded (the comparison; specs/024's run page). */
export function PromptDiff({ before, after }: { before: string; after: string }) {
  return (
    <pre className="overflow-x-auto rounded-lg border font-mono text-xs leading-relaxed">
      {fold(lineDiff(before, after)).map((d, k) => (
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
  )
}

export function StatusBadge({ status }: { status: Status }) {
  return <Badge variant={VARIANT[status]}>{LABEL[status]}</Badge>
}

/** "27 Nov 10:00 · 9 min" in the viewer's time zone. */
export function when(r: RunT) {
  if (!r.started) return ""
  const start = new Date(r.started)
  const label = start.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
  const end = r.ended ? new Date(r.ended) : null
  return end ? `${label} · ${Math.max(1, Math.round((end.getTime() - start.getTime()) / 60000))} min` : label
}

function bar(m: Metric) {
  return m.op === undefined || m.bar === undefined ? "" : `${m.op} ${m.bar}`
}

function ReportCard({ title, report }: { title: string; report: Report }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {title}
          <Badge variant={report.passed ? "outline" : "destructive"}>{report.passed ? "all bars met" : "bars missed"}</Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid gap-4">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">Metric</th>
              <th className="py-1 text-right font-medium">Value</th>
              <th className="py-1 text-right font-medium">Bar</th>
              <th className="py-1 text-right font-medium">
                <span className="sr-only">Result</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {report.metrics.map((m) => (
              <tr key={m.name} className="border-t">
                <td className="py-1.5">{m.name}</td>
                <td className="py-1.5 text-right tabular-nums">{Number.isInteger(m.value) ? m.value : m.value.toFixed(3)}</td>
                <td className="py-1.5 text-right text-muted-foreground tabular-nums">{bar(m)}</td>
                <td className="py-1.5 text-right">
                  {m.passed ? (
                    <CheckCircle2 className="ml-auto size-4 text-muted-foreground" aria-label="passed" />
                  ) : (
                    <XCircle className="ml-auto size-4 text-destructive" aria-label="missed" />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {report.failures.length > 0 && (
          <details>
            <summary className="cursor-pointer text-sm font-medium">{report.failures.length} failed cases</summary>
            <ul className="mt-2 grid gap-1.5 text-sm">
              {report.failures.map((f, i) => (
                <li key={i}>
                  <span className="font-mono text-xs">{f.id}</span> <span className="text-muted-foreground">{f.why}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </CardContent>
    </Card>
  )
}

const percent = (x: number | null) => (x === null ? "n/a" : `${Math.round(x * 100)}%`)
const verdict = (passed: boolean) => (passed ? "pass" : "fail")

/** specs/023-agentcore-evaluations: each pair of checks that grade the same thing, and what each grader cost. */
function AgentCoreCard({ ac }: { ac: AgentCore }) {
  const missed = ac.results.filter((r) => r.value === null)
  const reasons = new Map<string, number>()
  for (const r of missed) reasons.set(r.error ?? "no value", (reasons.get(r.error ?? "no value") ?? 0) + 1)
  const u = ac.usage
  const num = "py-1.5 text-right tabular-nums"
  return (
    <Card>
      <CardHeader>
        <CardTitle>AgentCore vs QuickRead</CardTitle>
        <CardDescription>
          The same agent runs, graded by QuickRead's checks and by AWS's AgentCore evaluators. AgentCore passes a case at{" "}
          {ac.pass_rule}. Informational: it never changes a bar.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted-foreground">
              <tr>
                {["QuickRead check", "AgentCore evaluator", "Both pass", "Both fail", "Only AgentCore fails", "Only QuickRead fails", "Agreement"].map((h, i) => (
                  <th key={h} className={`py-1 font-medium ${i > 1 ? "text-right" : ""}`}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ac.pairs.map((p) => (
                <tr key={p.name} className="border-t">
                  <td className="py-1.5 pr-3">{p.homemade}</td>
                  <td className="py-1.5 pr-3">{p.label}</td>
                  <td className={num}>{p.both_pass}</td>
                  <td className={num}>{p.both_fail}</td>
                  <td className={num}>{p.only_agentcore_fails}</td>
                  <td className={num}>{p.only_quickread_fails}</td>
                  <td className={`${num} font-medium`}>{percent(p.agreement)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {ac.pairs
          .filter((p) => p.disagreements.length)
          .map((p) => (
            <details key={p.name}>
              <summary className="cursor-pointer text-sm font-medium">
                {p.name}: {p.disagreements.length} disagreeing cases
              </summary>
              <ul className="mt-2 grid gap-1.5 text-sm">
                {p.disagreements.map((d) => (
                  <li key={d.id}>
                    <span className="font-mono text-xs">{d.id}</span> QuickRead {verdict(d.quickread)}, AgentCore {verdict(d.agentcore)}
                    {d.explanation && <span className="text-muted-foreground">: {d.explanation}</span>}
                  </li>
                ))}
              </ul>
            </details>
          ))}
        <p className="text-sm">
          AgentCore: {u.tokens_in.toLocaleString()} tokens in, {u.tokens_out.toLocaleString()} out, about ${u.cost_usd.toFixed(2)},{" "}
          {u.seconds} s. QuickRead's judge: about ${u.judge_cost_usd.toFixed(2)}, {u.judge_seconds} s.
        </p>
        <p className="text-xs text-muted-foreground">
          Estimates at list prices. The QuickRead-rubric evaluator in AgentCore runs on {ac.judge_model}, whatever this run's judge.
        </p>
        {missed.length > 0 && (
          <details>
            <summary className="cursor-pointer text-sm font-medium">
              {missed.length} of {ac.results.length} AgentCore results not scored
            </summary>
            <ul className="mt-2 grid gap-1.5 text-sm">
              {[...reasons].map(([why, n]) => (
                <li key={why}>
                  <span className="tabular-nums">{n}</span> <span className="text-muted-foreground">{why}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </CardContent>
    </Card>
  )
}

/** specs/024-agentcore-optimization data-model.md Follow-up run: this run's settings and edited prompts, the recommended
 * prompt for its agent, AgentCore Evaluations on, so the comparison isolates the candidate. */
export function followUp(run: RunT, report: Report) {
  const rec = report.recommendation!
  const kept = run.edited_prompts.filter((a) => report.prompts?.[a]).map((a) => [a, report.prompts![a]])
  return {
    suites: run.suites,
    model: run.model,
    judge: run.judge,
    guardrail: run.guardrail,
    prompt_cache: run.prompt_cache ?? true,
    agentcore: true,
    prompts: { ...Object.fromEntries(kept), [rec.agent]: rec.recommended },
    label: `${rec.agent[0].toUpperCase()}${rec.agent.slice(1)} prompt from AgentCore (${rec.label}), run ${run.id.slice(0, 8)}`.slice(0, 80),
  }
}

/** specs/024-agentcore-optimization: the prompt AgentCore proposes for one agent, and the run that verifies it. */
function RecommendationCard({ run, report, go }: { run: RunT; report: Report; go: (path: string) => void }) {
  const signedOut = useContext(SignedOutContext)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const rec = report.recommendation!
  const whose = rec.owner === "quickread" ? "QuickRead's judge rubric in AgentCore" : "AWS's evaluator"

  async function verify() {
    setBusy(true)
    setError("")
    try {
      const { run: next } = await api<{ run: RunT }>("runs", followUp(run, report))
      go(`/runs/${next.id}`)
    } catch (err) {
      if (err instanceof SignedOut) signedOut()
      else setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>AgentCore recommendation</CardTitle>
        <CardDescription>
          A new {agentName(rec.agent)} prompt aimed at {rec.label} ({whose}), learned from {rec.sessions} conversations of this run in{" "}
          {rec.seconds} s.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        {rec.recommended === null && <p className="text-sm">No recommendation: {rec.error}</p>}
        {rec.recommended !== null && rec.explanation && <p className="text-sm whitespace-pre-wrap">{rec.explanation}</p>}
        {rec.recommended !== null && !!rec.held_back && (
          <p className="text-xs text-muted-foreground">
            {rec.held_back === 1
              ? "AWS never saw this prompt's rule about untrusted text: its prompt attack protection refuses it. It is added back unchanged at the end."
              : `AWS never saw this prompt's ${rec.held_back} rules about untrusted text: its prompt attack protection refuses them. They are added back unchanged at the end.`}
          </p>
        )}
        {rec.recommended !== null && rec.recommended === rec.prompt && <p className="text-sm">AgentCore proposed no change.</p>}
        {rec.recommended !== null && rec.recommended !== rec.prompt && (
          <>
            <PromptDiff before={rec.prompt} after={rec.recommended} />
            <details className="rounded-lg border">
              <summary className="cursor-pointer p-3 text-sm font-medium">Recommended prompt</summary>
              <pre className="max-h-96 overflow-auto border-t p-3 font-mono text-xs whitespace-pre-wrap">{rec.recommended}</pre>
            </details>
            {error && (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}
            <Button className="w-fit" disabled={busy} onClick={verify}>
              {busy ? <Spinner /> : <Play />}
              Run the evals with this prompt
            </Button>
          </>
        )}
        <p className="text-xs text-muted-foreground">
          Recommendations are free; AWS bills the evaluations they run at the grader's price. The prompt is applied only to runs started
          from here; production prompts change only through a pull request.
        </p>
      </CardContent>
    </Card>
  )
}

function PromptsCard({ report }: { report?: Report }) {
  const edited = new Set(report?.edited_prompts)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Prompts</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-2">
        {!report?.prompts && <p className="text-sm text-muted-foreground">No prompts were recorded for this run.</p>}
        {Object.entries(report?.prompts ?? {}).map(([agent, text]) => (
          <details key={agent} className="rounded-lg border">
            <summary className="flex cursor-pointer items-center gap-2 p-3 text-sm font-medium">
              {agentName(agent)}
              <Badge variant={edited.has(agent) ? "secondary" : "outline"}>{edited.has(agent) ? "edited for this run" : "production"}</Badge>
            </summary>
            <pre className="max-h-96 overflow-auto border-t p-3 font-mono text-xs whitespace-pre-wrap">{text}</pre>
          </details>
        ))}
      </CardContent>
    </Card>
  )
}

export default function Run({ id, go }: { id: string; go: (path: string) => void }) {
  const [tick, setTick] = useState(0)
  const fresh = useData<RunDetail>(`runs/${id}${tick ? `?t=${tick}` : ""}`)
  const [last, setLast] = useState<RunDetail>()
  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- keeps the last result on screen while the next refresh loads
    if (fresh.data) setLast(fresh.data)
  }, [fresh.data])
  const data = fresh.data ?? (last?.run.id === id ? last : undefined)
  const { error, loading } = fresh
  const active = data?.run.status === "queued" || data?.run.status === "running"
  useEffect(() => {
    if (!active) return
    const timer = setTimeout(() => setTick((t) => t + 1), REFRESH_MS)
    return () => clearTimeout(timer)
  }, [active, tick])

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    )
  }
  if (!data) return loading ? <Skeleton className="h-64 w-full" /> : null
  const { run, reports } = data
  const finished = !active
  return (
    <div className="grid gap-6">
      <div className="grid gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">Run {run.id.slice(0, 8)}</h1>
          {run.label && <span className="text-lg text-muted-foreground">{run.label}</span>}
          <StatusBadge status={run.status} />
          {run.log_url && (
            <a href={run.log_url} target="_blank" rel="noreferrer" className="ml-auto flex items-center gap-1 text-sm underline-offset-4 hover:underline">
              Log <ExternalLink className="size-3.5" />
            </a>
          )}
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">Evals</dt>
          <dd>{run.suites.join(", ")}</dd>
          <dt className="text-muted-foreground">Model</dt>
          <dd>{run.model}</dd>
          <dt className="text-muted-foreground">Judge</dt>
          <dd>{run.judge}</dd>
          <dt className="text-muted-foreground">Guardrail</dt>
          <dd>{run.guardrail ? "on" : "off"}</dd>
          <dt className="text-muted-foreground">Prompt caching</dt>
          <dd>{switchText(run.prompt_cache)}</dd>
          <dt className="text-muted-foreground">AgentCore Evaluations</dt>
          <dd>{switchText(run.agentcore)}</dd>
          <dt className="text-muted-foreground">Prompt recommendation</dt>
          <dd>{recommendText(run, reports.live)}</dd>
          <dt className="text-muted-foreground">Prompts</dt>
          <dd>{run.edited_prompts.length ? `edited: ${run.edited_prompts.join(", ")}` : "production"}</dd>
          <dt className="text-muted-foreground">Commit</dt>
          <dd className="font-mono">{run.git_sha?.slice(0, 7) ?? "unknown"}</dd>
          <dt className="text-muted-foreground">When</dt>
          <dd>{when(run)}</dd>
        </dl>
        {active && <p className="text-sm text-muted-foreground">This page refreshes on its own until the run finishes.</p>}
      </div>
      {reports.live && <ReportCard title="Live evals" report={reports.live} />}
      {reports.live?.agentcore && <AgentCoreCard ac={reports.live.agentcore} />}
      {reports.live?.recommendation && <RecommendationCard run={run} report={reports.live} go={go} />}
      {reports.offline && <ReportCard title="Offline evals" report={reports.offline} />}
      {(reports.live || reports.offline) && <PromptsCard report={reports.live} />}
      {finished && !reports.live && !reports.offline && (
        <Alert>
          <AlertDescription>This run wrote no results. The log says what went wrong.</AlertDescription>
        </Alert>
      )}
    </div>
  )
}
