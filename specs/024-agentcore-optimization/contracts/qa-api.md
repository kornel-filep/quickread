# Contract delta: QA API, run executor and pages (extends specs/016-qa-dashboard/contracts/qa-api.md)

## API

| Route | Change |
|---|---|
| `GET /api/config` | adds `signals`: `{agent: [{"id": signal, "label": str, "owner": "agentcore" \| "quickread"}]}` in the order of [data-model.md](../data-model.md) Signal, and `agent_sections`: `{agent: [suite]}` |
| `POST /api/runs` | optional `"recommend": {"agent": str, "signal": str}` or `null`. 400 `recommend must be {"agent", "signal"} with a signal of that agent: <agent>: <signals>; ...` for anything else; 400 `A <agent> prompt recommendation needs one of these evals: <suites>.` when none of the agent's suites is picked. The build gets `RECOMMEND=<agent>:<signal>`, or `RECOMMEND=` (empty) when off. |
| `GET /api/runs`, `GET /api/runs/<id>` | `Run` adds `recommend: {"agent", "signal"} \| false \| null` (`false`: off; `null`: the build has no `RECOMMEND`, a run from before this feature) |

`Report` (live) adds `recommendation` ([report.md](report.md)). The follow-up run is an ordinary `POST /api/runs`
([data-model.md](../data-model.md) Follow-up run); the API has no new route.

## UI

- Run form: select "Recommend a prompt" with "No" (default) and the agents by their dashboard names ("Digest agent",
  "Podcast agent", "Topics chat agent"); when an agent is picked, a select "Signal" with that agent's signals (labels
  from `signals`, first preselected) and a hint: AgentCore proposes a new system prompt for this agent from this run's
  golden conversations, aiming at the signal's score; it needs one of the agent's evals (`agent_sections`);
  recommendations are free, AWS bills the evaluations they run. Sent as `recommend`, absent when "No".
- Run list: `recommends <agent> prompt` in the line of a run that asked for one.
- Run page: "Prompt recommendation: <Agent> agent, <signal label> / off / not recorded" in the setup and, when the
  report has a `recommendation` block, a section "AgentCore recommendation":
  - the signal with whose it is ("AWS's evaluator" or "QuickRead's judge rubric in AgentCore"), the conversations sent
    and the seconds taken;
  - when there is a recommended prompt: AWS's explanation, then either "AgentCore proposed no change" when it equals
    the run's prompt, or the line difference against the run's prompt (the comparison page's `lineDiff` and `fold`,
    shared as `PromptDiff`) and the button "Run the evals with this prompt", which starts the follow-up run and opens
    it (errors from the API shown in place); an unchanged prompt has nothing to verify, so no button;
  - otherwise: "No recommendation: <error>".
  - a note: "Recommendations are free; AWS bills the evaluations they run at the grader's price. The prompt is applied
    only to runs started from here; production prompts change only through a pull request."
- Comparison setup table: row "Prompt recommendation" with `<agent> (<signal label>)` / off / not recorded; marked as
  differing when they differ. The follow-up run shows as a run with an edited prompt, so the existing prompt rows and
  difference show the change.
- History page: no change.

## Run executor (`scripts/qa_run.sh`)

New build environment `RECOMMEND` (`<agent>:<signal>` or empty), passed by the QA Lambda for every new run. Non-empty
adds `--recommend "$RECOMMEND"` to the live evals; the log line prints it ("recommend none" when empty). The CodeBuild
project gains `AGENTCORE_EVALUATOR_ARN` with specs/023's second PR (the QuickRead-rubric evaluator; until then that
signal reports "not available").
