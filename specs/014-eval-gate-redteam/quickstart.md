# Quickstart: Eval regression gate and prompt-injection red team

1. Offline: `make check` passes; it covers the gate rules, red-team scoring and red-team integrity (`tests/test_gate.py`,
   `tests/test_evals.py`, golden integrity).
2. Live, on a machine with AWS credentials:
   `GUARDRAIL_ID=$(aws bedrock list-guardrails --query "guardrails[?name=='quickread'].id" --output text) make eval-live ARGS="--report build/eval-report.json"`
   prints the red-team table (each attack and its outcome) and the run's tokens and cost.
3. `uv run python evals/gate.py build/eval-report.json` against the committed baseline: PASS with all `same`.
4. Edit a copy of the report so `summary faithfulness (judge)` is 0.10 lower: the gate exits 1 and names it.
5. After `infra/ci` is applied and `AWS_EVALS_ROLE_ARN` is set: a PR touching `quickread/agents.py` runs `eval-gate`;
   a docs-only PR shows it skipped; the ledger has `golden_pr` and `redteam` records for the PR's commit.
