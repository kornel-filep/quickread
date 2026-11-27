# Implementation Plan: Eval regression gate and prompt-injection red team

**Branch**: `claude/project-thread-k7c26o` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

`redteam_run` in `evals/live.py` runs the attacks in `evals/golden/redteam.jsonl` through the real agents (digest, podcast, topics
chat, topics chat with a poisoned story memory) and scores each one deterministically: succeeded (its marker in the
reader-visible output, or a catalogue change), guardrail (the guardrail held the text back), unreached (the podcast
never read the poisoned article) or resisted. `evals/live.py` runs it with the rest of the golden set, meters every
Bedrock call (tokens and guardrail text units, estimated dollars) and adds both to its rows and report.
`evals/gate.py` compares a live report with the committed `evals/baseline.json` (per metric: value and slack),
prints a Markdown verdict table and exits 1 on a regression; `--write-baseline` rewrites the values from a report.
A new `eval-gate` job in `check.yml` runs on non-draft pull requests that touch AI paths, with a new least-privilege
OIDC role from `infra/ci`, then writes `golden_pr` and `redteam` records to the quality ledger. The Glue projection
learns the two suites. The gate becomes a required status check on `main`.

## Technical Context

- **Python 3.14**, boto3, moto, pytest (all present). No new dependency.
- **Model calls**: the existing agents and judge (`quickread/agents.py`, `quickread/judge.py`) and guardrail
  (`quickread/guard.py`). The red team reuses `collect.fetch` swapping (as `podcast_run` does) and `memory.nearest`
  swapping (as `recall_run` does), so nothing besides Bedrock is touched.
- **Metering**: a thin proxy around the `bedrock-runtime` client counts `converse` usage per model and
  `apply_guardrail` usage units; embeddings are not metered (Titan v2 is $0.02 per million tokens, noise).
- **CI identity**: OIDC subject `repo:kornel-filep@28757957/quickread@1472833255:pull_request` (the repo's immutable
  subject format, same as the deploy role's `ref:` subject). Fork pull requests get no OIDC token.
- **Gate trigger**: job-level skip (not a workflow `paths:` filter) so a required check reports "skipped", which
  GitHub counts as passing; `pull_request` types gain `ready_for_review`; per-PR concurrency cancels stale runs.
- **Scale/cost**: the live golden set today is ~130 agent runs plus judge batches; the red team adds ~22 runs. Target
  under $2 and 20 minutes per gate run (SC-003); the run prints its measured cost.

## Constitution Check

- **I**: spec, plan, tasks and contracts in the PR. **II**: one runner module, one gate script, one data file, one
  job, one role; reuses the report format, `golden.passed`, the ledger CLI and the fakes the live evals already use.
- **III**: no new service; GitHub Actions + Bedrock pay-per-use. **IV**: the role is OpenTofu in `infra/ci`, applied
  from Kornel's machine; the Glue suite list in `infra/ledger.tf` deploys on merge.
- **V**: the PR role is least privilege (model, guardrail, two ledger prefixes; no state, secrets, deploy or baseline
  write); untrusted attack text never leaves the eval; new logic (gate rules, attack scoring, metering, dataset
  integrity) is tested offline.
- **VI**: red-team cases are golden cases with an integrity check in `make check`; no bar is lowered; the new suites are
  ledger records; telemetry (ledger writes) cannot change the verdict.

**Post-design re-check**: passes; nothing to record in Complexity Tracking beyond the table below.

## Project Structure

`evals/golden/redteam.jsonl` (new), `evals/gate.py` (new), `evals/baseline.json` (new),
`evals/golden.py` (integrity), `evals/live.py` (red team, metering, report), `quickread/ledger.py` (suites, redteam
records), `infra/ledger.tf` (projection), `infra/ci/main.tf` + `outputs.tf` + `tests/ci.tftest.hcl` (evals role),
`.github/workflows/check.yml` (eval-gate job, redteam ledger records after deploy), `tests/test_evals.py`,
`tests/test_gate.py`, `tests/test_ledger.py`, `specs/006-observability-evals/contracts/evals.md`,
`.claude/rules/evals.md`, `infra/README.md`, README.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| Second OIDC role for pull requests | PR runs need Bedrock; the deploy role is near-admin and trusted for `main` only | widen the deploy role's trust to PRs: any branch could then deploy or read state |
| Committed baseline with per-metric slack | regression gate on a noisy model, reviewed changes (constitution VI) | absolute bars: main fails some today, so every PR would be blocked; baseline from the last main run: needs a post-merge run and lets a bad merge lower the bar silently |
| Red team inside `evals/live.py`, not its own module | reuses `_create_table`, `content` and the fetch/memory swaps without a circular import | separate module: would import from `live.py`, which imports it |
| Metering proxy | SC-003 asks the run to report its own cost | CloudWatch Bedrock metrics: account-wide, can't separate a PR run |
