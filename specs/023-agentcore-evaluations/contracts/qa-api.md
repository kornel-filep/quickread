# Contract delta: QA API, run executor and pages (extends specs/016-qa-dashboard/contracts/qa-api.md)

## API

| Route | Change |
|---|---|
| `POST /api/runs` | optional `"agentcore": bool`, default `false`. 400 `agentcore must be true or false.` for any other JSON type; 400 `AgentCore Evaluations score the summaries, podcasts, topic chats or ranking: pick one of them.` when it is `true` and none of those suites is picked. The build gets `AGENTCORE=on` or `off`. |
| `GET /api/runs`, `GET /api/runs/<id>` | `Run` adds `agentcore: bool \| null` (`null`: the build has no `AGENTCORE`, a run from before this feature) |

`Report` (live) adds `agentcore` ([report.md](report.md)); its metrics gain the informational rows of
[data-model.md](../data-model.md).

## UI

- Run form: checkbox "AgentCore Evaluations", unchecked by default, sent as `agentcore`, with a hint that it scores
  the summaries, podcasts, topic chats and ranking a second time with AWS's evaluators (adds a few dollars and a few
  minutes).
- Run list: `AgentCore on` in the line of a run that had it; nothing otherwise.
- Run page: "AgentCore Evaluations: on / off / not recorded" in the setup, and, when the report has an `agentcore`
  block, a section "AgentCore vs QuickRead": one row per pair (homemade metric, AgentCore evaluator, the four counts,
  agreement rate), the disagreeing cases under it (case id, QuickRead's verdict, AgentCore's verdict, AgentCore's
  explanation), the pass rule, and the AgentCore usage next to the homemade judge's (tokens, estimated cost, seconds).
  AgentCore results that were not scored are counted with their reasons.
- Comparison setup table: row "AgentCore Evaluations" with on / off / not recorded; marked as differing when they
  differ.
- History page: no change; the AgentCore rows chart like every other eval metric (info metrics show no target line).

## Run executor (`scripts/qa_run.sh`)

New build environment `AGENTCORE` (`on` or `off`), passed by the QA Lambda for every new run. `on` adds `--agentcore`
to the live evals; the log line prints it. The CodeBuild project gains `AGENTCORE_EVALUATOR_ID` and
`AGENTCORE_EVALUATOR_ARN` (the QuickRead-rubric evaluator's id and ARN, set by `infra/qa` in the second PR, research
R8; until then the rubric rows say "not available").
