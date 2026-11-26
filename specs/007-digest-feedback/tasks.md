---
description: "Tasks: Digest feedback loop"
---

# Tasks: Digest feedback loop

**Input**: `specs/007-digest-feedback/` (spec, plan, research, data-model, contracts/web-api.md)

**Tests**: included. Constitution V requires a test for each new piece of logic (signing, validation, deltas, routes,
export).

## Phase 1: Setup

None: no new dependency or resource type.

## Phase 2: Foundational (blocks US1-US3)

- [X] T001 Create `quickread/feedback.py`: `RATINGS = ("up", "down")`; `sig(key, day, item, rating)` and constant-time
  `valid(...)` per data-model.md Rating link; `record(day, item, rating, channel)` that checks `day` format, `item`
  (non-bool int) and `rating` (data-model.md Rating.day, Rating.item, Rating.rating, Rating.channel), loads the stored
  digest (`digest.get`) and refuses a missing day/item with `FeedbackError(status, message)`, puts the item with story
  fields copied from storage (data-model.md Rating.url, Rating.title, Rating.topic, Rating.fallback,
  Rating.updated_at) using `ReturnValues=ALL_OLD`, prints one EMF line with the ±1 deltas only when the rating changed
  (data-model.md Metrics), and returns the story; `for_day(day)` → `{"<item>": rating}`
- [X] T002 Tests in `tests/test_feedback.py`: signature round trip; tampered day/item/rating/sig refused; refusal of
  missing digest, out-of-range item, bool item, bad rating; overwrite keeps one item; EMF deltas for new, same and
  switched ratings; `for_day` only returns that day

## Phase 3: User Story 1 - Rate from the email (P1) 🎯 MVP

**Independent test**: a rendered email has signed links; `POST /api/rate` with them saves without a session; altered
values get 403.

- [X] T003 [US1] `quickread/digest.py`: `render(digest, day, link=None)` adds "👍 Useful · 👎 Not for me" links per
  story to HTML (escaped) and text when `link` is given
- [X] T004 [US1] `quickread/feedback.py`: `web_url()` via Lambda `get_function_url_config(FunctionName=WEB_FUNCTION)`;
  `quickread/daily.py`: build `link(item, rating)` from `web_url()` and `web.secret()["cookie_key"]`, any exception →
  `log.warning` and send without links (FR-010)
- [X] T005 [US1] `quickread/web.py`: `POST /api/rate` before the session check (contracts/web-api.md), 403 on a bad
  signature, `FeedbackError` → its status
- [X] T006 [P] [US1] `web/src/pages/Rate.tsx` + `web/src/App.tsx`: `/rate/{day}/{item}/{rating}/{sig}` renders without
  sign-in, POSTs once on load, shows the saved story or the error, links to the digest
- [X] T007 [US1] Tests: `tests/test_digest.py` (links in HTML and text, none without `link`), `tests/test_daily.py`
  (email has valid links; still sent without links when `web_url` fails), `tests/test_web.py` (`/api/rate` saves
  without session, 403 on tamper, 404 on unknown day), `web/src/pages/Rate.test.tsx`
- [X] T008 [US1] `infra/main.tf`: daily env `WEB_FUNCTION`, `WEB_SECRET_ID`; IAM `lambda:GetFunctionUrlConfig` on the
  web function and `secretsmanager:GetSecretValue` on the web secret; assert in `infra/tests/plan.tftest.hcl`

## Phase 4: User Story 2 - Rate in the web view (P2)

**Independent test**: signed-in digest page shows and changes ratings.

- [X] T009 [US2] `quickread/web.py`: `POST /api/feedback` (session) and `feedback` in both digest responses
- [X] T010 [US2] `infra/main.tf`: web Lambda `dynamodb:PutItem` with condition `dynamodb:LeadingKeys = ["FEEDBACK"]`
  (statements accept optional `conditions`); assert in `infra/tests/plan.tftest.hcl`
- [X] T011 [P] [US2] `web/src/api.ts` types + `web/src/pages/Digest.tsx`: 👍/👎 buttons with `aria-pressed`, optimistic
  update, revert and show the error on failure
- [X] T012 [US2] Tests: `tests/test_web.py` (`/api/feedback` needs session, saves, digests include feedback),
  `web/src/pages/Digest.test.tsx` (pressed state from API, switching, revert on error)

## Phase 5: User Story 3 - Quality metric (P2)

**Independent test**: EMF lines (T002) plus the dashboard widget in the plan.

- [X] T013 [US3] `infra/observability.tf`: "Owner feedback" widget with daily sums and `Approval %` (7-day periods,
  right axis)
- [X] T014 [P] [US3] `specs/006-observability-evals/contracts/telemetry.md` and `data-model.md`: add the two metrics

## Phase 6: User Story 4 - Golden drafts (P3)

**Independent test**: moto table with ratings → draft file in ranking format that passes the golden field checks.

- [X] T015 [US4] `evals/feedback.py` per data-model.md Draft golden case; `Makefile` target `feedback-drafts`
- [X] T016 [US4] Test in `tests/test_evals.py`: drafts get ids after the last `rank-NNN`, labels from ratings, all
  ranking fields; no ratings → nothing written

## Phase 7: Polish

- [X] T017 [P] `README.md` (status + command), `specs/004-web-ui-shadcn/contracts/web-api.md` pointer to the additions
- [X] T018 `make check` green; `/ponytail-review` on the diff

## Dependencies

T001 → everything else. US1 (T003-T008) and US2 (T009-T012) are independent after T001. US3 needs only T001. US4
needs only stored ratings (T001).

## Parallel examples

- After T001: T003, T006, T011, T014, T015 touch different files.

## Implementation strategy

MVP = Phase 2 + US1 (email ratings saved and counted). Then US2, US3, US4 and polish in the same PR.

## Phase 8: Convergence

- [X] T019 Make research R5 and the "Owner feedback" widget agree: one weekly period for the counts and `Approval %`
  (CloudWatch metric math needs its operands at one period), and say so in `specs/007-digest-feedback/research.md`
  per T013 / plan: dashboard decision (partial)
- [X] T020 Test that a plain `GET /rate/{day}/{item}/{rating}/{sig}` returns `index.html` and saves no rating, in
  `tests/test_web.py`, per US1/AC4, FR-003 (partial)
