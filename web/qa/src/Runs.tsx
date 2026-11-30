import { GitCompareArrows, Play } from "lucide-react"
import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"

import { MAX_RUNS } from "./Compare"
import { StatusBadge, when } from "./Run"
import type { Config, Run } from "./types"

function NewRun({ config, onStarted }: { config: Config; onStarted: (run: Run) => void }) {
  const signedOut = useContext(SignedOutContext)
  const [suites, setSuites] = useState<string[]>(["ranking"])
  const [model, setModel] = useState(config.models[0] ?? "")
  const [judge, setJudge] = useState(config.judges[0] ?? "")
  const [guardrail, setGuardrail] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const toggle = (id: string) => setSuites((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  const guarded = guardrail || suites.includes("guardrail") // the guardrail scores need the guardrail on

  async function start(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      const { run } = await api<{ run: Run }>("runs", { suites, model, judge, guardrail: guarded })
      onStarted(run)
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
        <CardTitle>New run</CardTitle>
        <CardDescription>Runs the chosen evals against the deployed QuickRead commit. One run at a time.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={start} className="grid gap-5">
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Evals</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {config.suites.map((s) => (
                <label key={s.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4 accent-primary" checked={suites.includes(s.id)} onChange={() => toggle(s.id)} />
                  {s.label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="model">Model under test</Label>
              <NativeSelect id="model" value={model} onChange={(e) => setModel(e.target.value)} className="w-full">
                {config.models.map((m) => (
                  <NativeSelectOption key={m} value={m}>
                    {m}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="judge">Judge</Label>
              <NativeSelect id="judge" value={judge} onChange={(e) => setJudge(e.target.value)} className="w-full">
                {config.judges.map((m) => (
                  <NativeSelectOption key={m} value={m}>
                    {m}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={guarded}
              disabled={suites.includes("guardrail")}
              onChange={(e) => setGuardrail(e.target.checked)}
            />
            Run the agents behind the Bedrock guardrail
          </label>
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}
          <Button type="submit" className="w-fit" disabled={busy || !suites.length}>
            {busy ? <Spinner /> : <Play />}
            Start run
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

export default function Runs({ go }: { go: (path: string) => void }) {
  const config = useData<Config>("config")
  const [reload, setReload] = useState(0)
  const runs = useData<{ runs: Run[] }>(`runs?n=${reload}`) // the query only forces a fresh load after a start
  const [picked, setPicked] = useState<string[]>([])
  const pick = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]))

  return (
    <div className="grid gap-6">
      <h1 className="text-xl font-semibold">Eval runs</h1>
      {config.data && <NewRun config={config.data} onStarted={(run) => go(`/runs/${run.id}`)} />}
      {(config.error || runs.error) && (
        <Alert variant="destructive">
          <AlertDescription>{config.error || runs.error}</AlertDescription>
        </Alert>
      )}
      <section className="grid gap-2">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-semibold">Recent runs</h2>
            <p className="text-xs text-muted-foreground">Tick two to four runs to compare them.</p>
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={() => setReload((n) => n + 1)}>
              Refresh
            </Button>
            <Button size="sm" disabled={picked.length < 2} onClick={() => go(`/compare/${picked.join(",")}`)}>
              <GitCompareArrows />
              Compare ({picked.length})
            </Button>
          </div>
        </div>
        {runs.loading && <Skeleton className="h-24 w-full" />}
        {runs.data && !runs.data.runs.length && <p className="text-sm text-muted-foreground">No runs yet.</p>}
        <ul className="grid gap-2">
          {runs.data?.runs.map((r) => (
            <li key={r.id} className="flex items-center gap-3 rounded-lg border bg-card pl-3 text-sm has-[a:hover]:bg-accent">
              <input
                type="checkbox"
                className="size-4 shrink-0 accent-primary"
                aria-label={`Select run ${r.id.slice(0, 8)}`}
                checked={picked.includes(r.id)}
                disabled={!picked.includes(r.id) && picked.length >= MAX_RUNS}
                onChange={() => pick(r.id)}
              />
              <a
                href={`/runs/${r.id}`}
                onClick={(e) => (e.preventDefault(), go(`/runs/${r.id}`))}
                className="flex flex-1 flex-wrap items-center gap-x-3 gap-y-1 py-3 pr-3"
              >
                <StatusBadge status={r.status} />
                <span className="font-medium">{r.suites.join(", ")}</span>
                <span className="text-muted-foreground">
                  {r.model} · judge {r.judge}
                  {r.guardrail ? " · guardrail" : ""}
                  {r.git_sha ? ` · ${r.git_sha.slice(0, 7)}` : ""}
                </span>
                <span className="ml-auto text-muted-foreground">{when(r)}</span>
              </a>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
