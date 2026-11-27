# Implementation Plan: QuickRead QA dashboard

**Branch**: `claude/project-thread-aivl4w` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

A second, separately deployed app: `qa/app.py` is a Lambda (Function URL behind its own CloudFront distribution at
`quickread-qa.<domain>`) serving a React UI built from the same `web/` toolchain (`web/qa/`, own bundle `web/dist-qa`)
and a small JSON API. The API reads history from the quality ledger with two fixed Athena queries, and starts, lists
and reads eval runs. A run is one AWS CodeBuild build of the deployed commit's source (`git archive`, uploaded by the
QA stack): `scripts/qa_run.sh` runs `evals/live.py --only <suites>` and/or `evals/offline.py` with the chosen
`MODEL_ID` / `JUDGE_MODEL_ID` / guardrail, copies the JSON reports to the QA bucket and writes them to the ledger with
`source=qa`. The infrastructure is its own OpenTofu root module, `infra/qa/` (own state key), applied by the deploy job
after the main stack. Sign-in, sessions, JSON responses and static files reuse `quickread/web.py` as is.

## Technical Context

- **Python 3.13** Lambda (arm64), boto3 from the zip (same locked deps as the web Lambda); pytest + moto for tests,
  Athena and CodeBuild faked with small stubs (moto's Athena and CodeBuild support is too thin to be worth it).
- **UI**: React 19 + Tailwind + the existing shadcn components; a second Vite config (`web/vite.qa.config.ts`, root
  `web/qa`). Charts: a ~80-line SVG component, no chart library.
- **History**: Athena workgroup `quickread`, database `quickread_quality`, table `checks` (specs/010). Two fixed queries,
  the only parameter is the start day (`ExecutionParameters`), started together and polled (≤ 25 s).
- **Runs**: CodeBuild project `quickread-qa-evals`, ARM small, `concurrent_build_limit = 1`, 60-min timeout, S3 source
  `src/qa-src.zip` in bucket `quickread-qa-<account>`; run settings are build environment-variable overrides, so the
  build itself is the run record (no table). Reports at `runs/<build uuid>/{live,offline}.json`.
- **Models**: allow-lists in `var.qa_models` / `var.qa_judges`, passed to the Lambda as JSON env. `claude-*` ids go to
  the Anthropic API through the parallel provider (specs/013-claude-provider): the CodeBuild role may read the secret
  `quickread/anthropic`.
- **Guardrail**: looked up by name (`quickread`) at run time with `bedrock:ListGuardrails`, version DRAFT, as deployed.
- **Constraints**: one run at a time (API check + build concurrency 1); judge ≠ model; inputs only from allow-lists.

## Constitution Check

- I: spec, plan, tasks, contracts in the PR. II: one Lambda module, one shell script, one SVG chart, one tofu root;
  reuses `web.py` auth, the eval report format, the ledger writer and the existing UI kit; no new dependency.
- III: Lambda, CloudFront, CodeBuild, Athena, S3: pay per use, zero idle cost. CodeBuild is a managed build runner,
  not a server (justified below). IV: all in OpenTofu (`infra/qa/`); deploy-role additions in `infra/ci` (Kornel
  applies them before the merge).
- V: password + signed cookie + JSON-only writes as in the web view; allow-lists and fixed SQL at the trust boundary;
  least-privilege roles (QA Lambda cannot invoke models or touch DynamoDB; CodeBuild role has no DynamoDB, SES or
  production write); validation and the run guard are tested.
- VI: Lambda with X-Ray active tracing and JSON logs, log groups with 30-day retention; runs write to the ledger; no
  secrets in logs or run settings. No new alarm: runs are on demand and their result is on the page.

## Project Structure

New: `qa/__init__.py`, `qa/app.py`, `scripts/qa_run.sh`, `infra/qa/{main,variables,versions,outputs}.tf`,
`infra/qa/tests/plan.tftest.hcl`, `web/vite.qa.config.ts`, `web/qa/index.html`, `web/qa/src/*`, `tests/test_qa.py`.
Changed: `evals/live.py` (`--only`), `evals/offline.py` (bars in the report), `quickread/ledger.py` (source argument),
`quickread/web.py` (body parsing as a function), `web/src/pages/Login.tsx` (title props), `web/package.json`,
`web/tsconfig.json`, `scripts/build.sh`, `scripts/check.sh`, `.github/workflows/check.yml`, `infra/ci/main.tf`,
`.checkov.yaml`, `pyproject.toml`, READMEs.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| Separate root module `infra/qa/` | owner wants an app of its own; it deploys, fails and is destroyed without touching QuickRead | a file in `infra/`: one state for both apps |
| CodeBuild project | evals need dev deps (moto), up to ~30 min, and the uv lockfile | Lambda: 15-min cap, no dev deps in the zip; GitHub Actions dispatch: needs a GitHub token in AWS and spends Actions minutes |
| Second Vite config in `web/` | separate bundle, shared components and lockfile | separate `qa/web` npm project: second lockfile and install for the same components |
| Hand-made SVG chart | a few line/dot charts | a chart library: +100 KB for what 80 lines do |
| `live.py --only` | pick evals per run | always all suites: the request is to pick them |
