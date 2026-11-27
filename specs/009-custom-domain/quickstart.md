# Quickstart: verify QuickRead on its own domain

1. `make check` passes.
2. Kornel applies `infra/ci` (deploy-role rights) by hand, then the merge deploys `infra/`.
3. `dig +short quickread.kfilep.me` returns CloudFront addresses; `curl -sI http://quickread.kfilep.me` is a 301 to
   HTTPS; `curl -sI https://quickread.kfilep.me` is 200 with the app's `Content-Security-Policy`.
4. `aws sesv2 get-email-identity --email-identity kfilep.me --region eu-central-1` shows `VerifiedForSendingStatus:
   true`, DKIM `SUCCESS` and MAIL FROM `SUCCESS`.
5. Trigger the canary (`aws synthetics start-canary`/next hourly run): `SuccessPercent` 100 against the new URL.
6. Next digest: headers show `From: quickread@kfilep.me`, `dkim=pass header.d=kfilep.me`, `spf=pass`,
   `dmarc=pass`; rating and listen links start with `https://quickread.kfilep.me/`.
