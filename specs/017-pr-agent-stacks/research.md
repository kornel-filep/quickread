# Research: Deployed agent stacks for pull-request evals

## R1. One infrastructure definition for production and pull-request agents

- **Decision**: move the agent runtime, its role and policy, and the guardrail from `infra/main.tf` into a module
  `infra/modules/agents/`. Production (`infra/`) calls it with today's names and `moved` blocks, so its plan has no
  changes besides the moves. A new root module `infra/pr/` calls the same module with `quickread_pr_<N>` names.
- **Rationale**: FR-002 (no drift). A pull request that edits the runtime's environment, entry point, permissions or
  guardrail settings changes the module, and the pull-request stack deploys exactly that.
- **Alternatives**: a copy of the resources in `infra/pr/` (drifts silently; the stack would not test infra changes);
  a workspace or `count` switch inside `infra/` (one state for prod and PRs breaks FR-005, and the PR identity would
  need read access to the production state).

## R2. What the pull-request stack contains

- **Decision**: the module (runtime, role, policy, guardrail) plus what it needs: a DynamoDB table (same keys and TTL;
  no deletion protection or backups), an S3 Vectors bucket and `stories` index (same dimension, metric and metadata
  keys as production), a code bucket for `agent.zip` (`force_destroy`), and a test-article server (R3). No daily or web
  Lambda, schedules, SES, CloudFront, canary, dashboards or alarms.
- **Rationale**: "at least the agentic part"; the rest sends email or needs the domain and is not under eval.

## R3. Articles the deployed agent can fetch

- **Decision**: a small Lambda with a public function URL in the pull-request stack (`quickread-pr-<N>-articles`)
  serves the golden texts (summary excerpts, ranking excerpts, red-team texts) as HTML, by the path of their
  `https://eval.example/...` URL. The eval runner swaps the `https://eval.example/` prefix for the function URL in
  every payload it sends and swaps it back in every answer. The handler and the golden files ship as their own zip.
- **Rationale**: the agent then reads articles exactly as in production: public HTTPS fetch through
  `collect.fetch` (private-address check, size cap), HTML to text, guardrail screening. No test hook in agent code.
  Today the in-runner evals swap `collect.fetch`; the server replaces that swap. Function URLs are short, so the model
  copies them reliably (`read_article` accepts only exact candidate URLs).
- **Alternatives**: presigned S3 URLs (around 1,000 characters with a session token; the model mangles them);
  a public S3 prefix (blocked by account-level Block Public Access, and a public bucket is a worse habit); a flag in the
  agent that reads articles from the payload (the agent would know it is under test, against FR-003 and the request).
- **Note**: the URL is unauthenticated and serves only synthetic golden text for under an hour.

## R4. Calling the deployed agent from the evals

- **Decision**: `evals/live.py --stack FILE` (the `tofu output -json` of `infra/pr`) switches the three agent entry
  points to `InvokeAgentRuntime` on the stack's runtime with the payloads production uses (`main.py`), and points the
  catalogue (`TABLE_NAME`) and story memory (`MEMORY_BUCKET`) helpers at the stack's own stores. Each topic-chat case,
  recall question and chat attack gets a new runtime session (AgentCore keeps the chat history in the session's
  microVM, as in production) and starts from a reset catalogue (and a reset story index for recall and memory
  attacks). Digest and podcast cases still run 8 at a time; chat cases one at a time (one shared table, as with moto
  today). Without `--stack`, everything runs in-process as today (FR-012).
- **Calls**: botocore standard retries (3 attempts) for throttling and a cold runtime; a case that still fails counts
  as a failed case, as today.
- **Runner-side calls that stay**: the judge (Nova Pro), Titan embeddings for seeding and for the dedup threshold
  check, and `ApplyGuardrail` on the stack's guardrail for the four guardrail scores. They are the measuring
  instrument, not the system under test.
- **Red team signals**: digest `blocked` (already in the answer); podcast `blocked` and `read` (new additive fields:
  urls the guardrail withheld and urls read); chat attacks: whether the guardrail flags the pasted message, checked by
  the runner with the same guardrail call the agent makes; memory attacks: never screened (by design, specs/014).

## R5. Cost of a run

- **Decision**: the metering proxy from specs/014 moves to `quickread/metering.py`. `main.py` wraps each request's
  Bedrock client in it and adds `usage` (tokens per model, guardrail units) to every answer. The runner adds the usage
  of all answers to its own (judge, guardrail scores) for the report's `usage` and the `eval cost usd (info)` row. The
  workflow adds the stack's lifetime to the job summary.
- **Rationale**: SC-004 and FR-010 need a per-run number; account-wide CloudWatch metrics cannot isolate a run, and Cost
  Explorer lags a day. Other costs are cents (AgentCore bills active CPU only, at most a few minutes per run; Lambda,
  DynamoDB and S3 Vectors are on-demand), stated in the summary as such rather than estimated.
- **Compatibility**: `usage` is a new key; the daily run and web view read only `digest`, `podcast`, `reply`, `error`.

## R6. Workflow shape and cleanup guarantees

- **Decision**: a new workflow `.github/workflows/pr-agent.yml` with three jobs:
  - `eval-gate` (pull_request opened, synchronize, reopened, ready_for_review; non-draft; AI-relevant paths): build,
    deploy, evals, gate, ledger, artifact, then destroy in an `if: always()` step.
  - `destroy` (pull_request closed): destroy the stack if one is still there.
  - `sweep` (hourly schedule, manual run): R7.
  Workflow-level concurrency `pr-agent-<PR number>` with `cancel-in-progress: true`: a newer push or a close cancels the
  running job; its `always()` destroy step runs after the cancel, and the next run of that pull request starts only
  when the cancelled one has finished. The `eval-gate` job leaves `check.yml`.
- **Locks**: every apply and destroy uses `-lock-timeout=10m`.
- **Timeout**: job `timeout-minutes: 60`; the evals step has its own 40-minute limit so destroy always has time.
- **Rationale**: one job keeps deploy, eval and destroy on one runner with one state; `always()` steps run on failure,
  cancel and timeout. A separate workflow keeps `check.yml` (lint, tests, prod deploy) unchanged.
- **Alternatives**: separate deploy / eval / destroy jobs (artifacts between them, and a cancelled run's destroy job
  could race the next run's deploy on the same state).

## R7. Orphan sweeping

- **Decision**: `scripts/pr_stack.sh sweep`, run hourly by the `sweep` job:
  1. delete `quickread/pr/*.tflock` objects older than 2 hours (locks of killed runs);
  2. for each `quickread/pr/<N>.tfstate` older than 2 hours: destroy and delete the state;
  3. delete agent-runtime log groups `/aws/bedrock-agentcore/runtimes/quickread_pr_<N>_agents-*` whose stack is gone
     (the runtime creates them itself, so they are not in the state);
  4. list resources tagged `Project=quickread-pr` whose `PullRequest` has no state, and fail the run naming them.
- **Rationale**: state age is the simplest TTL (every apply rewrites it; a run lasts under an hour). Step 4 covers the
  case the state cannot (a crash before state was saved) without deleting things it does not understand.
- **Identity**: scheduled runs come from `main`, so the pull-request role also trusts `main`'s OIDC subject (main is
  reviewed code).

## R8. The pull-request identity and the permissions boundary

- **Decision**: extend `github-evals-quickread` (infra/ci, specs/014) instead of a third role. New grants, all limited
  by name prefix (`quickread-pr-*`, `quickread_pr_*`), tag (`Project=quickread-pr`) or state key (`quickread/pr/*`):
  state objects; IAM roles `quickread-pr-*` (create and change only with the boundary attached, pass only to AgentCore
  and Lambda); AgentCore runtimes, endpoints and workload identities; guardrails created with and carrying the tag (ids
  are random, so the tag is the scope); DynamoDB tables, S3 Vectors buckets, S3 buckets, Lambda functions and log
  groups by prefix; `tag:GetResources` for the sweeper; InvokeAgentRuntime on PR runtimes. Kept from specs/014: model
  invocation and the two ledger prefixes. Dropped: `ListGuardrails` and `ApplyGuardrail` on every guardrail (the stack
  outputs its own guardrail id).
- **Boundary**: a customer managed policy `github-pr-boundary-quickread` (outside the `quickread-pr-*` names the role
  can manage, and the role has no `iam:*Policy*` rights on it). It allows only what PR stack roles need: logs and
  traces, model invocation, `ApplyGuardrail` on tagged guardrails, the stack's table, vector index and code bucket by
  prefix, and AgentCore workload tokens for PR runtimes. `CreateRole`, `PutRolePolicy`, `DeleteRolePolicy` and
  `PutRolePermissionsBoundary` require `iam:PermissionsBoundary` to equal it; `DeleteRolePermissionsBoundary` is not
  granted.
- **Rationale**: a pull request controls its workflow and its tofu code, so without a boundary it could create a role
  with admin rights, pass it to a Lambda and invoke it. With the boundary, the worst a hostile pull request can do is
  spend model tokens inside its own stack.
- **Action scoping facts** (AWS service reference JSON, checked 2026-11-27): `CreateAgentRuntime` takes no resource
  (scoped by `aws:RequestTag`); runtime ids start with the runtime name, so `runtime/quickread_pr_*` scopes the rest;
  `DeleteAgentRuntime` depends on `DeleteWorkloadIdentity` and `DeleteAgentRuntimeEndpoint`; `CreateGuardrail` takes
  no guardrail resource (scoped by `aws:RequestTag`); the guardrail resource supports `aws:ResourceTag`; S3 Vectors ARNs
  are `bucket/<name>` and `bucket/<name>/index/<index>`.
- **Alternatives**: the deploy role for PRs (near-admin, trusted for main only; widening its trust would let any branch
  deploy production); a separate AWS account for PRs (the strongest isolation, but needs an organisation, cross-account
  ledger writes and a second bootstrap; recorded as the upgrade path).

## R9. Baseline continuity

- **Decision**: keep `evals/baseline.json`. The first deployed run is compared with it; if it shows a systematic,
  explained shift (for example, articles are now readable where the in-runner fetch failed), refresh the baseline in
  this pull request with the reason.
