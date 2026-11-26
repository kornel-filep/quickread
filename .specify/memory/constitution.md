<!--
Sync Impact Report
- Version: 1.0.0 -> 1.1.0 (MINOR: new principle VI)
- Added: VI. Observable and Evaluated by Default
- Modified: Development Workflow (make check, golden set)
- Templates: none need changes (plan template's Constitution Check reads this file)
- Follow-up: none
-->
# QuickRead Constitution

## Core Principles

### I. Spec-Driven Changes

Every change to this repository MUST go through the Spec Kit workflow before code is written.

- Features and other non-bug changes: `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-implement` → `/speckit-converge` (repeat implement and converge until `Converged`).
  `/speckit-clarify`, `/speckit-checklist` and `/speckit-analyze` are used when a spec is ambiguous
  or a change is large.
- Bug fixes: `/speckit-bug-assess` → `/speckit-bug-fix` → `/speckit-bug-test`. Only a `verified`
  verdict counts as fixed.
- Spec artifacts (`specs/`, `.specify/bugs/`) are committed in the same pull request as the code
  they describe.
- Exempt: typo fixes, dependency bumps with no behavior change, and edits to the Spec Kit or
  ponytail tooling itself. The pull request says which exemption applies.

Rationale: a single user drives this project from many short agent sessions; the spec is the
memory that survives between them.

### II. Smallest Complete Change

Code follows the ponytail rules (`.claude/skills/ponytail/SKILL.md`, full level by default).

- Before writing code, take the first option that fully works: not needed at all, already in the
  codebase, standard library or platform feature, an installed dependency, one line, and only then
  the minimum new code.
- No abstraction, option, config or "for later" code that a spec does not require.
- A deliberate shortcut carries a `shortcut: <the limit>, <when to upgrade>` comment.
- Plans MUST justify any new dependency, service or abstraction in the plan's complexity section.

Rationale: a personal digest has one user and a small budget; every extra line is maintenance
with no one else to share it.

### III. Serverless-First on AWS

QuickRead runs on managed, pay-per-use AWS services (Lambda, Step Functions, EventBridge
Scheduler, DynamoDB, S3, SES, Bedrock AgentCore).

- A long-running server (container, EC2) MUST be justified in the plan with the reason a managed
  service does not fit.
- Idle cost SHOULD be close to zero.

Rationale: the workload is a few scheduled runs a day; paying for idle capacity buys nothing.

### IV. Infrastructure as Code with OpenTofu

All AWS resources MUST be defined in OpenTofu and applied from the repository.

- No resources created by hand in the console, except one-time bootstrap (state bucket, account
  setup) that is documented in the repository.
- State, `*.tfvars` with real values, and secrets MUST NOT be committed.

Rationale: the infrastructure has to be reproducible and reviewable from the repository alone.

### V. Never Cut Safety or Tests for Logic

Being small never removes these:

- Validation at trust boundaries (fetched web content, model output, inbound email or chat).
- Error handling that prevents data loss (topics, topic categories and their history).
- Security: least-privilege IAM, secrets in a managed secret store, no credentials in code.
- New non-trivial logic (a branch, a loop, a parser, ranking, scheduling) ships with at least one
  small automated test.

Rationale: the digest acts on untrusted web content and sends email on the owner's behalf; a
mistake there costs more than the code it would have saved.

### VI. Observable and Evaluated by Default

Telemetry and AI quality checks are part of a change, not a follow-up
(`specs/006-observability-evals`).

- Telemetry uses OpenTelemetry (ADOT) and AWS-native services: CloudWatch, X-Ray/Transaction Search,
  AgentCore Observability, Bedrock invocation logging. No third-party observability SaaS.
- A new agent, tool or model call is traced (agent and tool spans follow the OpenTelemetry GenAI
  conventions); a new outcome worth alerting on gets an EMF metric and, if it needs action, an alarm.
- A change to AI behaviour (prompts, model, tools, ranking, validation) adds or updates golden cases in
  `evals/golden/` and keeps the offline evals passing; eval bars change only in a reviewed change.
- Telemetry never contains secrets (password, cookies, keys). Every new log group has a retention.
- Telemetry must not be able to fail a run.

Rationale: an agent's quality cannot be read from its code; traces and a scored golden set are how
a single owner knows a change made the digest better and not worse.

## Product Constraints

- English-language content only.
- Single user, private. No public sign-up, multi-tenancy or sharing features unless a spec for that
  is explicitly approved by the owner.
- Topics and non-interests are set and edited by talking to an agent, not through a form-heavy UI.
  Topic categories and their history are persisted.
- The output is one digest email per run, delivered with Amazon SES.

## Development Workflow

- Work happens on a branch and lands through a pull request that the owner reviews.
- Each pull request links its spec (or bug assessment) and states which constitution principles it
  touches.
- Before a pull request is marked ready, run `/ponytail-review` on the diff and resolve every
  "must fix" finding.
- `make check` (linters, tests, offline evals, OpenTofu validate/test) MUST pass before merge; CI
  runs it on every pull request.

## Governance

This constitution supersedes other practices in this repository. `CLAUDE.md` points agents here
and MUST stay consistent with it.

- Amendments are made with `/speckit-constitution` in a pull request the owner approves.
- Versioning follows semantic versioning: MAJOR for removing or redefining a principle, MINOR for
  a new principle or section, PATCH for wording.
- Every plan's constitution check MUST pass, or the deviation MUST be recorded in the plan's
  complexity section with its reason.

**Version**: 1.1.0 | **Ratified**: 2026-11-26 | **Last Amended**: 2026-11-26
