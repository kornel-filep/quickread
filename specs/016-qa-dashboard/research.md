# Research: QuickRead QA dashboard

## R1 Where runs execute

- **Decision**: AWS CodeBuild, one project, S3 source = `git archive` of the deployed commit, uploaded by `infra/qa`.
- **Rationale**: `make eval-live` needs the dev dependency group (moto), the uv lockfile and can take longer than
  Lambda's 15 minutes. CodeBuild is pay per build minute (ARM small ≈ USD 0.003/min), has no idle cost, keeps logs in
  CloudWatch and has a concurrency limit for "one run at a time". The build is the run record: status, times, log link
  and the environment overrides (the run's settings) come from `BatchGetBuilds`.
- **Alternatives**: Lambda per suite (time cap, dev deps); Step Functions + Lambda (more parts); GitHub Actions
  `workflow_dispatch` (GitHub token in Secrets Manager, Actions minutes on a private repo, results leave AWS);
  CodeBuild with GitHub source (needs a CodeConnections handshake in the console).

## R2 Separate stack and how it finds QuickRead

- **Decision**: `infra/qa/` root module with state key `quickread-qa/terraform.tfstate`. It finds QuickRead's resources
  by their fixed names: ledger bucket `quickread-quality-<account>`, Athena workgroup `quickread`, Glue
  `quickread_quality.checks`, guardrail `quickread` (looked up at run time), Route 53 zone `var.domain`.
- **Rationale**: no `terraform_remote_state` coupling to the main stack's outputs; the names are already fixed (CI uses
  them). The QA stack needs no tfvars (domain and region have defaults; the deploy job sets `TF_VAR_git_sha`).

## R3 Reading the ledger

- **Decision**: two fixed Athena queries (evals, production) started together, polled every 0.5 s up to 25 s, results
  read with `GetQueryResults`. Only the start day is a parameter, passed as an Athena execution parameter.
- **Rationale**: SQL is the ledger's interface and part of the talk; the ledger is megabytes, so a query is cents per
  thousand and ~2-4 s. Fixed SQL keeps user input out of the query text.
- **Alternatives**: listing and reading S3 objects directly (grows with every run, re-implements filtering); caching
  results (not needed for one user).

## R4 Production measures

| Measure | Records | Value |
|---|---|---|
| Live judge faithfulness | `live_judge`, subject `daily` | avg score |
| Judge agreement (kappa) | `judge_agreement`, subject `agreement` (parallel work, specs/013-judge-agreement) | avg score |
| Owner approval | `feedback` | share passed (👍) |
| Digest first-try pass | `digest_check`, attempt ≤ 1 | share passed |
| Podcast first-try pass | `podcast_check`, attempt ≤ 1 | share passed |

A suite missing from the table's partition projection simply returns no rows.

## R5 Auth and UI reuse

- **Decision**: `qa/app.py` imports `quickread.web` for `secret`, `new_session`, `session_id`, `respond`, `static`
  (with `WEB_SECRET_ID` pointing at the QA secret `quickread/qa`), and the build puts `web/dist-qa` where `web.static`
  serves from in the QA zip. The JSON body parsing moves into `web.json_body` so both handlers share it.
- **Rationale**: one implementation of the security-sensitive code; the QA zip reuses the web Lambda's installed
  packages (copied, not re-installed). Same CSP and cookie flags as the web view.

## R6 Model ids

- **Decision**: allow-lists are OpenTofu variables. Defaults: models `eu.amazon.nova-2-lite-v1:0`,
  `eu.amazon.nova-pro-v1:0`, `eu.amazon.nova-micro-v1:0`, `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`;
  judges the same list. First entry of each is the form default (production model / production judge Nova Pro).
- **Note**: Claude ids route to the Anthropic API only once specs/013-claude-provider is merged and the key secret is
  set; until then such a run fails with the error in its log.

## R7 CodeBuild image and Python

- **Decision**: `aws/codebuild/amazonlinux-aarch64-standard:3.0`, `pip3 install uv==0.11.32`, `uv sync --locked`
  (downloads Python 3.13 when the image lacks it). No privileged mode, no VPC.
