# QuickRead: agent rules

## How to work

Use the Matt Pocock skills from the Codex plugin as needed. For example, use
`/diagnosing-bugs` to investigate a failure, `/tdd` to test a change, and `/pr` to write the PR.
The files in `specs/` and `docs/bugs/` are reference material. New changes need no spec or bug report.

Work on a branch. Open a PR for owner review. Explain any new dependency, service or abstraction.
Resolve all must-fix review findings and pass `make check` before merge.

## Project constraints

- Keep QuickRead private and in English for one user. Get owner approval before adding users or sharing.
- Edit topics and non-interests through chat. Keep topic categories and their history.
  Send one digest email per run through Amazon SES.
- Use managed AWS services with low idle cost. Explain why a long-running server is necessary.
- Define and apply AWS resources with OpenTofu. Document any one-time manual setup.
  Never commit state, real variable values or secrets. Use a managed secret store and minimum IAM permissions.
- Validate external input and model output. Add a test for each new piece of non-trivial logic.
- Set retention for each new log group. Keep telemetry failures from stopping a run.
  Get review for changes to evaluation thresholds.

## Ponytail is always on

Apply `.agents/skills/ponytail/SKILL.md` at the **full** level to every coding task, to make
the smallest complete change. Keep validation, data-loss handling, security and tests for logic. End replies with what
was skipped and any risk.

Before marking a PR ready, run `/ponytail-review` on the diff. Use `/ponytail-audit` for
whole-repo reviews and `/ponytail-debt` to list `shortcut:` comments.

## Observability and AI quality

Strategy and contracts: `specs/006-observability-evals/` (span names, metrics, alarms in
`contracts/telemetry.md`; eval commands and bars in `contracts/evals.md`). Production quality (live judge, canary,
SLOs): `specs/007-live-quality-evals/`. Path-scoped details are in
`.agents/rules/`.

- `make check` must pass before a PR is ready: ruff (lint + format), mypy, oxlint, shellcheck, tflint,
  checkov, pytest, offline evals, web tests and build, `tofu fmt/validate/test`. `make lint` runs only the
  linters. Fix findings; do not add `noqa`/skips without a reason on the same line (checkov skips go in
  `.checkov.yaml` with the reason).
- Never merge a PR whose `eval-gate` check failed or is still running (specs/014-eval-gate-redteam), unless Kornel
  says in words to merge anyway. The private repo's plan has no branch protection, so this rule is the block.
  The gate runs against the PR's own deployed agents (specs/017-pr-agent-stacks), which the job always destroys; a
  failed `sweep` run on main means a PR stack leaked: read its log and clean up before merging more.
- Changing prompts, tools, the model, ranking or digest validation: add or update cases in `evals/golden/`,
  run `make check`, and say in the PR whether `make eval-live` was run. It needs AWS credentials.
  If you skip it, report that live scores are unverified.
- New agent, tool or AWS call: rely on ADOT for AWS SDK and Bedrock spans; add a manual span only for
  structure ADOT cannot see (agent runs, tool calls). New outcome worth alerting on: `obs.emf(...)` plus an
  alarm in `infra/observability.tf`.
- Never put secrets, cookies or passwords in logs, spans or metric properties.
- No third-party observability SaaS or wrapper libraries; OpenTelemetry API + AWS services only.

## Tooling

Use the bundled Ponytail 5.3.3 skills in `.agents/skills/`.
Before you edit a file, read each rule in `.agents/rules/` whose `paths` match the file.

## Agent skills

### Issue tracker

Use local Markdown files in `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default labels. See `docs/agents/triage-labels.md`.

### Domain docs

QuickRead has one domain. See `docs/agents/domain.md`.

### Reader design

Before you change the reader, shared navigation or morning email, read the
[design guide](docs/design/README.md). Compare your changes with the applicable mockups.
