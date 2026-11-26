---
description: "Tasks for the QuickRead MVP daily digest"
---

# Tasks: QuickRead MVP daily digest

**Input**: Design documents from `specs/001-mvp-daily-digest/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Required. The spec has a quality story (US4) and the constitution requires a test for
every non-trivial piece of logic.

## Format: `[ID] [P?] [Story] Description`

## Phase 1: Setup

- [x] T001 Create `pyproject.toml` (runtime deps: anthropic[bedrock], bedrock-agentcore, feedparser, boto3; dev: pytest, moto) and empty `quickread/__init__.py`
- [x] T002 [P] Create `Makefile` with `check`, `eval-live`, `build` targets and `scripts/check.sh`

## Phase 2: Foundational

- [x] T003 Topic catalogue store with validation (data-model.md Topic.name, Topic.category, Topic.kind, Topic.keywords, Topic.weight), transactional history and undo (data-model.md Topic change.*) in `quickread/topics.py`
- [x] T004 [P] Tests for T003 (add, duplicate add, update with stale version, remove, undo exactness, undo of undo is refused, validation errors) in `tests/test_topics.py`
- [x] T005 Tool-use loop over a Claude client with tool dispatch, iteration cap, refusal and error handling in `quickread/agents.py`
- [x] T006 [P] Test the loop with a fake client (tool call then final text; unknown tool; tool error; cap reached) in `tests/test_agents.py`

## Phase 3: User Story 1 - Daily digest email (P1)

**Goal**: one daily email with picks from the feeds that match interests and no non-interests.

**Independent test**: `tests/test_daily.py` runs the whole handler on fixture feeds with moto and a stubbed agent and checks the sent email.

- [x] T007 [P] [US1] Feed fetch with timeout/size cap, feedparser parsing, HTML-to-text, link normalisation, English filter, max-age and dedupe in `quickread/collect.py`
- [x] T008 [P] [US1] Tests for T007 (normalisation, tracking params, non-web links, German/Spanish/Hungarian dropped, malformed feed, dedupe) with fixtures in `tests/fixtures/` and `tests/test_collect.py`
- [x] T009 [P] [US1] Non-interest hard filter and weighted keyword ranking in `quickread/rank.py`
- [x] T010 [P] [US1] Tests for T009 (word boundaries, non-interest wins over interest, title double weight, tie by freshness, zero-score dropped) in `tests/test_rank.py`
- [x] T011 [US1] Digest validation (data-model.md Digest item.url, Digest item.summary, Digest item.reason, item count), fallback digest, HTML/text email rendering with escaping, storage with once-per-day condition, sent markers (data-model.md Sent marker.ttl), SES send in `quickread/digest.py`
- [x] T012 [P] [US1] Tests for T011 in `tests/test_digest.py`
- [x] T013 [US1] Digest agent: `read_article` (candidate URLs only, capped) and `submit_digest` (validated, errors returned to the model), prompt, `run_digest_agent()` in `quickread/agents.py`
- [x] T014 [US1] AgentCore entrypoint dispatching `digest`/`topics` per contracts/agent-runtime.md in `main.py`
- [x] T015 [US1] Daily Lambda handler: empty catalogue email, collect, rank, invoke runtime, validate, fallback, store, send, failure email in `quickread/daily.py`
- [x] T016 [US1] End-to-end test of T015 with moto, fixture feeds and a stubbed runtime (normal, agent error → fallback, no matches, empty catalogue, second run same day sends nothing, failure email) in `tests/test_daily.py`

## Phase 4: User Story 2 - Manage topics by chatting (P2)

**Goal**: the topics agent edits the catalogue through tools; history and undo work.

**Independent test**: `tests/test_agents.py` drives the topics agent with a scripted fake model and checks the stored catalogue.

- [x] T017 [US2] Topics agent tools (`list_topics`, `add_topic`, `update_topic`, `remove_topic` with `confirmed` flag, `undo_last_change`), prompt with injection guard and per-session history in `quickread/agents.py`
- [x] T018 [US2] Tests for T017 (remove without confirmation refused, tool errors returned to the model, history kept across turns) in `tests/test_agents.py`

## Phase 5: User Story 3 - Private web view (P3)

**Goal**: password-protected pages per contracts/web.md.

**Independent test**: `tests/test_web.py` calls the handler with Function URL events.

- [x] T019 [US3] Web handler: sign-in, signed cookie, routes, escaping, security headers, chat via the runtime in `quickread/web.py`
- [x] T020 [US3] Tests for T019 (unauthenticated redirect on every route, wrong password, tampered/expired cookie, digest page escapes markup, chat calls runtime with a stable session id) in `tests/test_web.py`

## Phase 6: User Story 4 - One-command quality checks (P1 after US1 to US3)

**Goal**: `make check` runs everything offline; `make eval-live` runs live agents.

- [x] T021 [P] [US4] Labelled article set (≥ 40 items: interested / neutral / not interested, plus non-English) and topic catalogue in `evals/data/articles.jsonl`, `evals/data/topics.json`
- [x] T022 [P] [US4] Topic-change scenarios (tool-call sequences with expected catalogues) in `evals/data/topic_scenarios.json`
- [x] T023 [P] [US4] Adversarial digest outputs in `evals/data/adversarial_digests.json`
- [x] T024 [US4] Offline eval runner printing metrics against bars (precision@10 ≥ 0.7, leak@15 = 0, topic scenarios 100%, adversarial 100%) in `evals/offline.py`
- [x] T025 [US4] Live eval runner (topic-chat scenarios with expected catalogues; digest agent on the labelled set) in `evals/live.py` with scenarios in `evals/data/live_topic_chats.json`
- [x] T026 [US4] `scripts/check.sh`: pytest, offline evals, `tofu fmt -check` and `tofu validate` when available

## Phase 7: Infrastructure and polish

- [x] T027 OpenTofu: table, secret, SES identity, code bucket and objects, AgentCore runtime + role, two Lambdas + roles + Function URL, scheduler, log retention, budget alarm in `infra/*.tf`, `infra/terraform.tfvars.example`, `infra/README.md`
- [x] T028 `scripts/build.sh` producing `build/lambda.zip` (x86_64 wheels) and `build/agent.zip` (arm64 wheels)
- [x] T029 [P] GitHub Actions workflow running `make check` on pull requests in `.github/workflows/check.yml`
- [x] T030 Update `README.md` status and commands

## Dependencies

- T003 → T013/T017/T019; T005 → T013/T017; T007, T009, T011 → T015; T013 → T014 → T015.
- US1 is the MVP. US2 needs T003/T005. US3 needs US2's runtime contract. US4 needs US1 to US3.

## Parallel examples

- After T001: T003, T005, T007, T009 in parallel (different files).
- Eval data T021 to T023 in parallel.

## Implementation strategy

Build US1 end to end with a stubbed agent first, then the agents, then the web view, then evals
and infrastructure. Stop and run `make check` after each phase.

## Phase 8: Convergence

- [x] T031 Narrow the runtime role's model permissions to Anthropic foundation models and the account's inference profiles; keep only the unverified `bedrock-mantle:CreateInference` resource as a documented shortcut per Constitution V (partial)
- [x] T032 Reject digest summaries longer than 4 sentences in `quickread/digest.py` validation, with a test, per FR-007 (partial)
