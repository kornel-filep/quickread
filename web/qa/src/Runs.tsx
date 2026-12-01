import { GitCompareArrows, Play } from "lucide-react"
import { useContext, useState } from "react"

import { api, SignedOut, SignedOutContext, useData } from "@/api"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"

import { MAX_RUNS } from "./Compare"
import { agentName, StatusBadge, when } from "./Run"
import type { Config, Prompts, Run } from "./types"

function NewRun({ config, onStarted }: { config: Config; onStarted: (run: Run) => void }) {
  const signedOut = useContext(SignedOutContext)
  const [suites, setSuites] = useState<string[]>(["ranking"])
  const [model, setModel] = useState(config.models[0] ?? "")
  const [judge, setJudge] = useState(config.judges[0] ?? "")
  const [guardrail, setGuardrail] = useState(false)
  const [promptCache, setPromptCache] = useState(true) // specs/022-prompt-caching: on unless this run turns it off
  const [agentcore, setAgentcore] = useState(false) // specs/023-agentcore-evaluations: off unless this run turns it on
  const [recommend, setRecommend] = useState("") // specs/024-agentcore-optimization: "" none, else the agent
  const [signal, setSignal] = useState("")
  const [prompts, setPrompts] = useState<Prompts>(config.prompts)
  const [label, setLabel] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const toggle = (id: string) => setSuites((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))
  const guarded = guardrail || suites.includes("guardrail") // the guardrail scores need the guardrail on
  const edited = Object.keys(config.prompts).filter((a) => prompts[a] !== config.prompts[a]) // only these are sent

  async function start(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError("")
    try {
      const { run } = await api<{ run: Run }>("runs", {
        suites,
        model,
        judge,
        guardrail: guarded,
        prompt_cache: promptCache,
        agentcore,
        ...(recommend ? { recommend: { agent: recommend, signal } } : {}),
        ...(label.trim() ? { label: label.trim() } : {}),
        ...(edited.length ? { prompts: Object.fromEntries(edited.map((a) => [a, prompts[a]])) } : {}),
      })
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
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={promptCache}
              onChange={(e) => setPromptCache(e.target.checked)}
            />
            Prompt caching
            <span className="text-muted-foreground">(the agents reuse the unchanged start of each conversation)</span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="size-4 accent-primary" checked={agentcore} onChange={(e) => setAgentcore(e.target.checked)} />
            AgentCore Evaluations
            <span className="text-muted-foreground">
              (AWS's evaluators grade the summaries, podcasts, topic chats and ranking a second time; adds a few dollars and minutes)
            </span>
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="grid gap-1.5">
              <Label htmlFor="recommend">Recommend a prompt</Label>
              <NativeSelect
                id="recommend"
                value={recommend}
                onChange={(e) => (setRecommend(e.target.value), setSignal(config.signals[e.target.value]?.[0]?.id ?? ""))}
                className="w-full"
              >
                <NativeSelectOption value="">No</NativeSelectOption>
                {Object.keys(config.signals).map((a) => (
                  <NativeSelectOption key={a} value={a}>
                    {agentName(a)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
            {recommend && (
              <div className="grid gap-1.5">
                <Label htmlFor="signal">Signal</Label>
                <NativeSelect id="signal" value={signal} onChange={(e) => setSignal(e.target.value)} className="w-full">
                  {config.signals[recommend].map((s) => (
                    <NativeSelectOption key={s.id} value={s.id}>
                      {s.label}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
              </div>
            )}
          </div>
          {recommend && (
            <p className="-mt-3 text-xs text-muted-foreground">
              AgentCore proposes a new system prompt for the {agentName(recommend)} from this run's golden conversations, aiming at the
              signal's score; it needs{" "}
              {config.agent_sections[recommend].map((s) => config.suites.find((x) => x.id === s)?.label ?? s).join(" or ")} in the evals.
              Recommendations are free; AWS bills the evaluations they run.
            </p>
          )}
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Agent prompts</legend>
            <p className="text-xs text-muted-foreground">
              Start from the deployed prompts and edit any of them. Edits apply to this run only; production never changes.
            </p>
            {Object.keys(config.prompts).map((a) => {
              const changed = prompts[a] !== config.prompts[a]
              return (
                <details key={a} className="rounded-lg border">
                  <summary className="flex cursor-pointer items-center gap-2 p-3 text-sm">
                    {agentName(a)}
                    {changed && <Badge variant="secondary">edited</Badge>}
                  </summary>
                  <div className="grid gap-2 border-t p-3">
                    <Textarea
                      aria-label={`${agentName(a)} prompt`}
                      value={prompts[a]}
                      onChange={(e) => setPrompts((p) => ({ ...p, [a]: e.target.value }))}
                      className="max-h-96 font-mono text-xs md:text-xs"
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="w-fit"
                      disabled={!changed}
                      onClick={() => setPrompts((p) => ({ ...p, [a]: config.prompts[a] }))}
                    >
                      Reset to production
                    </Button>
                  </div>
                </details>
              )
            })}
          </fieldset>
          <div className="grid gap-1.5 sm:max-w-md">
            <Label htmlFor="label">Label (optional)</Label>
            <input
              id="label"
              maxLength={80}
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              placeholder="e.g. digest without the read limit"
              className="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 dark:bg-input/30"
            />
          </div>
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
                {r.label && <span className="font-semibold">{r.label}</span>}
                <span className="font-medium">{r.suites.join(", ")}</span>
                {r.edited_prompts.length > 0 && <Badge variant="secondary">edited: {r.edited_prompts.join(", ")}</Badge>}
                <span className="text-muted-foreground">
                  {r.model} · judge {r.judge}
                  {r.guardrail ? " · guardrail" : ""}
                  {typeof r.prompt_cache === "boolean" ? ` · caching ${r.prompt_cache ? "on" : "off"}` : ""}
                  {r.agentcore ? " · AgentCore on" : ""}
                  {r.recommend ? ` · recommends ${r.recommend.agent} prompt` : ""}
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
