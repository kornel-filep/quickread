# Quickstart: QuickRead MVP

## Offline checks (no AWS needed)

```bash
make check        # unit tests + offline evals + tofu validate (skipped with a note if tofu can't init)
```

Expected: pytest passes, `evals/offline.py` prints each metric with its bar and `PASS`.

## Live evals (needs AWS credentials with Bedrock access)

```bash
AWS_PROFILE=... BEDROCK_REGION=eu-central-1 make eval-live
```

Expected: topic-chat scenarios ≥ 90% exact catalogue, digest scenarios pass validation with
0 non-interest leaks.

## Deploy (owner's machine, AWS CLI signed in to account 356926350661)

1. One-time bootstrap: create the state bucket (see `infra/README.md`) and verify the owner's
   email in SES (the first apply sends the verification mail; click it).
2. `cp infra/terraform.tfvars.example infra/terraform.tfvars` and fill in `email` and `feeds`.
3. `make build && cd infra && tofu init -backend-config=backend.hcl && tofu apply`.
4. Get the web password: `aws secretsmanager get-secret-value --secret-id quickread/web --query SecretString`.
5. Open the `web_url` output, sign in, tell the assistant your topics.
6. Trigger a run without waiting for 07:00: `aws lambda invoke --function-name quickread-daily /dev/stdout`.
