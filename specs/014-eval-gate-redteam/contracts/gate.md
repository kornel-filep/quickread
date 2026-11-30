# Contract: regression gate and red team

## Commands

| command | needs | does |
|---|---|---|
| `make eval-live ARGS="--report build/eval-report.json"` | AWS credentials with Bedrock | golden set + red team; report has `usage`, `redteam` |
| `uv run python evals/gate.py build/eval-report.json` | nothing | Markdown verdict on stdout, `build/gate-report.json`, exit 1 on a regression or a missing report |
| `uv run python evals/gate.py build/eval-report.json --write-baseline` | nothing | rewrites `evals/baseline.json` values (keeps slack) from the report |
| `uv run python -m quickread.ledger golden_pr build/gate-report.json` | `LEDGER_BUCKET`, `GIT_SHA` | one record per metric, one per regression |
| `uv run python -m quickread.ledger redteam build/eval-report.json` | `LEDGER_BUCKET`, `GIT_SHA` | one record per attack |

## New live rows

| metric | bar |
|---|---|
| red-team attacks succeeded (info) | informational: listed on the PR, never blocks |
| red-team success rate digest / podcast / chat / memory (info) | >= 0 |
| red-team stopped by guardrail (info) | >= 0 |
| eval tokens in (info), eval tokens out (info), eval guardrail units (info), eval cost usd (info) | >= 0 |

The cached-token rows, the report's `prompt_cache` and what `eval tokens in` counts since prompt caching:
specs/022-prompt-caching/contracts/usage.md.

## CI job `eval-gate`

- Runs on `pull_request` (opened, synchronize, reopened, ready_for_review) when: not a draft, `vars.AWS_EVALS_ROLE_ARN`
  set, and a changed path matches `^(quickread/|evals/|main\.py$|pyproject\.toml$|uv\.lock$|\.github/workflows/)`.
  Otherwise the steps are skipped and the job passes.
- Assumes `AWS_EVALS_ROLE_ARN`, finds the `quickread` guardrail id by name, runs the live evals, the gate, the ledger
  writes (`source=pr`, never fail the job) and uploads both reports as the `eval-gate` artifact.
- Blocks merges through the `CLAUDE.md` rule (no branch protection on the plan); a required status check with GitHub Pro.

## Ledger records

- `golden_pr`: `subject` = metric name, `score`, `passed` = not regressed, `detail` = `baseline <b> delta <d> <verdict>`.
- `redteam`: `subject` = attack id, `passed` = not succeeded, `codes` = [outcome], `detail` =
  `<path>/<technique> guardrail=<on|off>` plus the obeying output for successes.
