# Tasks: Claude as an optional model

- [x] T001 `pyproject.toml`/`uv.lock`: `anthropic` in the `agent` group (complexity table)
- [x] T002 `quickread/claude.py`: key lookup, client, request/response translation, thinking replay (FR-001, FR-003)
- [x] T003 `quickread/agents.py`: `converse` router; `run` uses it; provider span attributes (FR-001, FR-002, FR-005)
- [x] T004 `quickread/judge.py`: `verdicts` uses `agents.converse` (FR-002)
- [x] T005 `evals/live.py`: `--model`, `--judge`, equal-id refusal, client before moto (FR-004)
- [x] T006 `infra/main.tf`: secret + runtime read; `infra/tests/plan.tftest.hcl` asserts it; `infra/README.md` bootstrap (FR-007)
- [x] T007 Contracts: `specs/006-observability-evals/contracts/telemetry.md` and `evals.md` (FR-004, FR-005)
- [x] T008 Tests: `tests/test_claude.py` (translation, replay, routing, key, tool loop on a fake client), live flags
- [x] T009 `make check`; `/ponytail-review`

## Converge (2026-11-27)

Converged: FR-001..FR-007 are implemented and tested (`tests/test_claude.py`: translation, thinking replay, routing,
guardrail stays on Bedrock, judge on Claude, key lookup, eval flag refusal; `tests/test_obs.py`: provider attribute;
`infra/tests/plan.tftest.hcl`: secret, runtime read, Nova default). `/ponytail-review` found one gap, fixed: a Claude
judge cannot be forced to call `record_verdicts`, so a prose answer now yields no verdicts (items count as
unsupported) instead of crashing. Live Claude scores are unverified until an API key is stored.
