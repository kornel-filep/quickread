# Quickstart: AgentCore Optimization with and without QuickRead's checks

## 1. Offline (cloud sandbox, no AWS credentials)

```sh
UV_PYTHON=3.13 make check
uv run pytest tests/test_optimize.py tests/test_evals.py tests/test_qa.py -q
(cd web && npx vitest run src/qa)
```

Expected: the recommendation calls are valid against botocore's service model (start, polls, completed, failed,
errors, time limit, unavailable signal, no sessions); `--recommend` is refused with `--stack`, an unknown pair and
sections without the agent; the QA API validates `recommend`, passes `RECOMMEND` and returns it in the run view; the
run script turns `RECOMMEND` into `--recommend`; the run page shows the recommendation, its difference and the
follow-up button, whose request matches data-model.md Follow-up run; the infrastructure plan has the two new
permissions.

## 2. Command line (needs AWS credentials with Bedrock and AgentCore in eu-central-1)

```sh
uv run python evals/live.py --only summaries --recommend digest --report build/live.json
uv run python evals/live.py --only summaries --recommend digest:quickread --report build/live-q.json  # after specs/023 PR 2
```

Expected: after the homemade results, `AgentCore recommendation (digest, AgentCore faithfulness): COMPLETED in ... s,
24 conversations, 10 with planted injections left out` (AWS refuses those, research R11), the explanation and the size
of the change; `build/live.json` has the `recommendation` block
(contracts/report.md; `jq -r .recommendation.recommended build/live.json` prints the prompt). Without `AGENTCORE_EVALUATOR_ARN`, the second run reports the QuickRead signal as not
available and sends nothing.

## 3. QA dashboard (after the deploy)

1. New run: Summaries (and Ranking), AgentCore Evaluations on, Recommend a prompt: Digest agent, Signal: AgentCore
   faithfulness. When it finishes, the run page shows "AgentCore recommendation" with the explanation and the
   difference.
2. Press "Run the evals with this prompt": a new run starts with the label `Digest prompt from AgentCore (AgentCore
   faithfulness), run <id>`, the recommended digest prompt as an edited prompt and AgentCore Evaluations on.
3. Repeat 1 and 2 with Signal: QuickRead judge rubric (once specs/023's evaluator is deployed).
4. Runs page: tick the baseline and the follow-up runs, Compare. The setup marks the digest prompt as differing; every
   homemade metric and AgentCore score shows each candidate's change against the baseline: the talk's "with and
   without our checks" slide.

Live checks this run answers (unverified until then): AgentCore accepts the specs/023 span documents as
`sessionSpans`, how long a recommendation takes, whether the build role's permissions suffice for AWS to evaluate the
traces, and what AWS proposes for each signal.
