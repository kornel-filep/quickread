# Quickstart: validate observability and the golden set

## Offline (any machine, no AWS)

```bash
make check          # lint (ruff, mypy, shellcheck, oxlint, tflint, checkov) + tests + offline evals + tofu
make lint           # only the linters
```

Expected: every section ends without FAIL; tools not installed locally print SKIPPED (CI installs them).

## Before merging (Kornel's machine, admin credentials)

```bash
aws lambda list-layer-versions --layer-name AWSOpenTelemetryDistroPython --region eu-central-1 \
  --query 'LayerVersions[0].[LayerVersionArn,CompatibleArchitectures,CompatibleRuntimes]'
cd infra/ci && tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate && tofu apply
aws application-signals start-discovery --region eu-central-1   # once per account
```

If the layer ARN differs from `adot_layer_arn`'s default, set it in `terraform.tfvars` (and the `TFVARS`
secret) or update the default in this PR.

## After the deploy (live)

1. Confirm the SNS subscription email ("AWS Notification - Subscription Confirmation").
2. `aws lambda invoke --function-name quickread-daily /dev/stdout` (only if today's digest was not sent yet;
   otherwise send one chat message in the web view).
3. CloudWatch → Application Signals → Transaction Search: filter `service.name` or span name
   `invoke_agent digest`; open the trace: Lambda → InvokeAgentRuntime → invoke_agent → chat / execute_tool.
4. CloudWatch → GenAI Observability (AgentCore): the runtime's sessions and traces.
5. CloudWatch → Logs → `/aws/bedrock/quickread/model-invocations`: the prompts and responses.
6. CloudWatch → Dashboards → `quickread`.
7. `make eval-live ARGS="--publish"` then the dashboard's eval widget shows the scores.
8. Optional: set repo variable `LIVE_EVALS=true` so every deploy runs the live evals.
