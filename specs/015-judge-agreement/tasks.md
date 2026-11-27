# Tasks: Judge agreement

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/ledger.md](contracts/ledger.md)

## Phase 1: Setup

- [x] T001 Move the paged rating query from `evals/feedback.py` to `quickread/feedback.py` as `ratings()`; `evals/feedback.py` uses it.

## Phase 2: User Story 1 - the judge is checked against the owner (P1)

- [x] T002 [US1] Tests first in `tests/test_agreement.py`: kappa reproduces the published example (0.4), undefined kappa when every label is the same, the interval and the "too few ratings" note, no-verdict stories left out, validation of malformed judge output, `run()` with moto ratings/topics/digest and a fake judge writes one `judge_agreement` object (stories + summary), no ratings writes nothing.
- [x] T003 [US1] `quickread/agreement.py`: `usefulness()` (batched forced tool call, validated output), `metrics()`, `note()`, `run(day)` (200 most recent ratings, ledger write).
- [x] T004 [US1] `quickread/judge.py`: the handler runs `agreement.run(day)` after the faithfulness sample, also on skipped days; update `tests/test_judge.py`.
- [x] T005 [US1] `quickread/ledger.py` SUITES and `infra/ledger.tf` projection enum gain `judge_agreement`; `specs/010-quality-ledger/contracts/ledger.md` lists it.
- [x] T006 [US1] `infra/main.tf`: judge role `dynamodb:Query` limited to LeadingKeys `FEEDBACK`, `TOPIC`.

## Phase 3: User Story 2 - the trend is chartable (P1)

- [x] T007 [US2] `infra/ledger.tf`: saved query `judge-agreement` (contracts/ledger.md); infra tests still pass.

## Phase 4: Polish

- [x] T008 README: one paragraph on judge agreement and the saved query.
- [x] T009 `make check`; `/ponytail-review` on the diff.

## Converge (2026-11-27)

Converged: every FR maps to code and a test (FR-001/005 `agreement.usefulness`/`run`, FR-002/003 `metrics`/`note`,
FR-004 ledger suite + saved query, FR-006 judge role `Query` limited to `FEEDBACK`/`TOPIC`). SC-001 and SC-003 are
checked live after deploy; SC-002 is `test_kappa_matches_the_published_example`.
