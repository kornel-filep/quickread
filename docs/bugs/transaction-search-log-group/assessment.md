# Bug Assessment: deploy cannot turn on Transaction Search

- **Slug**: transaction-search-log-group
- **Created**: 2026-11-26
- **Source**: first deploy after PR #9 (https://github.com/kornel-filep/quickread/actions/runs/45856145137)
- **Verdict**: valid
- **Severity**: medium (22 of 23 changes applied; spans are not delivered to CloudWatch Logs, so Transaction Search and the GenAI views stay empty)

## Report

`aws_xray_trace_segment_destination.logs`: `UpdateTraceSegmentDestination` → AccessDenied: `github-deploy-quickread` is not
authorized to perform `logs:CreateLogGroup` on `arn:aws:logs:eu-central-1:356926350661:log-group:aws/spans`.

## Symptom

The deploy job fails on the last resource; every other resource of specs/006-observability-evals is in place.

## Reproduction

1. Apply `infra/ci/` from PR #9, merge, let the `deploy` job run.
2. The apply fails on `aws_xray_trace_segment_destination.logs` with the error above.

## Suspected Code Paths

- `infra/ci/main.tf` statement `AccountObservabilitySettings` (has the X-Ray and log resource-policy actions, not CreateLogGroup).

## Root Cause Hypothesis

Switching the trace segment destination to CloudWatch Logs makes X-Ray create the `aws/spans` log group (and later
`/aws/application-signals/data`) with the caller's permissions. The deploy role cannot create log groups outside its
`quickread` names.

## Second failure

After #10 the deploy failed on `logs:PutRetentionPolicy` on `aws/spans` (run 45859170567). AWS's prerequisites list
`logs:CreateLogGroup`, `logs:CreateLogStream`, `logs:PutRetentionPolicy` on both log groups.

## Third failure

After #11: `application-signals:StartDiscovery` (run 45861272764). UpdateTraceSegmentDestination also starts Application Signals
discovery; the same prerequisites page lists it with the service-linked role and CloudTrail channel actions.

## Remediation

Allow `logs:CreateLogGroup` on exactly those two AWS-named log groups; add a ci plan test; re-apply `infra/ci` by hand; re-run the deploy.
