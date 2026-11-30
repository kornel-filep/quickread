# Quickstart: AgentCore Evaluations next to the homemade evals

## 1. Offline (no AWS)

```sh
UV_PYTHON=3.13 make check
```

Expect the new tests to pass: every `Evaluate` request the runner builds validates against botocore's service model;
documents carry the scope, operation names and content of [contracts/agentcore-input.md](contracts/agentcore-input.md);
assertions and expected responses come from the golden cases (data-model.md, Ground truth); pairs count agreement
as in research R6; a failed request, an error result and the time limit become "not scored" reasons; the homemade
judge prompt is byte-identical to before; `infra/qa/judge_rubric.txt` contains `judge.RULE`; `--agentcore` with
`--stack` is refused; the QA API refuses a non-boolean `agentcore`; the run form, run page and comparison show the
setting; `tofu test` in `infra/qa` plans the evaluator and the new permissions.

## 2. A local live run (AWS credentials for the QuickRead account)

```sh
export AGENTCORE_EVALUATOR_ID=$(tofu -chdir=infra/qa output -raw agentcore_evaluator_id)
export AGENTCORE_EVALUATOR_ARN=$(tofu -chdir=infra/qa output -raw agentcore_evaluator_arn)  # specs/024 recommendations
AWS_PROFILE=... uv run python evals/live.py --only summaries,chats --agentcore --report build/live.json
jq '.agentcore.pairs[] | {name, agreement, both_pass, both_fail, only_agentcore_fails, only_quickread_fails}' build/live.json
jq '.metrics[] | select(.name | startswith("agentcore") or startswith("judge "))' build/live.json
```

Expect: the homemade rows and PASS or FAIL as in a run without `--agentcore` (SC-005); `agentcore scored (info)` at
least 0.9 (SC-001); one agreement row per pair of the chosen sections; the AgentCore part under 10 minutes (SC-003);
`agentcore cost usd (info)` next to `judge cost usd (info)` and `eval cost usd (info)` (SC-004). If every result says the same error (for
example a validation message about the spans), the span format of research R3 needs the change the message names:
the run itself still passes or fails on its homemade checks.

## 3. From the QA dashboard

1. Open https://quickread-qa.kfilep.me, tick "AgentCore Evaluations", pick summaries and topic chats, start the run.
2. The run list shows "AgentCore on"; the run page's setup says "AgentCore Evaluations: on".
3. When it finishes, the run page section "AgentCore vs QuickRead" shows each pair's counts and agreement rate, the
   disagreeing cases with both verdicts and AgentCore's explanation, and the AgentCore cost and time next to the
   homemade judge's (SC-002: the faithfulness pair is the first row).
4. Compare it with a run of the same settings without AgentCore: the setup table marks "AgentCore Evaluations" as
   differing and the homemade metrics compare as usual.
5. The history page charts `agentcore ... (info)` rows from that day on.

## 4. Refusals and isolation

```sh
uv run python evals/live.py --stack build/stack.json --agentcore   # exits: AgentCore needs the in-process agents
```

A run with `--agentcore` and no `AGENTCORE_EVALUATOR_ID` reports the QuickRead-rubric results as "not available"; the
built-in evaluators still run.

## 5. Infrastructure

First PR: the deploy on merge gives the QA build role `bedrock-agentcore:Evaluate`; the built-in evaluators run and
the QuickRead-rubric rows say "not available". Second PR (after the owner applies its `infra/ci` grant,
`bedrock-agentcore:CreateEvaluator` on `*` for the `App=quickread-qa` tag): the deploy adds
`aws_bedrockagentcore_evaluator.quickread_faithfulness` (level TRACE, judge `eu.amazon.nova-pro-v1:0`, instructions
from `infra/qa/judge_rubric.txt`), the CodeBuild variables `AGENTCORE_EVALUATOR_ID` and `AGENTCORE_EVALUATOR_ARN`
(specs/024's recommendations) and the build role's `bedrock:InvokeModelWithResponseStream`. No change in `infra/` or
production roles.
