# Implementation Plan: Digest feedback loop

**Branch**: `claude/project-thread-fkn1n1` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

Each digest story gets 👍/👎. The email carries signed links (HMAC with the web secret's existing key) that open a
`/rate/...` page of the web UI; its script POSTs to a new unauthenticated-but-signed `/api/rate`. The signed-in digest
page gets thumbs buttons backed by `/api/feedback`, and digest responses include the day's ratings. Ratings are one
DynamoDB item per story in the existing table. Every rating change prints one EMF line with ±1 deltas, so CloudWatch
totals match the stored ratings, and the dashboard shows an approval rate. `make feedback-drafts` exports ratings as
draft golden ranking cases for review. Research: [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.13 (Lambdas, evals), TypeScript (web UI), OpenTofu 1.12

**Primary Dependencies**: existing only (boto3, React + shadcn components, lucide icons)

**Storage**: existing DynamoDB table `quickread`, new partition `FEEDBACK`

**Testing**: pytest + moto, vitest + Testing Library, `tofu test` (mocked providers)

**Target Platform**: AWS eu-central-1 (Lambda arm64 + function URL), SES email

**Project Type**: serverless web service + scheduled job

**Performance Goals**: a rating saves in one request (one `GetItem` + one `PutItem`)

**Constraints**: single user; no new AWS resource types (the deploy role needs no change); telemetry must never fail
a request; the email must go out even when links cannot be built

**Scale/Scope**: ≤ 15 stories a day, a handful of ratings a day

## Constitution Check

| Principle | Check |
|---|---|
| I. Spec-driven | this spec/plan/tasks, committed with the code |
| II. Smallest change | no new dependency, service or secret; one new module (`quickread/feedback.py`) and one export script |
| III. Serverless | Lambda + DynamoDB + CloudWatch only; zero idle cost |
| IV. OpenTofu | IAM, env and dashboard changes in `infra/`; no console steps |
| V. Safety and tests | signed links verified in constant time; day/item validated against the stored digest; story fields copied from storage; web role `PutItem` limited to `FEEDBACK` keys; tests for signing, validation, deltas, routes, UI and export |
| VI. Observable | EMF metrics + dashboard widget, documented in `specs/006-observability-evals/contracts/telemetry.md`; no secret in logs or metric properties; no AI behaviour change, so no new golden cases (the export only drafts them) |

Gate: pass, before and after design. No complexity entries.

## Design

- `quickread/feedback.py`: `sig(key, day, item, rating)`, `valid(key, day, item, rating, sig)`,
  `record(day, item, rating, channel)` (validates, writes, prints the EMF delta, returns the story),
  `for_day(day)` → `{"0": "up", ...}`, `web_url()` (Lambda `GetFunctionUrlConfig` on `WEB_FUNCTION`).
- `quickread/digest.py`: `render(digest, day, link=None)`; `link(item, rating)` → URL adds "👍 Useful · 👎 Not for me"
  under each story in HTML (escaped) and text.
- `quickread/daily.py`: builds `link` from `feedback.web_url()` + `web.secret()`; any exception → log a warning, render
  without links.
- `quickread/web.py`: `POST /api/rate` before the session check; `POST /api/feedback` and `feedback` in digest
  responses after it. Contract: [contracts/web-api.md](contracts/web-api.md).
- `web/`: thumbs buttons in `ItemCard` (`aria-pressed`, optimistic, revert on error); `pages/Rate.tsx` for
  `/rate/...`, rendered without sign-in.
- `infra/main.tf`: daily env `WEB_FUNCTION`, `WEB_SECRET_ID`, IAM `lambda:GetFunctionUrlConfig` (quickread-web) and
  `secretsmanager:GetSecretValue`; web IAM `dynamodb:PutItem` with a `LeadingKeys` condition (statements gain an
  optional `conditions` list). `infra/observability.tf`: feedback dashboard widget. Plan test asserts both.
- `evals/feedback.py` + `make feedback-drafts`: [research R6](research.md).

## Project Structure

### Documentation (this feature)

```text
specs/007-digest-feedback/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md
├── contracts/web-api.md   # additions to specs/004-web-ui-shadcn/contracts/web-api.md
└── tasks.md
```

### Source Code (repository root)

```text
quickread/feedback.py        # new
quickread/{digest,daily,web}.py
web/src/pages/{Digest,Rate}.tsx, web/src/App.tsx, web/src/api.ts
infra/main.tf, infra/observability.tf, infra/tests/plan.tftest.hcl
evals/feedback.py            # new
tests/test_feedback.py       # new; tests/test_{web,digest,daily}.py
Makefile, README.md, specs/006-observability-evals/contracts/telemetry.md
```

**Structure Decision**: existing single-repo layout; one new app module and one new eval script.

## Complexity Tracking

None.
