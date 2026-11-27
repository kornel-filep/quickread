# Tasks: Quality ledger

- [x] T001 `quickread/ledger.py`: `codes()`, `write(suite, day, records)` (field allow-list, 300-char cap, never raises), `prompt_hash()`, CLI `python -m quickread.ledger <suite> <report.json>`; `tests/test_ledger.py` (FR-001, FR-003, FR-004)
- [x] T002 `quickread/agents.py`: digest and podcast agents return `attempts` (errors per submit) (FR-005); tests
- [x] T003 `quickread/daily.py`: `digest_check`, `podcast_check` and `run` records, including the failure path (US1); tests
- [x] T004 `quickread/judge.py`: per-summary and daily `live_judge` records; `quickread/feedback.py`: `feedback` record; tests
- [x] T005 `evals/offline.py --report`; CI deploy job writes `golden_offline`, eval-live job writes `golden_live`; `TF_VAR_git_sha` (FR-005)
- [x] T006 `infra/ledger.tf`: bucket, Glue database + table (projection), Athena workgroup, saved queries; Lambda env `LEDGER_BUCKET`, `GIT_SHA`, `MODEL_ID` and `s3:PutObject`; `var.git_sha`; tofu test; checkov (FR-002, FR-006)
- [x] T007 `infra/ci/main.tf`: deploy role may manage `quickread-quality-*`, the Glue database/table and the Athena workgroup, and write ledger objects
- [x] T008 `scripts/ledger_backfill.py` + tests (FR-007)
- [x] T009 Docs: `contracts/telemetry.md` (ledger section), README; `make check`; `/ponytail-review`
- [x] T011 Backfill day buckets start at midnight UTC (T010 found the 2026-11-27 run filed under 2026-11-26: buckets started at the run time, then a 456-day range past CloudWatch retention shifted them; boto3 timestamps are local time); test
- [x] T012 Athena kept map keys lowercase (`metrics['DigestFallback']` was null): JSON SerDe `case.insensitive = false`
- [ ] T010 After deploy: run the backfill, run the saved queries, confirm SC-001/SC-002 next morning

## Convergence (2026-11-27)

Converged for the code: FR-001 to FR-008 are built and tested. FR-001/003/004 `tests/test_ledger.py` (codes, attempts,
field allow-list and 300-character cap, never raises, CLI); FR-005 `test_daily.py` (attempts, run record, crashed
podcast, failed run), `test_judge.py`, `test_feedback.py`, `test_agents.py` (agents return `attempts`), CI steps in
`check.yml`; FR-002/006 `infra/ledger.tf` with `plan.tftest.hcl` assertions (private, versioned, enforced workgroup,
every Lambda gets `LEDGER_BUCKET` and `GIT_SHA`); FR-007 `tests/test_ledger_backfill.py` (metrics, logs, ratings, a day
with live records is skipped); FR-008 nothing removed from CloudWatch. `/ponytail-review`: backfill double-count and
first-try query fixed. T010 needs the deploy and AWS credentials.
