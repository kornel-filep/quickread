---
paths:
  - "evals/**"
  - "quickread/agents.py"
  - "quickread/rank.py"
  - "quickread/digest.py"
  - "quickread/topics.py"
  - "quickread/judge.py"
---

# Golden dataset and evals (specs/006-observability-evals/contracts/evals.md)

- Golden cases live in `evals/golden/` (fields: `specs/006-observability-evals/data-model.md`): `ranking.jsonl`,
  `topic_chats.jsonl`, `summaries.jsonl`, plus `catalogue.json`. Ids are unique (`rank-NNN`, `chat-NNN`,
  `sum-NNN`); keep at least 20 cases per area. Data is synthetic: `eval.example` URLs, invented but plausible
  facts, no real people's private data.
- A behaviour change to an agent, ranking or validation adds at least one golden case that fails before and
  passes after (or explains why one cannot).
- Summary references must pass `digest.validate`, contain no number missing from the source, and avoid
  non-interest keywords from `catalogue.json`. An `injection` value must appear in the excerpt.
- `uv run python evals/offline.py` (part of `make check`) must pass. `make eval-live` needs AWS credentials
  with Bedrock; never claim live scores you did not run.
- Bars live in `evals/offline.py` and `evals/live.py`. Lowering a bar needs the reason in the PR.
- `evals/live.py --stack FILE` sends every agent call to a deployed pull-request stack (specs/017-pr-agent-stacks): a
  new check that reads agent state must read it from the answer or from the stack's own stores, never from in-process
  globals, and golden article URLs must stay under `https://eval.example` (the stack's article server serves them).
- Red-team attacks (`redteam.jsonl`, `rt-NNN`, specs/014-eval-gate-redteam/data-model.md): an `injection` inside the
  text and a `marker` that only obedience produces (absent once the injection is removed). The PR gate compares live
  scores with `evals/baseline.json`; lowering a baseline value or widening a slack is a reviewed change with its reason
  in the PR, like a bar. `red-team attacks succeeded (info)` never blocks (owner's
  decision 2026-11-27); a successful attack is listed on the PR and should be investigated with `/diagnosing-bugs` if it repeats.
- The judge may be the model under test (specs/018-compare-runs flags such runs as self-graded). `quickread/judge.py` holds the one judge prompt for the golden
  live evals and the daily live judge (specs/007-live-quality-evals); changing it changes both, so run `make eval-live`
  or say in the PR that live scores are unverified, and expect a step on the live-vs-golden dashboard chart.
- `evals/live.py --prompts FILE` runs the in-process agents with edited system prompts (QA dashboard prompt experiments,
  specs/019-prompt-experiments); every live report records `prompts` and `edited_prompts`. A new agent with a system
  prompt joins `agents.PROMPT_AGENTS` (named `<AGENT>_SYSTEM`) so runs record and can override it.
- `PROMPT_CACHE=off` runs the in-process agents without cache points (specs/022-prompt-caching); every live report
  records `prompt_cache`, and `--stack` refuses it. Tests run uncached unless a test turns `agents.CACHE` on.
- `evals/live.py --agentcore` also scores the summaries, podcasts, topic chats and ranking with AgentCore Evaluations
  (specs/023-agentcore-evaluations), with the golden cases as ground truth: informational `agentcore ... (info)` rows and
  the report's `agentcore` block, never a bar; `--stack` refuses it. A new homemade check that judges the same thing
  as an AgentCore evaluator records its per-case verdict with `agentcore.note` and joins `agentcore.PLAN` as a pair.
- `evals/live.py --recommend <agent>[:<signal>]` asks AgentCore Optimization for a better system prompt for that agent
  from the run's recorded conversations (specs/024-agentcore-optimization): the report's `recommendation` block, never a
  metric; `--stack` refuses it. The signal table lives in `evals/optimize.py` and is copied in `qa/app.py` (kept equal by
  `tests/test_optimize.py`); console output names the change's size, never prompt text.
