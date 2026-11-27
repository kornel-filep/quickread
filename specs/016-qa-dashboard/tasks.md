# Tasks: QuickRead QA dashboard

**Input**: [plan.md](plan.md), [spec.md](spec.md), [data-model.md](data-model.md), [contracts/qa-api.md](contracts/qa-api.md)
**Tests**: required by constitution V for new logic (validation, run guard, query shaping, `--only`).

## Phase 1: Setup

- [X] T001 Create the `qa` Python package (`qa/__init__.py`) and add it to mypy files and ruff/pytest paths in `pyproject.toml`
- [X] T002 [P] Add the QA UI build: `web/vite.qa.config.ts` (root `web/qa`, public dir `web/public`, out `web/dist-qa`), `web/qa/index.html`, `web/qa/src/main.tsx`; include `qa` in `web/tsconfig.json`, the `lint` and `build` scripts in `web/package.json`, `dist-qa` in `.gitignore`

## Phase 2: Foundational

- [X] T003 Move POST body parsing out of `handler` into `json_body(event)` in `quickread/web.py` (no behaviour change; `tests/test_web.py` keeps passing)
- [X] T004 [P] `quickread/ledger.py` `main`: optional third argument `source` (default `ci`); test in `tests/test_ledger.py`
- [X] T005 [P] `evals/live.py`: `--only` with sections `chats, ranking, summaries, podcasts, dedup, recall, guardrail` (data-model.md Suites), rows per section, `sections` in the report; unknown section or `guardrail` without `GUARDRAIL_ID` is an argument error; tests in `tests/test_evals.py`
- [X] T006 [P] `evals/offline.py`: `op` and `bar` per metric in the report
- [X] T007 `qa/app.py` skeleton: handler with static files, login/logout and the session check reusing `quickread.web` (contracts/qa-api.md general rules); `GET /api/config` from env `QA_MODELS`, `QA_JUDGES` and the suite list; tests in `tests/test_qa.py`
- [X] T008 `infra/qa/` root module: versions, variables (`domain`, `region`, `git_sha`, `qa_models`, `qa_judges`, `src_zip`, `code_zip`), secret `quickread/qa`, bucket `quickread-qa-<account>` (private, versioned, `runs/` and old-version expiry), Lambda + role + log group + Function URL, ACM cert, CloudFront, Route 53 records for `quickread-qa.<domain>`, outputs

## Phase 3: User Story 1 - See quality over time (P1) MVP

**Independent test**: with stubbed Athena rows, `GET /api/history` returns eval and production points; the History page draws one chart per metric.

- [X] T009 [US1] `qa/app.py`: `athena(queries)` (start all, poll ≤ 25 s, read pages, typed values), the two fixed queries with the start day as execution parameter (research R3, R4), `GET /api/history?days=N` (data-model.md Eval point, Production point; `days` 1..730); 502 on failure; tests
- [X] T010 [US1] QA Lambda IAM in `infra/qa/main.tf`: Athena on workgroup `quickread`, Glue read on `quickread_quality`, ledger bucket read of `ledger/*` and read/write of `athena-results/*`
- [X] T011 [P] [US1] `web/qa/src/Trend.tsx`: SVG time chart (points per model colour, pass/fail fill, focusable points with commit/model/judge/source), empty state
- [X] T012 [US1] `web/qa/src/App.tsx` (header, tabs History/Runs, theme toggle, sign out, Login with QA title) and `web/qa/src/History.tsx` (period select, production charts, eval charts grouped offline/live); `web/src/pages/Login.tsx` gets optional `title`/`description`; tests in `web/qa/src/App.test.tsx`

## Phase 4: User Story 2 - Start a run (P1)

**Independent test**: `POST /api/runs` with valid input calls `StartBuild` with the overrides; each refusal case returns 400/409 and starts nothing.

- [X] T013 [US2] `scripts/qa_run.sh` per contracts/qa-api.md run executor (guardrail lookup by name, live and offline reports, S3 copy, ledger with source `qa`, exit status)
- [X] T014 [US2] CodeBuild project `quickread-qa-evals` in `infra/qa/main.tf`: S3 source object from `git archive`, inline buildspec running `scripts/qa_run.sh`, ARM small, concurrency 1, 60-min timeout, log group with retention, role (Bedrock models/guardrail, `quickread/anthropic` secret, `runs/*` and ledger `ledger/*` put); QA Lambda may `StartBuild`/`BatchGetBuilds`/`ListBuildsForProject` on it
- [X] T015 [US2] `qa/app.py` `POST /api/runs`: validate data-model.md Run.suites, Run.model, Run.judge (judge ≠ model), Run.guardrail; 409 when a recent build is in progress; `start_build` with env overrides; tests for every refusal and the happy path
- [X] T016 [US2] `web/qa/src/Runs.tsx` new-run form (suite checkboxes, model and judge selects, guardrail switch, start, error display); tests

## Phase 5: User Story 3 - Follow runs (P2)

**Independent test**: stubbed builds and S3 reports give the run list and a run page with metrics against bars.

- [X] T017 [US3] `qa/app.py` `GET /api/runs` and `GET /api/runs/<id>`: build → data-model.md Run (Run.id, Run.status mapping), reports from S3 (missing = none); tests
- [X] T018 [US3] `web/qa/src/Runs.tsx` run list and `web/qa/src/Run.tsx` run page (metrics vs bars, failures, log link, auto-refresh while queued/running); tests

## Phase 6: Polish

- [X] T019 `scripts/build.sh`: `build/qa.zip` (web Lambda packages + `qa/` + `web/dist-qa` as `quickread/static`) and `build/qa-src.zip` (`git archive HEAD`); `scripts/check.sh`: tofu checks for `infra/qa`
- [X] T020 `.github/workflows/check.yml` deploy job: apply `infra/qa` after `infra` with state key `quickread-qa/terraform.tfstate`
- [X] T021 `infra/ci/main.tf`: state key, `quickread-qa-*` bucket, CodeBuild project and its log group, PassRole to CodeBuild
- [X] T022 `infra/qa/tests/plan.tftest.hcl`: host name, concurrency 1, Lambda cannot invoke models or touch DynamoDB, CodeBuild role has no DynamoDB/SES; `.checkov.yaml` skips with reasons
- [X] T023 READMEs (`README.md`, `infra/README.md`), contracts/telemetry note if needed; `make check`; `/ponytail-review`

## Dependencies

Setup → Foundational → US1 → US2 → US3 → Polish. US1 and US2 touch different API routes and UI files, so they can
proceed in parallel after T007/T008; US3 reuses the Run mapping from US2's tests.

## Parallel examples

- T004, T005, T006 in parallel (different files).
- T011 (chart) alongside T009 (API).

## Implementation strategy

MVP = US1 (history from the existing ledger, no runs needed). Then US2 + US3 together, since a run is only useful once
its result can be read.

## Phase 7: Convergence

- [X] T024 Show each run's commit in the run list (`web/qa/src/Runs.tsx`) per US3/AC1 (partial)
- [X] T025 Add a retry action to the history error (`web/qa/src/History.tsx`) per spec Edge Cases "the ledger query is slow or fails" (partial)
