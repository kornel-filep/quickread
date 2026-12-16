# QuickRead

QuickRead is a personal, single-user daily news digest. Every morning it scours the web for the topics I care about, has an AI agent pick and summarize what is actually worth reading, and emails the result to my inbox.

## How it works

- **Ingest:** scheduled jobs pull English-language articles from RSS feeds, news APIs and web search.
- **Pre-rank:** topic keywords score candidates, hard filters drop anything on my "not interested" list, and a semantic memory of sent stories (Titan embeddings in Amazon S3 Vectors) drops stories I already got under another link.
- **Digest agent:** an agent running on Amazon Bedrock AgentCore reads the shortlist, browses for context where needed, and writes a concise digest.
- **Deliver:** the digest goes out by email (Amazon SES) every morning.
- **Topics agent:** topics and non-interests are set and edited by chatting with an agent, not through a form-heavy UI. Topic categories and their history are persisted.

## Principles

- Serverless-first on AWS (Lambda, Step Functions, EventBridge Scheduler, DynamoDB, S3, SES, AgentCore). A long-running server only where it clearly makes sense.
- Infrastructure as code with [OpenTofu](https://opentofu.org/).
- English content only.
- Single user, private. Not a public service.

## How changes are made

Use the Matt Pocock skills from the Codex plugin as needed. Follow the bundled [Ponytail rules](.agents/skills/ponytail/SKILL.md) for every code change. See [AGENTS.md](AGENTS.md) for project rules and PR checks.

## Status

MVP built (spec: [`specs/001-mvp-daily-digest`](specs/001-mvp-daily-digest/spec.md)): RSS collection, keyword
pre-ranking with hard non-interest filters, a digest agent and a topics agent on AgentCore Runtime (Amazon Nova 2 Lite on
Amazon Bedrock, via the Converse API), a daily SES email, and a password-protected web view with the topics chat. Deployed to eu-central-1.

The web view (spec: [`specs/004-web-ui-shadcn`](specs/004-web-ui-shadcn/spec.md)) is a React app in [`web/`](web/) built from
[shadcn/ui](https://ui.shadcn.com/) and [ui-layouts](https://www.ui-layouts.com/) components, served with a small JSON API by
the same Lambda Function URL. Add components with `cd web && npx shadcn add <name>` or `npx shadcn add @ui-layouts/<name>`.

Observability and AI quality (spec: [`specs/006-observability-evals`](specs/006-observability-evals/spec.md)): every
request is traced end to end with OpenTelemetry (ADOT) into X-Ray / CloudWatch Transaction Search, Application Signals
and AgentCore Observability, including each Bedrock call and agent tool call (GenAI semantic conventions). Every model
prompt and response goes to Bedrock model invocation logging, run metrics are CloudWatch EMF lines, alarms email the
owner, and the `quickread` CloudWatch dashboard shows it all. A 100-case synthetic golden dataset
([`evals/golden/`](evals/golden/)) scores topic picking, ranking, non-interest filtering and summary faithfulness.

Semantic memory (spec: [`specs/007-semantic-memory`](specs/007-semantic-memory/spec.md)): every sent story is embedded
with Amazon Titan Text Embeddings V2 and stored in Amazon S3 Vectors. QuickRead uses similar reports to find earlier coverage.
The digest compares the source text before it omits a repeat or explains a change.
The web reader shows earlier coverage and corrections. Select **Follow** to check the configured feeds
for updates. A story stays active for 90 days from first coverage. You can renew a follow for 90 days.
Explicit exclusions pause monitoring. The digest includes up to 25 items. The **Following** view shows
additional updates. Chat can still search previous digests.

Owner feedback (spec: [`specs/007-digest-feedback`](specs/007-digest-feedback/spec.md)): every story in the email and
the web view has 👍/👎. Email links are signed, so rating needs no sign-in. Ratings are stored in DynamoDB, counted in
CloudWatch (`FeedbackUseful`, `FeedbackNotUseful`, approval % on the dashboard), and can be exported as draft golden
cases, so real judgements grow the eval set.

Audio digest (spec: [`specs/007-polly-audio-digest`](specs/007-polly-audio-digest/spec.md)): Amazon Polly (generative
voice) reads each digest aloud into a private S3 bucket. The email has a "Listen" link to that day's page in the web view,
which plays the MP3 through a 1-hour presigned URL. Since [`specs/008-podcast-deep-dive`](specs/008-podcast-deep-dive/spec.md)
the audio is a short deep-dive podcast: a podcast agent picks 2-3 stories from different topics, reads their full
articles and writes a spoken script that says only what the articles say (validated and, with the guardrail, grounded);
if it fails, Polly reads the digest instead.

Quality ledger (spec: [`specs/010-quality-ledger`](specs/010-quality-ledger/spec.md)): every quality check result is kept
for good as JSON Lines in a private, versioned S3 bucket: each digest and podcast submit with its failure codes, each
daily run, each live-judge verdict, each rating, and the offline and live golden evals of every deployed commit, tagged
with commit, model and prompt hash. Query it in the Athena console (workgroup `quickread`, table
`quickread_quality.checks`); the saved queries chart first-try pass rate, attempts and fallbacks, failure mix and scores
by version. CloudWatch keeps the alarms and the dashboard.

Eval gate and red team (spec: [`specs/014-eval-gate-redteam`](specs/014-eval-gate-redteam/spec.md)): every pull request
that can change the AI deploys its own copy of the agents to AWS (runtime, guardrail, catalogue table, story memory,
spec: [`specs/017-pr-agent-stacks`](specs/017-pr-agent-stacks/spec.md)), runs the golden set against that deployed
agent as production would call it, then destroys the stack whatever the result. The run includes 25 prompt-injection attacks
([`evals/golden/redteam.jsonl`](evals/golden/redteam.jsonl)) aimed at the digest, the podcast, the topic chat and the
story memory. A score that drops below the committed [`evals/baseline.json`](evals/baseline.json) (beyond one case of
noise) blocks the merge. Successful attacks are listed on the pull request and charted, but do not block: the model
obeys one or two random attacks per run, so a count would block at random. Each run reports its tokens and estimated cost and is kept in
the quality ledger (`golden_pr`, `redteam`) for the QA dashboard.

Judge agreement (spec: [`specs/015-judge-agreement`](specs/015-judge-agreement/spec.md)): can you trust the judge? Every
morning the judge model also says, for each story you rated, whether you would find it useful given your topics; the
saved query `judge-agreement` shows how often it agrees with your 👍/👎 (Cohen's kappa with a 95% interval, confusion
matrix, both 👍 rates) per day and judge version. Under 30 ratings the row says the sample is too small.

QA dashboard (spec: [`specs/016-qa-dashboard`](specs/016-qa-dashboard/spec.md)): a separate, password-protected app at
`https://quickread-qa.<domain>` with its own stack ([`infra/qa/`](infra/qa/)). It charts every golden eval metric over time
per commit and model, and the daily production measures (live judge, judge agreement, owner approval, first-try pass rates),
straight from the quality ledger with Athena. It also starts eval runs of the deployed commit in AWS CodeBuild: pick the
evals, the model under test, the judge and the guardrail; the run's scores against the bars land on its page and, tagged
`source=qa`, in the ledger. One run at a time. The judge may be the model under test, to measure self-grading. Tick two to
four runs to compare them side by side ([`specs/018-compare-runs`](specs/018-compare-runs/spec.md)): what differs in their
set-up, which bars newly missed or met since the oldest run, and every metric as one bar per run. Code: [`qa/app.py`](qa/app.py), UI in [`web/qa/`](web/qa/), runner
[`scripts/qa_run.sh`](scripts/qa_run.sh).

## Commands

Prerequisites: [uv](https://docs.astral.sh/uv/), [Node](https://nodejs.org/) 22+ (web UI) and, for infrastructure checks, [OpenTofu](https://opentofu.org/).

| Command | What it does |
|---|---|
| `make check` | Linters (ruff, mypy, oxlint, shellcheck, tflint, checkov), unit tests, offline evals (golden set: ranking, filtering, reference summaries; topic-change scenarios; adversarial agent output), web UI tests and build, and OpenTofu fmt/validate/test. No AWS needed. |
| `make lint` | Only the linters. |
| `make eval-live` | The golden set against the real agents on Bedrock, with a judge model. Needs AWS credentials. Add `ARGS="--publish --report build/eval-report.json"` to chart the scores in CloudWatch and keep a JSON report. With an `aws login` session, run `eval "$(aws configure export-credentials --format env)"` first (boto3 cannot read that login without `botocore[crt]`). |
| `make feedback-drafts` | The owner's 👍/👎 ratings as draft golden ranking cases in `build/feedback-drafts.jsonl`, to review and add to the golden set. Needs AWS credentials. |
| `uv run python scripts/ledger_backfill.py` | One-off: copies CloudWatch metric history, 30 days of check failures from the logs and the stored ratings into the quality ledger. Re-running overwrites. Needs AWS credentials. |
| `make build` | Builds `build/quickread.zip` (Lambdas, with the web UI), `build/agent.zip` (AgentCore Runtime, plus ADOT), and the QA dashboard's `build/qa.zip` and `build/qa-src.zip`. |
| `uv run python evals/live.py --only ranking,summaries` | Live evals of only some sections (chats, ranking, summaries, podcasts, dedup, recall, guardrail). |
| `cd web && npm run dev` | The web UI on localhost (API calls need a deployed backend; tests mock them). `npm run dev:qa` for the QA dashboard. |

Deploying: see [`infra/README.md`](infra/README.md).
