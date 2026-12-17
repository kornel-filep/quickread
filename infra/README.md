# QuickRead infrastructure (OpenTofu)

The root module manages Cognito, the DynamoDB table, private media, S3 Vectors, secrets, SES,
the AgentCore runtime, Lambda functions, schedules and the budget. The separate `ci` root manages deployment roles.
The separate `qa` root manages the QA app.

**Before the first merge with reader accounts**, follow the [cutover and rollback guide](../docs/migration.md).
Update `infra/ci` by hand. Check your private owner email and SES recipient access. Stop the old writers.
A merge to main can deploy automatically. The new app stays closed until migration verification.

`domain.tf` puts the web view at `https://quickread.<domain>` (CloudFront + an ACM certificate in us-east-1) and sends
the digest from `quickread@<domain>` (SES domain identity with DKIM, MAIL FROM `mail.<domain>` and DMARC). `var.domain`
(default `kfilep.me`) must be registered with a Route 53 hosted zone in the account already: the registrar creates
it, and OpenTofu only adds records to it (specs/009-custom-domain).

## One-time bootstrap (by hand)

```bash
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
aws s3api create-bucket --bucket quickread-tofu-state-$ACCOUNT --region eu-central-1 \
  --create-bucket-configuration LocationConstraint=eu-central-1
aws s3api put-bucket-versioning --bucket quickread-tofu-state-$ACCOUNT --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket quickread-tofu-state-$ACCOUNT \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-tagging --bucket quickread-tofu-state-$ACCOUNT --tagging 'TagSet=[{Key=Project,Value=quickread}]'
sed "s/<account-id>/$ACCOUNT/" backend.hcl.example > backend.hcl
cp terraform.tfvars.example terraform.tfvars   # then set email and feeds
```

Also make sure the Bedrock model in `model_id` is enabled for the account in `bedrock_region`.

## Deploy

```bash
make build                       # from the repo root: build/quickread.zip + build/agent.zip (needs uv and Node 22+)
cd infra
tofu init -backend-config=backend.hcl
tofu apply
```

Verify the SES sender and the address for operational alerts. Use the private owner address for the first account.
Keep the existing `feeds` list. The deployed module adds public English and Hungarian sources.
The default schedule starts the dispatcher at 07:00 in Europe/Budapest. Each active reader has a separate job.
The daily worker requires a trusted event. Use the dispatcher to refresh the public collection.
See [migration](../docs/migration.md) for the commands.

The deployed app uses a private Cognito user pool and an app client with a secret.
QuickRead verifies the address with a code. Cognito checks passwords and TOTP codes.
The [SES sandbox procedure](../docs/migration.md#email-in-the-ses-sandbox) keeps the regional account in the sandbox.
The reader must confirm a new address with Amazon before SES can deliver the QuickRead code.
The administrator creates each invitation. Keep the old web secret available to the operator until verification.
The monitoring account uses its own secret. The QA app keeps its existing separate secret.

For optional Claude models, provision the API key directly in Secrets Manager at `quickread/anthropic`.
Use a secure input method. Do not pass keys in shell arguments, state, logs or chat.
Keep reader data with the approved providers. Use synthetic data for provider experiments.

### Optional OpenAI model

For GPT-6 Luna, check that the OpenAI API account has billing access. After the infrastructure
apply, set the value of the Secrets Manager secret `quickread/openai` to the API key as plain text.
For local runs, use `OPENAI_API_KEY` or set `OPENAI_SECRET_ID` to the secret name.
Restart the process after a key change. Pull request stacks have no access to the key.

Select `gpt-6-luna` in QA for the agent, the judge, or both. Local evaluations accept the same ID
with `--model` or `--judge`. Set `model_id` for the production agents. The daily judge stays on Nova Pro.
A caller can use `agents.run(..., model="gpt-6-luna")` for one run. The daily learning step uses `learning_model_id` separately. Its default is `gpt-6-luna`.
Set it to a supported Nova or Claude model to change the provider. Set it to an empty string to skip classification.
Learning sends titles and short excerpts to the selected model. It keeps reader ratings and the ranking calculation
in AWS. If classification fails, the daily run uses available labels and the remaining signals. The cost alarm sends
an alert at USD 100 in estimated monthly learning charges. The alarm does not stop calls.

The selected calls send their messages and tool data to OpenAI. API charges can apply.
QuickRead sets `store=false` and uses no provider fallback. AWS still supplies embeddings and guardrails.
Cost estimates use [standard Luna prices](https://developers.openai.com/api/docs/models/gpt-6-luna)
for input, cache reads, cache writes and output. They exclude premiums for inputs above 272,000 tokens.
OpenAI can cache prompts automatically even when QuickRead cache points are off.

## Deploy from GitHub (every merge to main)

The `deploy` job in `.github/workflows/check.yml` runs after `check` passes on a push to `main` (or a
manual run of the workflow on `main`): `make build`, then `tofu init` and `tofu apply -auto-approve` here.
It signs in to AWS with GitHub OIDC as the role `github-deploy-quickread`; no AWS keys are stored in
GitHub. Deploys queue, never overlap, and share the state lock with a local apply.

The role and the OIDC provider are in `infra/ci/`, a separate root module with its own state
(`quickread/ci.tfstate`). The deploy cannot read or apply it, so a merged change cannot widen the role's
permissions. Change `infra/ci/` by hand from a machine with admin credentials.

One-time bootstrap (after the one above, from `infra/ci/`):

```bash
aws iam list-open-id-connect-providers   # if token.actions.githubusercontent.com is listed, run the import below after init
tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate
# tofu import aws_iam_openid_connect_provider.github <that provider's ARN>
tofu apply
tofu output -raw role_arn
```

Then in GitHub, **Settings → Secrets and variables → Actions**:

- Variables tab: `AWS_ROLE_ARN` = the `role_arn` output. Until it is set the `deploy` job is skipped.
- Secrets tab: `TFVARS` = the whole content of your `infra/terraform.tfvars` (update it when that file
  changes). The bucket in `backend.hcl` is derived from the account at run time.

Start the first deploy from **Actions → check → Run workflow** on `main`.

## QA dashboard (specs/016-qa-dashboard)

`infra/qa/` is a separate root module with its own state (`quickread-qa/terraform.tfstate`): the dashboard's Lambda,
CloudFront distribution and certificate for `quickread-qa.<domain>`, the secret `quickread/qa` (its password), the
bucket `quickread-qa-<account>` (run reports and the source a run tests) and the CodeBuild project `quickread-qa-evals`.
It finds QuickRead's ledger, Athena workgroup and guardrail by their fixed names, so apply `infra/` first. The deploy job
applies it after `infra/`; it needs no tfvars. By hand:

```bash
make build
cd infra/qa
tofu init -backend-config=../backend.hcl -backend-config=key=quickread-qa/terraform.tfstate
TF_VAR_git_sha=$(git rev-parse HEAD) tofu apply
```

Models a run may pick are `qa_models` / `qa_judges` (variables.tf). `claude-*` ids need the Anthropic key in the secret
`quickread/anthropic` (specs/013-claude-provider).

## Observability (specs/006-observability-evals)

`observability.tf` enables CloudWatch Transaction Search, SNS alarms and the dashboard.
The new configuration removes the account's Bedrock invocation logging configuration in the region.
Check other applications in the same account and region before the change.
Use a separate account or region if another application needs content logging.
Keep ADOT span content capture off. Retain the old invocation log group for its remaining 30-day window.
See [privacy checks](../docs/migration.md#before-opening-registration).

Before the merge that introduced this (from a machine with admin credentials):

```bash
# 1. the ADOT layer version: if it differs from adot_layer_arn's default, set adot_layer_arn in terraform.tfvars + TFVARS
aws lambda list-layer-versions --layer-name AWSOpenTelemetryDistroPython --region eu-central-1 \
  --query 'LayerVersions[0].[LayerVersionArn,CompatibleArchitectures,CompatibleRuntimes]'
# 2. the deploy role needs the new permissions (CI cannot change its own role)
cd infra/ci && tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate && tofu apply
# 3. once per account: let Application Signals discover services (no OpenTofu resource exists for this)
aws application-signals start-discovery --region eu-central-1
```

After the deploy: confirm the "AWS Notification - Subscription Confirmation" email so alarms reach you, and once
the first traces exist, cap the log groups that AWS services create themselves (OpenTofu cannot own them without
fighting the service that creates them):

```bash
for g in aws/spans /aws/application-signals/data $(for p in /aws/bedrock-agentcore/runtimes/quickread_agents /aws/lambda/cwsyn-quickread-web; do
    aws logs describe-log-groups --region eu-central-1 --log-group-name-prefix $p --query 'logGroups[].logGroupName' --output text; done); do
  aws logs put-retention-policy --region eu-central-1 --log-group-name "$g" --retention-in-days 30
done
```

If the deploy role lacks access, check `infra/ci` and wait for IAM propagation.
Do not give the deploy role the old web password or permission to manage Cognito users.

## Live quality (specs/007-live-quality-evals)

`quickread-judge` scores up to five eligible summaries with the golden judge at `judge_schedule` (09:00 by default).
The job requires a group of at least three consenting readers for that day. It can skip a day.
The hourly Synthetics canary signs in to an empty account and signs out. It cannot read reader data.
Follow `quickread-live-quality`, `quickread-judge-failed`, `quickread-canary-failed` and the queue,
delivery and cleanup alarms.

Before the merge that introduced this, re-apply `infra/ci` (step 2 above: Synthetics, canary bucket, Cloud Control and
SLO permissions). After the deploy, rerun the retention loop above once the canary has run (its log group is
created by Synthetics). Score a day by hand:

```bash
aws lambda invoke --region eu-central-1 --function-name quickread-judge --cli-binary-format raw-in-base64-out \
  --payload '{"day": "2026-11-26"}' /dev/stdout   # '{}' = today
```

Guardrail (specs/007-bedrock-guardrails): re-apply `infra/ci` before the first deploy that creates it (statement
`Guardrail`). Before/after on the golden set: `make eval-live`, then
`GUARDRAIL_ID=$(tofu -chdir=infra output -raw guardrail_id) make eval-live`. The CI `eval-live` job runs without the
guardrail (it has no state access to read the id).

Live evals after every deploy (job `eval-live`): set the repository variable `LIVE_EVALS` to `true`. They cost well
under 1 USD a run and publish to CloudWatch `QuickRead/Evals`.

## Eval gate on pull requests (specs/014-eval-gate-redteam, specs/017-pr-agent-stacks)

To run the gate on a draft from this repository, put `<!-- run-eval-gate -->` in the description before you open it or push a commit. Keep the draft open until the job removes its stack.
The `eval-gate` job (`.github/workflows/pr-agent.yml`) runs for these drafts and every ready pull request that touches `quickread/`,
`evals/`, `main.py`, `pyproject.toml`, `uv.lock`, a workflow, `infra/modules/`, `infra/pr/` or the build and stack
scripts. It deploys that pull request's agents as their own stack (`infra/pr`, the same `infra/modules/agents` module
production uses), runs the golden set and the prompt-injection red team against the deployed runtime
(`evals/live.py --stack`), fails when a score regresses against `evals/baseline.json`, and always destroys the stack.

| piece | name |
|---|---|
| state | `s3://quickread-tofu-state-<account>/quickread/pr/<N>.tfstate` |
| runtime, guardrail | `quickread_pr_<N>_agents`, `quickread-pr-<N>` |
| table, story memory, code bucket | `quickread-pr-<N>`, `quickread-pr-<N>-memory`, `quickread-pr-<N>-code-*` |
| article server | Lambda `quickread-pr-<N>-articles` with a function URL: the golden articles as web pages |
| tags | `Project=quickread-pr`, `PullRequest=<N>` |

Cleanup: the job's last step destroys the stack (also on failure or cancel); closing the PR runs `destroy`; the hourly
`sweep` job destroys stacks older than 2 hours, removes stale locks and orphaned runtime log groups, and fails, naming
them, when a resource tagged `Project=quickread-pr` or a `quickread-pr-*` role has no state behind it. By hand:
`scripts/pr_stack.sh up|down <N>` and `scripts/pr_stack.sh sweep` (needs `make build` for `up`).

The jobs use their own role, `github-evals-quickread` from `infra/ci`, which pull requests of this repository (and main,
for the sweeper) can assume. It can create and delete only `quickread-pr-*` / `quickread_pr_*` resources and
pull-request state, every role it creates must carry the permissions boundary `github-pr-boundary-quickread`, and it
cannot touch production's table, memory, secrets, roles, runtime, guardrail or state. It also writes the `golden_pr`
and `redteam` ledger suites. One-time setup, from a machine with admin credentials:

```bash
cd infra/ci && tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate && tofu apply
gh variable set AWS_EVALS_ROLE_ARN --body "$(tofu output -raw evals_role_arn)"
```

Branch protection and rulesets need GitHub Pro for a private repository, so a red `eval-gate` cannot block the merge
button by itself. `AGENTS.md` makes it the rule instead: no merge with a failed or running gate unless Kornel says so.
With GitHub Pro, add `eval-gate` to main's required status checks to enforce it.

A run costs model tokens (the job summary prints the estimate from the report's `usage`) plus cents of runtime, Lambda,
DynamoDB and S3. Until `AWS_EVALS_ROLE_ARN` is set the job is skipped. Raise the baseline after an improvement: download the run's
`eval-gate` artifact, `uv run python evals/gate.py eval-report.json --write-baseline`, commit `evals/baseline.json`.

## Story memory (specs/007-semantic-memory)

`main.tf` creates the S3 Vectors bucket `quickread-memory` with the index `stories`. The daily Lambda embeds its
shortlist with Titan Text Embeddings V2 to skip repeat stories and remembers each published story under its reader ID; the topics agent
searches it for "what happened with X this week?". Titan V2 needs no model-access request in eu-central-1 beyond the
account's Bedrock access.

Before the merge that introduced this, re-apply `infra/ci` (the deploy role needs `s3vectors:*` on
`quickread-memory` and Titan V2 for live evals):

```bash
cd infra/ci && tofu init -backend-config=../backend.hcl -backend-config=key=quickread/ci.tfstate && tofu apply
```

Migration copies the existing vectors with the owner's reader ID. Each search filters by that ID before it selects results.
Keep the original unscoped vectors offline for rollback.

## Find every resource

Every resource carries the tag `Project = quickread` (provider `default_tags`), and the apply creates the
resource group `quickread` that collects them.

- Console: `tofu output resource_group_url`, or **Resource Groups & Tag Editor → Saved resource groups →
  quickread** in eu-central-1.
- Not in the group (checked 2026-11-26): the IAM roles and the budget (global), the AgentCore runtime
  (tagged, but Resource Groups does not list that type yet) and the EventBridge schedule (no tags). Find
  them under IAM → Roles (`quickread-*`), Billing → Budgets, Bedrock AgentCore → Runtimes and
  EventBridge → Schedules (`quickread-daily`); Tag Editor with Regions "Global" also shows roles and budget.
- CLI: `aws resource-groups list-group-resources --group quickread --region eu-central-1`

## Notes

- Restrict access to all versions of state. Historical versions include the old password and cookie key.
  Current state includes the Cognito app client secret. QA state includes the separate QA secret.
  Keep state, plans, credentials and real variable files out of source control.
- Keep DynamoDB and Cognito deletion protection on. A full destroy is unsafe.
- `tofu test` (run by `make check`) plans with mocked providers; it needs no AWS access.
