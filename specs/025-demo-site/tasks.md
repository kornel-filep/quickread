# Tasks: Public talk deck at demo.kfilep.me

**Input**: design documents in `specs/025-demo-site/` (spec.md, plan.md, research.md, quickstart.md)

## Phase 1: Setup

- [x] T001 Build the audience page with the talk folder's `tools/audience.py` (research R3) and commit it as demo/index.html

## Phase 2: Foundational

- [x] T002 Add the private bucket, public access block, OAC, bucket policy scoped to the distribution, and the page object (`cache_control` max-age=300, `source_hash`) in infra/demo.tf

## Phase 3: User Story 1 - Follow the talk on a phone (P1)

**Independent test**: quickstart step 4 on phone sizes.

- [x] T003 [US1] Add the ACM certificate (us-east-1), DNS validation records, CloudFront distribution (redirect-to-https, CachingOptimized, SecurityHeadersPolicy, default root object, 403/404 to /index.html) and A/AAAA aliases for demo.<domain> in infra/demo.tf
- [x] T004 [P] [US1] Add the `demo_url` output in infra/outputs.tf
- [x] T005 [US1] Assert in infra/tests/plan.tftest.hcl that the bucket blocks public access, viewers are redirected to HTTPS, and the alias is demo.example.com

## Phase 4: User Story 3 - Nothing private is published (P1)

**Independent test**: quickstart step 2 and the guard test.

- [x] T006 [P] [US3] Guard test in tests/test_demo_page.py: demo/index.html has no notes, speaker view, timing plan, AWS account id or email address
- [x] T007 [P] [US3] Record checkov reasons for checks that do not fit a public static page in .checkov.yaml (checkov passed with no new skip: nothing to record)

## Phase 5: User Story 2 - Read it on a laptop (P2)

- [x] T008 [US2] Covered by T001's navigation (keys, `#n`); verified in quickstart step 4 at 1440x900

## Phase 6: Polish

- [ ] T009 Run `make check`, then after merge and deploy run quickstart steps 1-4 against https://demo.kfilep.me

## Dependencies

T001 → T002 → T003 → T005; T004, T006, T007 in parallel after T001. US1 and US3 deliver the MVP; US2 needs no extra code.
