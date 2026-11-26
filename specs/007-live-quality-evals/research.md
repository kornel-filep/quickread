# Research: Continuous evaluation of live digests

## R1. SLO resource

- **Decision**: `awscc_applicationsignals_service_level_objective` (provider `hashicorp/awscc` 1.111).
- **Rationale**: `hashicorp/aws` 6.74 has no Application Signals resource (searched the provider binary: only
  `aws_synthetics_canary`, `aws_synthetics_group*` and runtime-version data sources). The awscc resource maps
  1:1 to `AWS::ApplicationSignals::ServiceLevelObjective` (checked with `tofu providers schema`). awscc has no
  `default_tags`, so each SLO sets `Project=quickread` itself (resource group, 003).
- **Alternatives**: `aws application-signals create-service-level-objective` in the README (breaks IV);
  `aws_cloudformation_stack` with an inline template (second IaC layer and state).
- **Deploy role**: awscc calls the Cloud Control API (`cloudformation:CreateResource`, `GetResource`,
  `UpdateResource`, `DeleteResource`, `GetResourceRequestStatus`, `ListResources`), which then calls
  `application-signals:*ServiceLevelObjective*`, tagging, and `cloudwatch:GetMetricData` with the caller's rights.

## R2. Request-based SLIs on CloudWatch metrics

- **Decision**: all three SLOs are request-based (`request_based_sli.request_based_sli_metric` with
  `total_request_count_metric` and `monitored_request_count_metric.bad_count_metric`), on plain CloudWatch metrics
  (no Application Signals service key attributes).
- **Rationale**: period-based SLIs evaluate short periods (minutes); the judge publishes once a day and the canary
  once an hour, so most periods would have no data. Counting events (summaries judged / unsupported, canary runs /
  failures, web invocations / errors) gives the right ratio regardless of cadence. Metric-based SLOs also do not
  depend on Application Signals discovering the Lambdas under a particular service name, which is unverified live.
- **Alternatives**: service SLO on `quickread-web` with `key_attributes` (Type=Service, Environment=lambda:default):
  nicer in the Services view, but fails if discovery names it differently; a later change once the name is seen
  live.
- **Note**: Lambda `Errors` counts unhandled exceptions only; a handled 5xx is not "bad". QuickRead's web Lambda
  returns 4xx for user errors and raises on internal failures, so this matches.

## R3. Synthetics canary

- **Decision**: Python runtime, latest `syn-python-selenium-*` via `data.aws_synthetics_runtime_version`
  (`latest = true`), plain `urllib` + boto3 handler, script at `python/canary.py` in a zip uploaded to the versioned
  code bucket (`s3_version` makes code changes redeploy). Hourly (`rate(1 hour)`), `start_canary = true`,
  `delete_lambda = true`, success/failure retention 30 days, artifacts in `quickread-canary-*` with a 30-day
  lifecycle expiry.
- **Rationale**: an API-level journey checks exactly what the browser calls (page, `/api/login`, `/api/digests`)
  without driving a browser, is testable offline against a local HTTP server, and keeps the password out of
  screenshots. AWS docs: a Python canary's main file must be in a `python/` folder, the handler is
  `<file>.<function>`, and raising an exception fails the run (WritingCanary_Python page). Supported versions are
  6.0-14.0 (Python 3.11/3.12); 4.x/5.x were deprecated 2026-02-03, so pinning risks a future deprecation, while the
  data source always resolves a supported one.
- **Alternatives**: Node.js Puppeteer/Playwright browser canary (screenshots, but needs browser selectors and
  handles the password in a page); an EventBridge-scheduled Lambda doing the same requests (cheaper, but no
  Synthetics console, which is the demo point).
- **Log group**: Synthetics creates `/aws/lambda/cwsyn-quickread-web-<id>` itself; its id is unknown before the
  first run, so retention is set in the README's one-time loop (shortcut, same as `aws/spans`).
- **Deploy role**: `synthetics:*` on the canary, `s3:*` on its bucket, `lambda:*` on `function:cwsyn-quickread-*`
  and `layer:cwsyn-quickread-*` (Synthetics creates both with the caller's rights), `lambda:GetLayerVersion` on
  AWS's `Synthetics*` layers, `s3:ListAllMyBuckets`, `synthetics:DescribeRuntimeVersions`, and `iam:PassRole` of
  `quickread-canary` to `lambda.amazonaws.com` (already allowed for `quickread-*`).

## R4. Judge source text and sampling

- **Decision**: source = title + stored feed excerpt + article fetched again with the collector's `fetch` and
  `html_to_text`, capped at the agent's `ARTICLE_CHARS` (8000). Random sample of 5 (`random.sample`).
- **Rationale**: the digest agent sees the excerpt and may read the article; the judge must see at least that much or
  it flags true facts. Storing the excerpt (≤ 1000 chars × ≤ 15 items) keeps a dead link from making an item
  unjudgeable.
- **Alternatives**: read the agent's tool results from the Bedrock invocation log (exact, but a log query and
  parsing for one field); judge every item (3× the cost for little extra signal).

## R5. Judge model and prompt

- **Decision**: Nova Pro (`eu.amazon.nova-pro-v1:0`), the existing golden judge call, moved to
  `quickread/judge.py` unchanged and used by both `evals/live.py` and the judge Lambda.
- **Rationale**: one judge for golden and live makes the two faithfulness numbers comparable on one chart (SC-004).

## R6. Cost (list prices from memory, verify in Cost Explorer)

| item | volume | estimate |
|---|---|---|
| Judge | 1 Nova Pro call/day, ~15k input tokens | ~0.40 USD/month |
| Canary | 720 runs/month × 0.0012 USD | ~0.90 USD/month |
| Canary S3 + Lambda | a few MB, 720 short runs | < 0.05 USD |
| Alarms | +3 standard (total 8, 10 free) | 0 USD |
| Custom metrics | +4 (`Live*`) | ~1.20 USD/month |
| SLOs | 3 metric-based SLOs | Application Signals SLO charges, expected < 0.50 USD |
| **Total** | | **~2-3 USD/month** |
