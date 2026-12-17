# QuickRead

QuickRead prepares a private daily digest for a small group of invited readers.
Each reader has a separate account, catalogue, history, story memory and preferences.
The interface and written digest can use English or Hungarian. Readers can use sources in either language or both.

## First use

1. The administrator generates a random code and copies it once. It expires in seven days.
2. The reader enters the code and chooses an available email address.
   In the SES sandbox, Amazon can send a verification link first. Open it and return to QuickRead.
   Select **Request QuickRead code**. Enter the separate code from QuickRead to verify the address.
   The reader sets a first name and password. The administrator must use an authenticator.
   Other readers can set one up in Settings. Save the single-use recovery codes separately.
3. Choose interests, exclusions and languages. Check recent coverage.
   Try up to ten headlines or skip the exercise. Review the priorities before you confirm them.
4. Confirmation starts the first full digest. Daily email starts on. English audio and
   **Improve QuickRead** start off. Use **Settings** to change these choices or repeat calibration.

For an existing installation, read the [migration and rollback instructions](docs/migration.md)
before you merge or deploy. Registration stays closed until the operator completes the checks.
See the [agreed plan](docs/multi-reader-plan.md) and [account decisions](docs/adr/0005-reader-accounts.md).

## How it works

- At 07:00 in Budapest, the dispatcher collects public RSS articles once.
  Each active reader who has completed calibration gets a separate job. At most five jobs run at once.
- Keyword filters remove non-interests. The daily job checks earlier stories and personal preferences.
  An Amazon Bedrock AgentCore agent selects and summarizes the news.
- One transaction publishes the digest and its repeat markers for that reader and local day.
  The job then attempts one Amazon SES briefing if the reader wants email. A mail error leaves the web digest available.
- Use chat to change topics and exclusions. QuickRead keeps topic categories and change history.
  The administrator manages invitations and account access. The administrator cannot read other readers' digests in the app.
- Use [OpenTofu](https://opentofu.org/) to manage the AWS resources. See [infrastructure setup](infra/README.md).

For a Hungarian digest with English sources, QuickRead asks the Bedrock judge model for title translations in one batch.
This request contains only public titles. The writer can use the suggested words. QuickRead checks the final text against the
original report. It also checks numbers and weekdays in both languages.

## How changes are made

Use the Matt Pocock skills from the Codex plugin as needed. Follow the bundled [Ponytail rules](.agents/skills/ponytail/SKILL.md) for every code change. See [AGENTS.md](AGENTS.md) for project rules and PR checks.

## Reader and services

The web view (spec: [`specs/004-web-ui-shadcn`](specs/004-web-ui-shadcn/spec.md)) is a React app in [`web/`](web/) built from
[shadcn/ui](https://ui.shadcn.com/) and [ui-layouts](https://www.ui-layouts.com/) components, served with a small JSON API by
the same Lambda Function URL. Add components with `cd web && npx shadcn add <name>` or `npx shadcn add @ui-layouts/<name>`.

Amazon Cognito checks passwords and authenticator codes. The app maps a verified address to a permanent
reader ID. A change of email keeps the same ID. Only a trusted job or an active session can select a reader.
See the [reader design guide](docs/design/README.md) and [data inventory](docs/migration.md#data-inventory).

Semantic memory (spec: [`specs/007-semantic-memory`](specs/007-semantic-memory/spec.md)): every sent story is embedded
with Amazon Titan Text Embeddings V2 and stored in Amazon S3 Vectors. QuickRead uses similar reports to find earlier coverage.
The digest compares the source text before it omits a repeat or explains a change.
The web reader shows earlier coverage and corrections. Select **Follow** to check the configured feeds
for updates. A story stays active for 90 days from first coverage. You can renew a follow for 90 days.
Explicit exclusions pause monitoring. The digest includes up to 25 items. The **Following** view shows
additional updates. Chat can still search previous digests.

**Feedback** applies to one digest item. Sign in to the correct account to rate a story from an email.
Select a reason in the reader, or select the same thumb again to remove a rating and its reason.
A signed link cannot change another account. Old anonymous links no longer work.

**Learning from feedback** starts in personalized mode for new readers. Migration preserves the existing mode.
Open **Topics → Learning from feedback** to inspect ratings, edit a suggestion, approve a change or undo it.
You can also ask the topics assistant about a preference. Confirm each proposed edit in chat.

- Shadow mode delivers the baseline and compares it with personalized ranking. Baseline mode turns off blind
  comparisons for new runs. Both modes apply approved preferences. The original ranking uses only the topic rules.
- Pause freezes learned preferences. Resume includes ratings from the pause. Reset ignores earlier evidence and keeps
  the ratings. Disable stops learning for one preference. Explicit exclusions always apply.
- Three different stories and 70% weighted agreement permit an adjustment. A rating without a reason has half the
  weight. Evidence loses half its weight every 30 days. Each net vote changes the score by three percentage points.
  The combined change cannot exceed 25% in either direction. Excess coverage loses its effect in seven days.
- A suggestion needs eight supporting stories over at least 14 days and 80% agreement. Dismiss it for 30 days or
  suppress it until you restore it. A model can supply a subject and depth. Code calculates the score.
- A blind comparison uses two articles in random order. Skip it at any time.
  It has no effect on personal learning. QuickRead keeps ranking snapshots for 90 days.

**English audio** is optional. When enabled, the podcast agent selects up to three stories.
Amazon Polly reads an English script. If the script fails, QuickRead can use verified English
digest text. The existing Amazon Bedrock judge checks the complete script before each
speech task. If safe English text is unavailable, the written digest remains available.
A private media link expires in 15 minutes. Turning audio off retains earlier recordings.

## Quality and privacy

**Improve QuickRead** is a separate choice. See [ADR 0006](docs/adr/0006-product-improvement.md).
Only eligible structured ratings, comparison answers and calibration counts can contribute to
shared evaluation. Reports require at least three contributing readers. Withdrawal removes access
to identifiable contributions. It keeps personal learning and previously published group statistics.
The daily judge checks eligible summaries against the public articles. Its agreement measure
compares ratings with judgments of public story content. A small sample may have no score.

The quality ledger stores operational counts, failure codes, eligible group scores and synthetic evaluations.
CloudWatch reports aggregate health and costs to the owner. Keep production prompt and response logging off.
See the [telemetry contract](specs/006-observability-evals/contracts/telemetry.md).

Eval gate and red team (spec: [`specs/014-eval-gate-redteam`](specs/014-eval-gate-redteam/spec.md)): every pull request
that can change the AI deploys its own copy of the agents to AWS (runtime, guardrail, catalogue table, story memory,
spec: [`specs/017-pr-agent-stacks`](specs/017-pr-agent-stacks/spec.md)), runs the golden set against that deployed
agent as production would call it, then destroys the stack whatever the result. The run includes prompt-injection attacks
([`evals/golden/redteam.jsonl`](evals/golden/redteam.jsonl)) aimed at the digest, the podcast, the topic chat and the
story memory. A score that drops below the committed [`evals/baseline.json`](evals/baseline.json) (beyond one case of
noise) blocks the merge. The gate reports each successful attack for investigation. The attack count is informational. Each run reports its tokens and estimated cost and is kept in
the quality ledger (`golden_pr`, `redteam`) for the QA dashboard.

QA dashboard (spec: [`specs/016-qa-dashboard`](specs/016-qa-dashboard/spec.md)): a separate, password-protected app at
`https://quickread-qa.<domain>` with its own stack ([`infra/qa/`](infra/qa/)). It charts every golden eval metric over time
per commit and model, and the daily production measures (live judge, judge agreement, first-try pass rates),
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
| `make feedback-drafts` | Public stories with matching votes from three or more consenting readers as draft ranking cases in `build/feedback-drafts.jsonl`, to review and add to the golden set. Needs AWS credentials. |
| `uv run python scripts/ledger_backfill.py` | Copies aggregate CloudWatch metric history and failure codes to the ledger. A repeat run replaces the previous backfill. Needs AWS credentials. |
| `make build` | Builds `build/quickread.zip` (Lambdas, with the web UI), `build/agent.zip` (AgentCore Runtime, plus ADOT), and the QA dashboard's `build/qa.zip` and `build/qa-src.zip`. |
| `uv run python evals/live.py --only ranking,summaries` | Live evals of only some sections (chats, ranking, summaries, podcasts, dedup, recall, guardrail). |
| `cd web && npm run dev` | The web UI on localhost (API calls need a deployed backend; tests mock them). `npm run dev:qa` for the QA dashboard. |

Deploying: see [`infra/README.md`](infra/README.md).
