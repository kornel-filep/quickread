# Tasks: Semantic memory and repeat-story dedup

**Input**: `specs/007-semantic-memory/` (spec.md, plan.md, research.md, data-model.md, contracts/memory.md)

## Phase 1: Setup

- [x] T001 Add the S3 Vectors bucket `quickread-memory` and index `stories` (1024, float32, cosine, non-filterable url/title/source/summary) in `infra/main.tf`; pass `MEMORY_BUCKET` to the daily Lambda and the runtime
- [x] T002 IAM in `infra/main.tf`: daily Lambda gets `s3vectors:QueryVectors`, `GetVectors`, `PutVectors` on the index ARN and `bedrock:InvokeModel` on Titan V2; the runtime role gets `QueryVectors`, `GetVectors` and Titan V2
- [x] T003 [P] Deploy role in `infra/ci/main.tf`: `s3vectors:*` on `bucket/quickread-memory` and its index; Titan V2 for live evals
- [x] T004 [P] Test fakes in `tests/conftest.py`: deterministic bag-of-words embedder and in-memory vector index, wired into the `aws` fixture

## Phase 2: Foundational

- [x] T005 `quickread/memory.py`: `embed`, `nearest`, `remember`, `search`, `drop_repeats` per contracts/memory.md, with short client timeouts and the 3-error cap
- [x] T006 [P] `tests/test_memory.py`: repeat dropped, different story kept, window filter, error cap keeps candidates, remember embeds missing vectors, search period and shape

## Phase 3: User Story 1 - repeats skipped (P1)

- [x] T007 [US1] `quickread/daily.py`: `drop_repeats` after ranking, `remember` after `mark_sent` (try/except), `Repeats` and `MemoryErrors` in the log line and EMF
- [x] T008 [US1] `tests/test_daily.py`: a reworded story from another source the next day is skipped; a memory outage still sends the email and counts errors
- [x] T009 [US1] `infra/observability.tf`: `Repeats` and `MemoryErrors` on the dashboard, `quickread-memory-errors` alarm; `infra/tests/plan.tftest.hcl` asserts the index shape and the new alarm count

## Phase 4: User Story 2 - chat recall (P2)

- [x] T010 [US2] `quickread/agents.py`: `search_news` tool on the topics agent (validated query and days, untrusted wrapper, memory failure → tool error) and prompt lines
- [x] T011 [US2] `tests/test_agents.py`: tool validation, wrapper, failure path, and a scripted chat that answers from search results without touching the catalogue

## Phase 5: User Story 3 - evals (P2)

- [x] T012 [P] [US3] `evals/golden/dedup.jsonl`: at least 20 synthetic pairs, both labels, including same-topic-different-event pairs
- [x] T013 [P] [US3] `evals/golden/recall.jsonl`: at least 5 recall questions, including a "nothing found" case and an out-of-period story
- [x] T014 [US3] `evals/golden.py`: load and integrity checks for both files (ids, counts, labels, urls in stories)
- [x] T015 [US3] `evals/live.py`: dedup run (embed pairs, distances, accuracy, wrongly dropped) and recall run (real topics agent + `memory.search` over an in-memory index), new rows and bars; `tests/test_evals.py` covers the plumbing with fakes

## Phase 6: Polish

- [x] T016 [P] Update `specs/006-observability-evals/contracts/telemetry.md` and `contracts/evals.md`, `README.md` status, `infra/README.md` pre-merge step
- [x] T017 Run `make check`; fix findings
- [x] T018 `/ponytail-review` on the diff; resolve must-fix findings
