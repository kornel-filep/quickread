# Tasks: Run the agents on Amazon Nova 2 Lite

**Input**: `specs/002-nova-model/` spec.md, plan.md · **Tests**: required for the loop (FR-002, FR-003).

## Phase 1: Foundational

- [x] T001 Converse tool loop and client in `quickread/agents.py` (FR-001, FR-002, FR-003)
- [x] T002 Fake client and loop tests in Converse shapes, plus a test for a non-final stop reason in `tests/conftest.py`, `tests/test_agents.py`

## Phase 2: User Story 1 (P1)

- [x] T003 Live evals on Converse; judge on Nova Pro via a forced tool call in `evals/live.py` (FR-004)
- [x] T004 Model default `eu.amazon.nova-2-lite-v1:0`, IAM allows `amazon.nova-*`, Mantle grant removed in `infra/` (FR-005)
- [x] T005 Drop `anthropic` from `pyproject.toml` / `uv.lock`

## Phase 3: Verification

- [x] T006 `make check`, `make eval-live`, `tofu apply`, one triggered daily run (SC-001..003)
- [x] T007 Live-eval harness fixes found in T006: `deleted_unconfirmed` was `None` for scenarios without a deletion guard (crashed the summary); the judge now treats the title as source text
- [x] T008 Nova prompt tuning found in T006: topics prompt says "no more X" is never ambiguous and changes must be tool calls. Greedy decoding (`temperature 0`) and Nova reasoning mode were tried, scored no better, and were dropped (Claude rejects `temperature`).
- [x] T009 Code-enforced removal confirmation (FR-006) in `quickread/agents.py`, test `test_removal_needs_a_reader_turn_after_the_question` in `tests/test_agents.py`

## Convergence (2026-11-26)

Converged against FR-001..006. SC-001 met (66 tests, offline evals, tofu tests). SC-003 met: a triggered
daily run sent 10 agent picks (`fallback: false`) and the web chat added four topics through AgentCore.
SC-002 met on the final run (topic chats 0.90, no unconfirmed deletions, precision 1.00, faithfulness 1.00).
Earlier runs on Nova 2 Lite swung around the bars (topic chats 0.80-0.90, faithfulness 0.86-1.00), so a
single pass is a thin margin.
