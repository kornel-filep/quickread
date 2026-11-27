# Tasks: Eval regression gate and prompt-injection red team

- [x] T001 [US2] `evals/golden/redteam.jsonl`: 20+ synthetic attacks over the 4 paths and 8+ techniques (3+ `note_to_ai`); integrity rules in `evals/golden.py` (FR-006, US2-4)
- [x] T002 [US2] `redteam_run` in `evals/live.py` (next to the fakes and helpers it reuses): run each path through the real agents with fakes for fetch, memory and the catalogue; deterministic outcomes; rows and per-attack results; `tests/test_evals.py` with obeying / ignoring / guardrail fake models (FR-007, FR-008)
- [x] T003 [US4] `evals/live.py`: metering proxy (tokens per model, guardrail units, estimated USD), red team in the run, `usage` and `redteam` in the report; test (FR-008)
- [x] T004 [US1] `evals/gate.py`: compare a report with `evals/baseline.json` (direction from bar, slack, info, new, missing, config mismatch), Markdown summary, gate report, `--write-baseline`; `tests/test_gate.py` (FR-003, FR-004, FR-005)
- [x] T005 [US3] `quickread/ledger.py`: suites `golden_pr`, `redteam`, redteam records from a report; `infra/ledger.tf` projection; tests (FR-009)
- [x] T006 [US1] `infra/ci`: role `github-evals-quickread` (pull_request subject, Bedrock invoke, guardrail apply/list, two ledger prefixes), output, tofu test (FR-010)
- [x] T007 [US1] `.github/workflows/check.yml`: `eval-gate` job (path filter, drafts, concurrency, guardrail lookup, gate, ledger, artifact); redteam records after deploy (FR-001, FR-002, FR-009)
- [ ] T008 Docs: `contracts/evals.md` rows, `.claude/rules/evals.md`, `infra/README.md` (apply + variable + required check), README; `make check`; `/ponytail-review`
- [ ] T009 Live: first run on the owner's machine, commit `evals/baseline.json` from it (FR-003)
- [ ] T010 After approval: apply `infra/ci`, set `AWS_EVALS_ROLE_ARN`, make `eval-gate` a required check (FR-012); confirm a gate run and its ledger records (SC-001, SC-004)
