# Research: Deploy QuickRead on every merge to main

## R1 Where the deploy job lives

- **Decision**: a second job `deploy` in `.github/workflows/check.yml` with `needs: check`, running on push to
  `main` and `workflow_dispatch` on `main`.
- **Rationale**: `needs` is the only built-in way to wait for checks; a separate workflow would need
  `workflow_run`, which runs from the default branch's workflow file and is harder to read.
- **Alternatives**: separate `deploy.yml` with `workflow_run` (more moving parts); deploy without checks
  (could apply a broken build).

## R2 Trust scope

- **Decision**: `token.actions.githubusercontent.com:sub` StringEquals
  `repo:kornel-filep/quickread:ref:refs/heads/main`, `aud` = `sts.amazonaws.com`. No GitHub environment.
- **Rationale**: pins the role to `main` in AWS itself, with no GitHub repo setting to keep in sync. Using an
  environment would change `sub` to `environment:<name>` and move the branch restriction into a GitHub
  setting.
- **Alternatives**: environment `production` with a branch policy (extra setting, no approval wanted).

## R3 Where the role is defined

- **Decision**: own root module `infra/ci`, state key `quickread/ci.tfstate` in the same bucket, applied by
  hand. Role name `github-deploy-quickread`, outside the `role/quickread-*` pattern the deploy role may edit.
- **Rationale**: the role cannot grant itself more access, and there is no chicken-and-egg with the main
  stack. Changes to the role are rare and done from Kornel's machine.

## R4 Permissions

- **Decision**: per-service wildcards limited to QuickRead resource ARNs (`table/quickread`,
  `secret:quickread/*`, `function:quickread-*`, `log-group:/aws/lambda/quickread-*`, buckets
  `quickread-code-*`, `schedule/default/quickread-*`, `budget/quickread-*`, `group/quickread`, AgentCore in
  this account and region, SES identities in this account and region). IAM is an explicit list of role and
  inline-policy actions on `role/quickread-*` (no managed-policy attach) plus `iam:PassRole` limited to
  Lambda, AgentCore and Scheduler. State: `s3:ListBucket` on the bucket and object actions on
  `quickread/terraform.tfstate*` only (so a run cannot read or change `ci.tfstate`).
- **Rationale**: the AWS provider calls many read APIs per resource (S3 alone ~20); an exact action list
  cannot be tested without AWS and a gap fails a deploy on `main`. Scoping by resource name keeps the
  blast radius to QuickRead.
- **Accepted risk**: creating `quickread-*` roles with inline policies can grant more than the deploy role
  has. A permissions boundary would close that but needs every role in the stack changed;
  `shortcut:` comment marks when to add it (more than one person with merge rights).

## R5 Inputs not in git

- **Decision**: repo variable `AWS_ROLE_ARN`; repo secret `TFVARS` = the contents of Kornel's
  `infra/terraform.tfvars`. `backend.hcl` is generated from `backend.hcl.example` with the account ID from
  `aws sts get-caller-identity`, exactly as the README bootstrap does.
- **Rationale**: no account ID or email committed; one secret mirrors the one local file.
- The deploy job is skipped while `AWS_ROLE_ARN` is unset, so `main` stays green between merge and bootstrap.

## R6 Overlap

- **Decision**: job `concurrency: { group: deploy, cancel-in-progress: false }`, plus the existing S3
  lockfile.
- **Rationale**: never cancels an apply mid-way; GitHub keeps only the newest pending run, which contains
  every earlier merge.
- Found in review: two merges' checks can finish out of order, so an older commit could deploy after a
  newer one. The deploy step first compares its commit with `main`'s head (`git ls-remote`) and exits
  cleanly if `main` has moved on; the newer run deploys.

## R7 Provider lock file

- Still not committed (gitignored shortcut from the MVP). CI resolves providers within the version
  constraints each run, the same as Kornel's machine. Unchanged by this feature.
