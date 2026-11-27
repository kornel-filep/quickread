# Tasks: QuickRead on its own domain

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md)

## Phase 1: Web address (US1, P1)

- [x] T001 [US1] `infra/versions.tf`: `aws` provider alias `us_east_1`; `infra/variables.tf`: `domain` (default `kfilep.me`)
- [x] T002 [US1] `infra/domain.tf`: hosted zone data source, ACM certificate + DNS validation records + validation, CloudFront distribution (no cache, all-viewer-except-Host, redirect to HTTPS, TLS 1.2 2021, 60 s read timeout), A/AAAA alias records, `local.web_url`
- [x] T003 [US1] `.checkov.yaml`: skips for CloudFront logging, WAF, geo restriction, origin failover, response headers policy, default root object, with reasons
- [x] T004 [US1] `infra/outputs.tf`: `web_url` is the new address; `infra/README.md` says so

## Phase 2: Mail from the domain (US2, P1)

- [x] T005 [US2] `infra/domain.tf`: SES domain identity, three DKIM CNAMEs, MAIL FROM attributes + MX + SPF TXT, `_dmarc` TXT `p=quarantine`
- [x] T006 [US2] `infra/main.tf`: daily Lambda `SENDER`, `ses:SendEmail` on both identities
- [x] T007 [US2] `quickread/digest.py`: `send` uses `SENDER` as Source; `tests/conftest.py` verifies the test domain and sets `SENDER`; `tests/test_digest.py` asserts the source

## Phase 3: Links and canary (US3, P2)

- [x] T008 [US3] `infra/main.tf`: daily `WEB_URL = local.web_url`, drop `WEB_FUNCTION` and `lambda:GetFunctionUrlConfig`; `quickread/feedback.py`: `web_url()` reads `WEB_URL` (a one-line read; the plan test asserts the wiring)
- [x] T009 [US3] `infra/quality.tf`: canary `WEB_URL = local.web_url`

## Phase 4: Deploy rights and checks

- [x] T010 `infra/ci/main.tf`: ACM, CloudFront, Route 53 rights for the deploy role
- [x] T011 `infra/tests/plan.tftest.hcl`: mock the us-east-1 provider and new resources; assert no-cache + forwarding policies, HTTPS redirect, TLS floor, cert in use, DMARC quarantine, MAIL FROM, sender and web URL wiring; replace the old `WEB_FUNCTION` assert
- [x] T012 `make check` passes; `/ponytail-review` on the diff
