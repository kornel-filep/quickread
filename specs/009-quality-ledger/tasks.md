# Tasks: Quality ledger

- [ ] T001 `quickread/ledger.py`: `codes()`, `write(suite, day, records)` (field allow-list, 300-char cap, never raises), `prompt_hash()`, CLI `python -m quickread.ledger <suite> <report.json>`; `tests/test_ledger.py` (FR-001, FR-003, FR-004)
- [ ] T002 `quickread/agents.py`: digest and podcast agents return `attempts` (errors per submit) (FR-005); tests
- [ ] T003 `quickread/daily.py`: `digest_check`, `podcast_check` and `run` records, including the failure path (US1); tests
- [ ] T004 `quickread/judge.py`: per-summary and daily `live_judge` records; `quickread/feedback.py`: `feedback` record; tests
- [ ] T005 `evals/offline.py --report`; CI deploy job writes `golden_offline`, eval-live job writes `golden_live`; `TF_VAR_git_sha` (FR-005)
- [ ] T006 `infra/ledger.tf`: bucket, Glue database + table (projection), Athena workgroup, saved queries; Lambda env `LEDGER_BUCKET`, `GIT_SHA`, `MODEL_ID` and `s3:PutObject`; `var.git_sha`; tofu test; checkov (FR-002, FR-006)
- [ ] T007 `infra/ci/main.tf`: deploy role may manage `quickread-quality-*`, the Glue database/table and the Athena workgroup, and write ledger objects
- [ ] T008 `scripts/ledger_backfill.py` + tests (FR-007)
- [ ] T009 Docs: `contracts/telemetry.md` (ledger section), README; `make check`; `/ponytail-review`
- [ ] T010 After deploy: run the backfill, run the saved queries, confirm SC-001/SC-002 next morning
