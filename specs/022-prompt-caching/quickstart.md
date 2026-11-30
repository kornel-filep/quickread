# Quickstart: validate prompt caching

Contracts: [usage.md](contracts/usage.md), [qa-api.md](contracts/qa-api.md), [telemetry.md](contracts/telemetry.md).

## 1. Offline (no AWS)

```sh
make check
```

Expect the new tests to pass: cache points after the system prompt and on the last two user messages only, the
conversation and the topic chat's stored session left without marks, no marks for a model outside Nova and Claude or
with `PROMPT_CACHE=off`, an unmarked resend after a refused marked call, the Claude `cache_control` mapping, four-bucket
metering and pricing, the span's cache attributes, the daily run's agent usage metrics (zeros on a failed call), and
the QA switch (default on, non-boolean refused, `null` for old builds).

## 2. Live A/B on the golden set (AWS credentials with Bedrock; SC-001, SC-002)

```sh
uv run python evals/live.py --only ranking,summaries --report build/cached.json
PROMPT_CACHE=off uv run python evals/live.py --only ranking,summaries --report build/uncached.json
uv run python evals/gate.py build/cached.json && uv run python evals/gate.py build/uncached.json
```

Expect `prompt_cache` true and false in the two reports; `eval cached tokens read (info)` above 0 only in the cached
one; about the same `eval tokens in (info)` in both. The agent input cost of the model under test, from
`usage.tokens["eu.amazon.nova-2-lite-v1:0"]` priced as in research R5, at least 30% lower in the cached report. Both
gate verdicts free of regressions.

## 3. QA dashboard (SC-004)

On quickread-qa.kfilep.me, Runs: start a Summaries run as it is (caching on), then one with "Prompt caching"
unticked. Tick both and compare: the setup table shows "Prompt caching" on and off, marked as differing; the info rows
show cached tokens read and written and a lower cost for the cached run. An older run shows "not recorded".

## 4. Pull request eval gate (edge case: PR stacks)

The PR's `eval-gate` job runs the deployed PR agents, which cache by default. Expect no regression against
`evals/baseline.json` and cached tokens above 0 in the uploaded `eval-report.json` rows.

## 5. Production (SC-003, SC-005)

After the deploy, the next 07:00 run: the daily Lambda's EMF line and the ledger's `run` record carry
`DigestInputTokens` ... `DigestCostUsd` and the podcast keys. The QA history page shows a "Digest agent cost (USD)"
point for that day and none before it. No new errors in the runtime log; a `prompt_cache_refused` span event means a
provider refused the marks and the run went on without them.
