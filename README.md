# QuickRead

QuickRead is a personal, single-user daily news digest. Every morning it scours the web for the topics I care about, has an AI agent pick and summarize what is actually worth reading, and emails the result to my inbox.

## How it works

- **Ingest:** scheduled jobs pull English-language articles from RSS feeds, news APIs and web search.
- **Pre-rank:** topic keywords score candidates (embeddings later), and hard filters drop anything on my "not interested" list.
- **Digest agent:** an agent running on Amazon Bedrock AgentCore reads the shortlist, browses for context where needed, and writes a concise digest.
- **Deliver:** the digest goes out by email (Amazon SES) every morning.
- **Topics agent:** topics and non-interests are set and edited by chatting with an agent, not through a form-heavy UI. Topic categories and their history are persisted.

## Principles

- Serverless-first on AWS (Lambda, Step Functions, EventBridge Scheduler, DynamoDB, S3, SES, AgentCore). A long-running server only where it clearly makes sense.
- Infrastructure as code with [OpenTofu](https://opentofu.org/).
- English content only.
- Single user, private. Not a public service.

## How changes are made

Every change follows spec-driven development with [Spec Kit](https://github.com/github/spec-kit): specify, plan, tasks, implement, converge (bugs: assess, fix, test). Code follows the [ponytail](https://github.com/DietrichGebert/ponytail) rules: the smallest complete change. The project constitution is in [`.specify/memory/constitution.md`](.specify/memory/constitution.md), and agent rules are in [`CLAUDE.md`](CLAUDE.md).

## Status

MVP built (spec: [`specs/001-mvp-daily-digest`](specs/001-mvp-daily-digest/spec.md)): RSS collection, keyword
pre-ranking with hard non-interest filters, a digest agent and a topics agent on AgentCore Runtime (Amazon Nova 2 Lite on
Amazon Bedrock, via the Converse API), a daily SES email, and a password-protected web view with the topics chat. Deployed to eu-central-1.

The web view (spec: [`specs/004-web-ui-shadcn`](specs/004-web-ui-shadcn/spec.md)) is a React app in [`web/`](web/) built from
[shadcn/ui](https://ui.shadcn.com/) and [ui-layouts](https://www.ui-layouts.com/) components, served with a small JSON API by
the same Lambda Function URL. Add components with `cd web && npx shadcn add <name>` or `npx shadcn add @ui-layouts/<name>`.

## Commands

Prerequisites: [uv](https://docs.astral.sh/uv/), [Node](https://nodejs.org/) 22+ (web UI) and, for infrastructure checks, [OpenTofu](https://opentofu.org/).

| Command | What it does |
|---|---|
| `make check` | Unit tests, offline evals (selection quality, topic-change scenarios, adversarial agent output), web UI tests and build, and OpenTofu fmt/validate/test. No AWS needed. |
| `make eval-live` | Both agents against the real model on Bedrock, scored against the same kind of bars. Needs AWS credentials. |
| `make build` | Builds `build/quickread.zip` (with the web UI) for the Lambdas and the AgentCore Runtime. |
| `cd web && npm run dev` | The web UI on localhost (API calls need a deployed backend; tests mock them). |

Deploying: see [`infra/README.md`](infra/README.md).
