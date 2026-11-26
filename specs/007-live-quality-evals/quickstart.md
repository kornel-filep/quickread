# Quickstart: verify continuous evaluation

Offline (no AWS): `make check` (judge sampling/scoring/skips, canary steps against a local server, plan asserts).

Live, after the deploy (Kornel's Mac, AWS credentials, eu-central-1):

1. Score today's digest now instead of waiting for 09:00:
   `aws lambda invoke --function-name quickread-judge --payload '{}' --cli-binary-format raw-in-base64-out /dev/stdout`
   → `"status": "scored"` with `judged` ≤ 5 (or `skipped` with a reason). Rescore a day: `--payload '{"day":"2026-11-26"}'`.
2. CloudWatch → Metrics → `QuickRead` shows `LiveFaithfulness`; the dashboard `quickread` charts it next to the
   golden `summary faithfulness (judge)`.
3. CloudWatch → Synthetics → `quickread-web`: runs pass hourly; `aws synthetics start-canary --name quickread-web`
   if it shows stopped.
4. CloudWatch → Application Signals → Service level objectives: three SLOs with goals 99/95/90%.
5. Run the README retention loop once more so `/aws/lambda/cwsyn-quickread-web-*` keeps 30 days.
6. Skip path: invoke the judge with `{"day": "2000-01-01"}` → `"status": "skipped", "reason": "no digest"`, and no
   metric or alarm.
