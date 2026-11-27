# Implementation Plan: QuickRead on its own domain

**Branch**: `claude/project-thread-6dx16z` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

New `infra/domain.tf`: an ACM certificate in us-east-1 (second `aws` provider alias) for `quickread.<domain>`,
validated by DNS in the registrar-created hosted zone (data source), a CloudFront distribution in front of the
existing function URL with caching off and every viewer header except Host forwarded, and A/AAAA alias records.
The same file adds an SES domain identity with Easy DKIM, a custom MAIL FROM domain (`mail.<domain>`: MX + SPF) and
a `_dmarc` record with `p=quarantine`. `var.domain` defaults to `kfilep.me`. The daily Lambda gets `WEB_URL` and
`SENDER` from configuration: `feedback.web_url()` reads the environment instead of calling Lambda (the old cycle
does not exist for a plain string), and `digest.send` sends from `SENDER`. The canary and the `web_url` output use
the new address. The deploy role gets the ACM, CloudFront and Route 53 rights it needs.

## Technical Context

- **Edge**: CloudFront, managed policies `Managed-CachingDisabled` (4135ea2d-…) and
  `Managed-AllViewerExceptHostHeader` (b689b0a8-…), IDs checked in the account on 2026-11-27. Origin read timeout
  60 s (web Lambda max 7 s over two weeks). `PriceClass_100`, HTTP/2+3, IPv6, TLS 1.2 (2021 policy), SNI.
- **Mail**: SES v1 `send_email` in eu-central-1, unchanged apart from `Source`. Bounce MX
  `feedback-smtp.eu-central-1.amazonses.com`.
- **Testing**: pytest (moto SES with a verified domain), `tofu test` with mocked providers incl. the us-east-1
  alias, checkov skips with reasons.

## Constitution Check

- I: this spec, plan and tasks in the PR. II: one new tf file, two env vars; removes the function-URL lookup and its
  IAM statement; no new dependency. III: CloudFront, ACM, Route 53 and SES are managed and free at this traffic.
- IV: everything in OpenTofu; the hosted zone stays registrar-owned (data source), documented. New deploy-role
  rights in `infra/ci/main.tf`, applied by hand before the merge.
- V: no new trust boundary (the edge forwards requests unchanged; the app keeps its own auth, CSRF and headers). The
  daily Lambda may send only from the two identities. Plan test asserts the no-cache policy, HTTPS redirect and TLS
  floor, the mail records and the sender wiring.
- VI: the existing canary now covers DNS, certificate and edge; the existing run-failure alarm covers a rejected
  send. No new logs (CloudFront standard logging off, see research R6).

## Project Structure

`infra/domain.tf` (new), `infra/versions.tf`, `infra/variables.tf`, `infra/main.tf`, `infra/quality.tf`,
`infra/outputs.tf`, `infra/tests/plan.tftest.hcl`, `infra/ci/main.tf`, `.checkov.yaml`, `quickread/feedback.py`,
`quickread/digest.py`, `tests/conftest.py`, `tests/test_digest.py`, `infra/README.md`.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| CloudFront distribution | function URLs cannot take a custom domain | API Gateway custom domain: a second front door and per-request cost for the same result |
| Second `aws` provider (us-east-1) | CloudFront only accepts certificates from us-east-1 | none |
