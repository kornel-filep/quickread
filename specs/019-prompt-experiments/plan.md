# Implementation Plan: Prompt experiments on the QA dashboard

**Branch**: `claude/project-thread-im508x` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## Summary

The three agent system prompts (`DIGEST_SYSTEM`, `PODCAST_SYSTEM`, `TOPICS_SYSTEM` in `quickread/agents.py`) get two
small helpers there: `prompts()` (agent -> text as the process runs it) and `use_prompts(overrides)` (replace them in
this process only). `evals/live.py` takes `--prompts FILE` (JSON `{agent: text}`), applies it before any agent runs,
and writes `prompts` and `edited_prompts` into its report. The QA API serves the production prompts in `/api/config`,
accepts `prompts` and `label` on `POST /api/runs`, stores the overrides as `prompts/<sha256>.json` in the QA bucket and
passes `PROMPTS_KEY`, `PROMPT_AGENTS` and `LABEL` as build environment overrides; `scripts/qa_run.sh` copies the file
and hands it to `live.py`. The UI adds prompt editors and a label to the run form, a prompts card to the run page, and a
"Prompts" set-up row plus a line diff against run A to the comparison. Claude calls are metered by the same
`metering.Metered` wrapper as Bedrock calls (`agents.converse` counts them) at Anthropic list prices, and the ledger
tags each record of a run with a fingerprint of its prompts (`prompt_hash`, a field the ledger already has).

## Technical Context

- **Python 3.13** (eval runner, QA Lambda), React 19 + Tailwind + the dashboard's shadcn kit (`web/qa`), POSIX `sh`
  (`scripts/qa_run.sh`), OpenTofu (`infra/qa`). Tests: pytest + moto (S3), the existing fakes in `tests/test_qa.py`,
  vitest + Testing Library (`web/qa/src/App.test.tsx`).
- **Where overrides travel**: S3 object `s3://quickread-qa-<acct>/prompts/<sha256 of the JSON>.json`, written by the QA
  Lambda before `StartBuild`, read by the build (research R1).
- **Where prompts are recorded**: the live report (`runs/<id>/live.json`, already served by `GET /api/runs/<id>`).
- **Limits**: prompt 1..20,000 characters (production prompts are 2-5k); label up to 80 printable characters.
- **Constraints**: overrides never reach the deployed runtime or the daily Lambda; `--prompts` is refused with
  `--stack`; no new dependency; no new AWS service.

## Constitution Check

- **I Spec-driven**: spec, plan, research, data model, contracts, quickstart, tasks in this PR.
- **II Smallest change**: two helpers on existing module globals, one runner flag, three env vars, one S3 prefix, one
  ~25-line line-diff function; no new dependency, store or endpoint.
- **III Serverless**: same Lambda, CodeBuild and S3; zero idle cost (a few KB per edited run).
- **IV IaC**: the two IAM statements change in `infra/qa/main.tf`; asserted in `infra/qa/tests/plan.tftest.hcl`.
- **V Safety**: overrides validated at the API (allow-listed agent names, length, type), the runner re-checks agent
  names; the Lambda may only write `prompts/*`, the build may only read it; production prompts are untouched by
  construction (module globals of the eval process) and by test. Tests for validation, override application, the diff
  and the cost estimate.
- **VI Observable**: the run records its prompts and a fingerprint in the ledger; Claude tokens now reach the cost
  metrics the runner already emits. No new span or alarm: runs are on demand. No prompt text in logs (the build prints
  only agent names). Golden cases: none change, because no production prompt, model or tool changes (the feature lets
  the owner try prompts; it does not change one).

Post-design re-check: no violation.

## Project Structure

Changed only:

```text
quickread/agents.py        prompts(), use_prompts(), converse() meters Claude
quickread/metering.py      Claude list prices
quickread/ledger.py        prompt_hash from the report's prompts
evals/live.py              --prompts FILE; report gains prompts, edited_prompts
qa/app.py                  config.prompts; run prompts + label (validate, S3, env); run view label, edited_prompts
scripts/qa_run.sh          PROMPTS_KEY -> --prompts
infra/qa/main.tf (+test)   Lambda s3:PutObject prompts/*, build s3:GetObject prompts/*
web/qa/src/{types,Runs,Run,Compare}.tsx, App.test.tsx
tests/test_{qa,evals,agents,metering,ledger}.py
specs/016-qa-dashboard/contracts/qa-api.md (pointer), .claude/rules/evals.md (one line)
```

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| S3 object per override set | prompts are several KB each, three of them; CodeBuild documents no size limit for environment overrides, and a too-large StartBuild would fail on stage | prompts in build environment variables: undocumented limit, and every run list call (BatchGetBuilds) would carry them |
| Hand-written line diff (LCS) | ~25 lines for prompts of tens of lines | a diff library: a dependency for one view |
