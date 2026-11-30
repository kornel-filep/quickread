import { CheckCircle2, ExternalLink, XCircle } from "lucide-react"
import { useEffect, useState } from "react"

import { useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

import type { Metric, Report, Run as RunT, RunDetail, Status } from "./types"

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

/** "on", "off" or "not recorded" (a run from before specs/022-prompt-caching). */
export const cacheText = (on: boolean | null | undefined) => (on === true ? "on" : on === false ? "off" : "not recorded")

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

export default function Run({ id }: { id: string }) {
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
          <dd>{cacheText(run.prompt_cache)}</dd>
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
