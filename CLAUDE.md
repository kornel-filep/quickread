# QuickRead: agent rules

Read `.specify/memory/constitution.md` before any change. It is the source of truth; this file
only tells you how to apply it.

## Every change goes through Spec Kit

Do not write or edit code, infrastructure or tests without the matching Spec Kit flow. The skills
are in `.claude/skills/speckit-*`.

| Change | Flow |
|---|---|
| Feature, refactor, infra, anything not a bug | `/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement` → `/speckit-converge` (repeat the last two until `Converged`) |
| Bug fix | `/speckit-bug-assess` → `/speckit-bug-fix` → `/speckit-bug-test` (only `verified` counts) |
| Ambiguous spec or big change | add `/speckit-clarify` before plan, `/speckit-analyze` before implement |
| Project principles | `/speckit-constitution` |

- If a session starts mid-feature, find the feature under `specs/` and continue from its last
  completed artifact instead of starting over.
- Commit spec artifacts (`specs/`, `.specify/bugs/`) in the same PR as the code.
- Exempt (say so in the PR): typo fixes, behavior-neutral dependency bumps, and changes to the
  Spec Kit or ponytail tooling itself.
- In an unattended session, answer Spec Kit's clarification questions from the constitution,
  the README and project memory where they settle it, and list every assumption in the PR.

## Ponytail is always on

Apply `.claude/skills/ponytail/SKILL.md` at the **full** level to every coding task, including
Spec Kit plans and implementation: the smallest complete change, no unrequested abstractions,
and never cut validation, data-loss handling, security or tests for logic. End replies with what
was skipped and any risk.

Before marking a PR ready, run `/ponytail-review` on the diff. Use `/ponytail-audit` for
whole-repo reviews and `/ponytail-debt` to list `shortcut:` comments.

## Observability and AI quality (constitution VI)

Strategy and contracts: `specs/006-observability-evals/` (span names, metrics, alarms in
`contracts/telemetry.md`; eval commands and bars in `contracts/evals.md`). Production quality (live judge, canary,
SLOs): `specs/007-live-quality-evals/`. Path-scoped details are in
`.claude/rules/`.

- `make check` must pass before a PR is ready: ruff (lint + format), mypy, oxlint, shellcheck, tflint,
  checkov, pytest, offline evals, web tests and build, `tofu fmt/validate/test`. `make lint` runs only the
  linters. Fix findings; do not add `noqa`/skips without a reason on the same line (checkov skips go in
  `.checkov.yaml` with the reason).
- Never merge a PR whose `eval-gate` check failed or is still running (specs/014-eval-gate-redteam), unless Kornel
  says in words to merge anyway. The private repo's plan has no branch protection, so this rule is the block.
  The gate runs against the PR's own deployed agents (specs/017-pr-agent-stacks), which the job always destroys; a
  failed `sweep` run on main means a PR stack leaked: read its log and clean up before merging more.
- Changing prompts, tools, the model, ranking or digest validation: add or update cases in `evals/golden/`,
  run `make check`, and say in the PR whether `make eval-live` was run (it needs AWS credentials; this
  cloud sandbox has none, so state that live scores are unverified).
- New agent, tool or AWS call: rely on ADOT for AWS SDK and Bedrock spans; add a manual span only for
  structure ADOT cannot see (agent runs, tool calls). New outcome worth alerting on: `obs.emf(...)` plus an
  alarm in `infra/observability.tf`.
- Never put secrets, cookies or passwords in logs, spans or metric properties.
- No third-party observability SaaS or wrapper libraries; OpenTelemetry API + AWS services only.

## Tooling provenance

- Spec Kit 1.4.5 (`specify-cli`, github/spec-kit), Claude integration, `sh` scripts, plus the
  bundled `bug` extension. Upgrade with `uv tool install specify-cli==<version>` then
  `specify init --here --force --integration claude --script sh`, and review the diff.
- Ponytail 5.3.3 skills (DietrichGebert/ponytail, MIT), copied as plain skills into
  `.claude/skills/ponytail*`. The plugin's hooks and status band are not installed here; install
  the plugin locally with `/plugin marketplace add DietrichGebert/ponytail` and
  `/plugin install ponytail@ponytail` if you want them.
