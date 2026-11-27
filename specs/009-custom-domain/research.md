# Research: QuickRead on its own domain

## R1 Front door

- **Decision**: CloudFront in front of the function URL.
- **Rationale**: Lambda function URLs have no custom-domain support. CloudFront's always-free tier (1 TB, 10M
  requests a month) covers the traffic; ACM certificates for it are free and renew themselves.
- **Alternatives**: API Gateway HTTP API custom domain (would replace the function URL integration, $1 per million
  requests); a third-party DNS proxy (outside AWS, against constitution III/IV).

## R2 Origin access

- **Decision**: keep the function URL's `NONE` auth; CloudFront calls it like any client.
- **Rationale**: Origin Access Control for function URLs signs requests with SigV4, and for POST/PUT the viewer must
  send `x-amz-content-sha256` with the body hash, which means hashing every request body in the browser. The URL is
  already public and protected by the app's password, signed cookie and JSON-only CSRF guard.
- **Alternatives**: OAC (above); a secret origin header checked in the app (extra code and secret for no change in
  who can reach the app).

## R3 Caching and forwarding

- **Decision**: `Managed-CachingDisabled` + `Managed-AllViewerExceptHostHeader`, all seven methods allowed.
- **Rationale**: the function URL needs its own Host header; everything else (cookies, query strings, JSON bodies,
  Content-Type) must reach the app. The app already marks hashed assets `immutable`, so the browser caches those;
  an edge cache would save a few Lambda calls a day.

## R4 Domain as configuration

- **Decision**: `variable "domain"` with default `"kfilep.me"`.
- **Rationale**: the domain is public by nature; a default avoids changing the CI's `TFVARS` secret, whose contents
  cannot be read back to merge a new line safely.

## R5 Web URL in the daily Lambda

- **Decision**: `WEB_URL = "https://quickread.${var.domain}/"` in the daily Lambda's environment; `web_url()` reads it.
- **Rationale**: the lookup by function name existed only because referencing the function URL resource from the
  same `for_each` is a cycle. A string built from a variable has no such dependency; the `lambda:GetFunctionUrlConfig`
  permission goes away.

## R6 Mail authentication

- **Decision**: SES domain identity `kfilep.me` with Easy DKIM (RSA 2048, three CNAMEs), MAIL FROM `mail.kfilep.me`
  (MX to SES's eu-central-1 feedback endpoint, `v=spf1 include:amazonses.com ~all`), `_dmarc` TXT
  `v=DMARC1; p=quarantine`, sender `quickread@kfilep.me`. The owner's address identity stays (sandbox recipient).
- **Rationale**: a gmail.com From sent through SES cannot align SPF or DKIM, so DMARC fails at Gmail. DKIM signed by
  `kfilep.me` and an SPF-aligned bounce domain pass relaxed alignment. Nothing else sends mail as `kfilep.me`, so
  `quarantine` costs nothing and stops spoofing. No `rua` (no mailbox on the domain).
- **Alternatives**: keep gmail sender (the cause of Spam); `p=none` (no protection, no benefit here).

## R7 Logging and WAF

- **Decision**: no CloudFront access logs and no WAF.
- **Rationale**: a single user; WAF starts at about $5+/month and the app has its own sign-in; the canary and the
  Lambda's logs and traces already show failures. Recorded as checkov skips.

## R8 Deploy role

- **Decision**: add to `infra/ci/main.tf`: `acm:*` on us-east-1 certificates plus `acm:RequestCertificate` (no
  resource-level support), `cloudfront:*` on distributions, Route 53 record changes on the one hosted zone plus
  `route53:GetChange` and the zone listing used by the data source. SES is already covered by `ses:*` on
  `identity/*`.
