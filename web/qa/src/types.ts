// specs/016-qa-dashboard/contracts/qa-api.md
export type Suite = { id: string; label: string; live: boolean }
export type Prompts = Record<string, string> // agent (digest, podcast, topics) -> system prompt (specs/019-prompt-experiments)
export type Config = { suites: Suite[]; models: string[]; judges: string[]; prompts: Prompts }
export type EvalPoint = {
  suite: "golden_live" | "golden_offline"
  metric: string
  at: string
  value: number
  passed: boolean | null
  git_sha: string | null
  model: string | null
  judge: string | null
  source: string | null
  op: string | null // the metric's comparison and bar; null before specs/021-history-chart-clarity
  bar: number | null
}
export type ProductionPoint = { day: string; measure: string; value: number; n: number; op: string | null; bar: number | null }
export type History = { from: string; to: string; evals: EvalPoint[]; production: ProductionPoint[] } // specs/020-history-time-ranges
export type Status = "queued" | "running" | "passed" | "failed" | "errored"
export type Run = {
  id: string
  status: Status
  suites: string[]
  model: string | null
  judge: string | null
  guardrail: boolean
  prompt_cache: boolean | null // null: started before specs/022-prompt-caching
  git_sha: string | null
  label: string | null
  edited_prompts: string[]
  started: string | null
  ended: string | null
  log_url: string | null
}
export type Metric = { name: string; value: number; op?: string; bar?: number; passed: boolean }
export type Report = {
  passed: boolean
  metrics: Metric[]
  failures: { id: string; why: string }[]
  model?: string
  judge?: string
  prompts?: Prompts // live reports since specs/019
  edited_prompts?: string[]
}
export type RunDetail = { run: Run; reports: { live?: Report; offline?: Report } }
