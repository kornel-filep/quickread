# Contract: QA app JSON API (`https://quickread-qa.<domain>/api/...`)

Edited agent prompts, run labels and recorded prompts: see specs/019-prompt-experiments/contracts/qa-api.md.
The prompt caching switch (`prompt_cache`) and the "Digest agent cost (USD)" production measure: see
specs/022-prompt-caching/contracts/qa-api.md.
The AgentCore Evaluations switch (`agentcore`) and the run page's "AgentCore vs QuickRead" section: see
specs/023-agentcore-evaluations/contracts/qa-api.md. The prompt recommendation (`recommend`, config `signals` and
`agent_sections`, the run page's "AgentCore recommendation" section and its follow-up run): see
specs/024-agentcore-optimization/contracts/qa-api.md.

Same rules as the web view (specs/004-web-ui-shadcn/contracts/web-api.md): POST bodies must be `application/json`
objects (else 415/400); every route but `login` needs the `session` cookie (else 401 `{"error": "sign in"}`); errors are
`{"error": "<message>"}`; responses are `Cache-Control: no-store` with the web view's security headers.

| Route | Request | Response |
|---|---|---|
| `POST /api/login` | `{"password": str}` | 204 + `session` cookie, or 401 |
| `POST /api/logout` | `{}` | 204, cookie cleared |
| `GET /api/config` | | `{"suites": [{"id", "label", "live": bool}], "models": [str], "judges": [str]}` |
| `GET /api/history?from=&to=` | ISO 8601 times with an offset, default the last 30 days (specs/020-history-time-ranges/contracts/qa-api.md) | `{"from", "to", "evals": [EvalPoint], "production": [ProductionPoint]}` (data-model.md; `op`, `bar` per point since specs/021-history-chart-clarity/contracts/qa-api.md); 400 bad range; 502 when Athena fails or times out |
| `GET /api/runs` | | `{"runs": [Run]}` newest first, up to 20 |
| `POST /api/runs` | `{"suites": [str], "model": str, "judge": str, "guardrail": bool}` | 201 `{"run": Run}`; 400 unknown/empty suites, model or judge not allowed, guardrail not boolean; 409 a run is queued or running |
| `GET /api/runs/<id>` | `<id>` UUID | `{"run": Run, "reports": {"live"?: Report, "offline"?: Report}}`; 404 unknown run |

`Run` = `{id, status, suites: [str], model, judge, guardrail: bool, git_sha, started, ended, log_url}`.
`Report` = the eval report JSON (`metrics: [{name, value, op?, bar?, passed}]`, `failures: [{id, why}]`, `passed`).

# Contract: run executor (`scripts/qa_run.sh` in CodeBuild)

Environment: `SUITES`, `MODEL_ID`, `JUDGE_MODEL_ID`, `GUARDRAIL` (per run); `RUNS_BUCKET`, `LEDGER_BUCKET`, `GIT_SHA`,
`BEDROCK_REGION` (project); `CODEBUILD_BUILD_ID` (CodeBuild).

1. Live suites (all of `SUITES` but `offline`), if any: `evals/live.py --only <them> --report build/live.json`.
2. `offline` in `SUITES`: `evals/offline.py --report build/offline.json`.
3. Each report written is copied to `s3://$RUNS_BUCKET/runs/<id>/` and to the ledger
   (`python -m quickread.ledger golden_live|golden_offline <report> qa`).
4. Exit 0 only if every step ran and every eval passed its bars (build SUCCEEDED), else non-zero (FAILED).
