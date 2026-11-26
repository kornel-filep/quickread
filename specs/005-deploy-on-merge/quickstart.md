# Quickstart: Deploy QuickRead on every merge to main

## Offline (any machine)

`make check` validates and tests `infra/ci` along with the main stack. Expected: all `tofu test` runs pass.

## One-time bootstrap (Kornel's machine, AWS credentials for the QuickRead account)

1. `aws iam list-open-id-connect-providers` — if one for `token.actions.githubusercontent.com` already
   exists, import it in step 2 before apply:
   `tofu import aws_iam_openid_connect_provider.github <its ARN>`.
2. From `infra/ci`:
   `tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate && tofu apply`
3. `tofu output -raw role_arn` → GitHub repo variable `AWS_ROLE_ARN`.
4. Contents of `infra/terraform.tfvars` → GitHub repo secret `TFVARS`.
5. Actions → `check` → Run workflow on `main`. Expected: `check` then `deploy` green; the apply log ends
   with `Apply complete!`.

## Ongoing

Merge a PR to `main`. Expected: `deploy` runs after `check` and applies; a second merge during a deploy
waits.
