# Research: Prompt experiments on the QA dashboard

## R1 How overrides reach the run

- **Decision**: the QA Lambda writes the overrides JSON to `prompts/<sha256>.json` in the QA bucket and passes the key
  (`PROMPTS_KEY`) plus the edited agents' names (`PROMPT_AGENTS`) as build environment overrides.
- **Rationale**: prompts are a few KB each; CodeBuild's StartBuild reference documents no size limit for
  `environmentVariablesOverride`, so relying on it risks a failed start on stage. A content-addressed key is
  idempotent and lets the run list say which agents were edited without reading S3.
- **Alternatives**: environment variables carrying the text (undocumented limit, bloats every BatchGetBuilds);
  `runs/<id>/prompts.json` (the build id is not known before StartBuild); Parameter Store (another service and IAM).

## R2 Applying an override in the eval process

- **Decision**: `agents.use_prompts()` rebinds the module globals `DIGEST_SYSTEM`, `PODCAST_SYSTEM`, `TOPICS_SYSTEM`;
  the agents read them at call time (`run(llm, DIGEST_SYSTEM, ...)`).
- **Rationale**: no signature change through the agents, the deployed runtime and the Lambdas; the eval process is
  the only one that calls it. `--stack` runs (specs/017) test deployed code, so `--prompts` is refused there.

## R3 What is recorded

- **Decision**: the live report gets `prompts` (all three agents, as run) and `edited_prompts` (sorted names). The
  ledger tags every record of the report with `prompt_hash` = first 12 hex of sha256 over the sorted-keys JSON of
  `prompts`.
- **Rationale**: the report is what the run and comparison pages already load; the ledger fingerprint keeps prompt
  variants apart in Athena without storing prompt text 30 times per run. The judge prompt is not recorded (spec
  assumption: measurement, versioned by the commit).

## R4 Diff

- **Decision**: line-level LCS diff of each differing agent prompt, run X against A, showing changed lines with one
  line of context and "⋯ N unchanged lines" in between; `−`/`+` signs plus destructive/muted colours.
- **Rationale**: prompts are one rule per line; a line diff is what reviewers know from code review and reads on a
  projector. Word-level diff skipped (spec assumption).

## R5 Claude cost

- **Decision**: `agents.converse` adds a Claude response's usage to the caller's `metering.Metered` client; prices from
  Anthropic's list (checked 2026-11-30): Haiku 5.5 $0.10/$0.50, Sonnet 5.5 $2/$10, Opus 5.5 $4/$20 per million tokens
  (input/output; output includes thinking tokens, which the API bills as output).
- **Rationale**: every model call already goes through `agents.converse` with the metered client, so one branch covers
  the agents and the judge, in-process and in the deployed runtime (which also wraps its client). Haiku's long-prompt
  price (> 100K input tokens) is ignored: no eval request comes close.
