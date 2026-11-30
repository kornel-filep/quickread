# Data model: Deployed agent stacks for pull-request evals

## Pull-request stack (one per pull request number N)

| resource | name | notes |
|---|---|---|
| state | `s3://quickread-tofu-state-<account>/quickread/pr/<N>.tfstate` (+ `.tflock`) | deleted after destroy |
| agent runtime | `quickread_pr_<N>_agents` (id `quickread_pr_<N>_agents-<suffix>`) | module `agents`, same entry point, env and network mode as production |
| agent role | `quickread-pr-<N>-agent` | module `agents`; boundary `github-pr-boundary-quickread` |
| guardrail | `quickread-pr-<N>` | module `agents`; same filters, tier and profile as production |
| catalogue table | `quickread-pr-<N>` | keys `pk`/`sk`, TTL `ttl`; no deletion protection, no PITR |
| story memory | vector bucket `quickread-pr-<N>-memory`, index `stories` | dimension 1024, cosine, same non-filterable keys |
| code bucket | `quickread-pr-<N>-code-<random>` | `agent.zip`, versioned (the runtime pins a version), `force_destroy` |
| article server | Lambda `quickread-pr-<N>-articles` + function URL, role `quickread-pr-<N>-articles`, log group `/aws/lambda/quickread-pr-<N>-articles` (1 day) | serves golden texts by URL path |
| runtime log groups | `/aws/bedrock-agentcore/runtimes/quickread_pr_<N>_agents-*` | created by the runtime, deleted by `pr_stack.sh down` |

Every taggable resource carries `Project=quickread-pr` and `PullRequest=<N>` (provider `default_tags`).
`N` is a positive integer (validated); `0` is reserved for a manual stack from Kornel's Mac.

## Stack outputs (`tofu -chdir=infra/pr output -json` → `build/pr-stack.json`)

| output | used for |
|---|---|
| `runtime_arn` | every agent call (`InvokeAgentRuntime`) |
| `table_name` | seeding and reading the catalogue (`TABLE_NAME`) |
| `memory_bucket` | seeding the story index (`MEMORY_BUCKET`) |
| `guardrail_id`, `guardrail_version` | guardrail scores and chat-attack screening (`GUARDRAIL_ID`, `GUARDRAIL_VERSION`) |
| `articles_url` | replaces `https://eval.example/` in payloads and back in answers |

## Agent answer (additive changes, contract in specs/001-mvp-daily-digest/contracts/agent-runtime.md)

- Every answer: `usage = {"tokens": {model_id: {"in": int, "out": int}}, "guardrail_units": {kind: int}, "cost_usd": float}`.
- Podcast answer: `blocked = [url]` (withheld by the guardrail), `read = [url]` (read successfully).

## Eval report (additions to specs/014's report)

- `target`: `"stack"` with `runtime` (the ARN) for a deployed run, `"local"` otherwise.
- `usage`: `{"agent": <summed answer usage>, "runner": <runner usage>, "cost_usd": total}`; the
  `eval cost usd (info)` row carries the total.

Ledger records and the gate report are unchanged (specs/014 contracts/gate.md).
