# Contract: quality ledger records

Object key: `ledger/suite=<suite>/dt=<YYYY-MM-DD>/<ts>-<uuid8>.jsonl` (live and CI), `…/backfill.jsonl` (backfill).
One JSON object per line. Unknown keys are dropped by the writer; missing keys are null in Athena.

| Field | Type | Notes |
|---|---|---|
| `schema` | int | 1 |
| `ts` | string | ISO time of the write (UTC) |
| `day` | string | digest day `YYYY-MM-DD` (= `dt`) |
| `subject` | string | `digest`, `podcast`, `daily`, a story url, a golden metric name or case id |
| `attempt` | int | 1-based submit number; 0 = never submitted / call failed |
| `passed` | boolean | null when the record is a measurement only |
| `score` | double | judge facts kept, eval metric value |
| `codes` | array<string> | `topic_repeat`, `numbers_missing`, `ungrounded`, `unknown_story`, `duplicate`, `length`, `link`, `non_interest`, `too_few`, `too_many`, `shape`, `unsupported`, `no_submit`, `error`, `other`, `no_verdict` (judge agreement) |
| `detail` | string | ≤ 300 characters; never article text, prompts, cookies or secrets |
| `metrics` | map<string,double> | the run's / judge's EMF numbers, or backfilled daily metrics |
| `git_sha`, `model_id`, `prompt_hash`, `judge_model` | string | version tags |
| `trace_id` | string | X-Ray root of the Lambda invocation |
| `source` | string | `live`, `ci`, `backfill`, `pr`, `qa` |
| `op`, `bar` | string, double | the eval metric's comparison and bar (specs/021-history-chart-clarity); absent on older records |

Suites (`suite` partition): `podcast_check`, `digest_check`, `run`, `live_judge`, `feedback`, `golden_offline`,
`golden_live`, `judge_agreement` (specs/015-judge-agreement/contracts/ledger.md), `golden_pr` and `redteam`
(specs/014-eval-gate-redteam/contracts/gate.md; source `pr` or `ci`).

## Saved queries (Athena workgroup `quickread`, database `quickread_quality`, table `checks`)

1. `first-try-pass-rate`: share of days whose attempt-1 record passed, per check suite per week.
2. `attempts-and-fallbacks`: per day, attempts used by digest and podcast, and the run's fallback metrics.
3. `failure-mix`: count of each code per suite per week.
4. `by-version`: pass rate and average score per suite, `git_sha` and `prompt_hash`, ordered by first seen.
5. `judge-agreement`: owner vs judge agreement per day (specs/015-judge-agreement).
