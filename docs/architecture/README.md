# QuickRead architecture (C4)

[C4 model](https://c4model.com/) diagrams of QuickRead **as deployed on 30 November 2026**. They were drawn from what
the code deploys, not from plans: [`infra/`](../../infra/) (OpenTofu), [`infra/qa/`](../../infra/qa/),
[`infra/pr/`](../../infra/pr/), [`infra/ci/`](../../infra/ci/) and [`.github/workflows/`](../../.github/workflows/).
They are sized to be read on a projector: large text, few arrows, high contrast.

| Level | Diagram | Excalidraw source |
|---|---|---|
| C1, system context | [`quickread-c1-context.svg`](quickread-c1-context.svg) | [`quickread-c1-context.excalidraw`](quickread-c1-context.excalidraw) |
| C2, containers: the product | [`quickread-c2-product.svg`](quickread-c2-product.svg) | [`quickread-c2-containers.excalidraw`](quickread-c2-containers.excalidraw), top half |
| C2, containers: the quality system | [`quickread-c2-quality.svg`](quickread-c2-quality.svg) | [`quickread-c2-containers.excalidraw`](quickread-c2-containers.excalidraw), bottom half |

![C1 system context](quickread-c1-context.svg)

![C2 containers: the product](quickread-c2-product.svg)

![C2 containers: the quality system](quickread-c2-quality.svg)

## Editing

Open the `.excalidraw` file at [excalidraw.com](https://excalidraw.com) (menu, Open) or with the Excalidraw extension for
VS Code, then export the SVG again with the same name. Each box, its icons and its text are one group, and arrows are
bound to their boxes, so moving a box keeps the picture together.

Keep the diagrams true to the deployed system: when a change adds, removes or rewires an AWS resource, update C2 in the same
pull request.

## Notation

- Dark maroon: the owner (the only user). In C1, the large maroon box is the system in scope.
- Cream: a QuickRead container. Red: a container with AI inside (the agents, the live judge).
- White with an orange border: an AWS managed service QuickRead calls but does not run as its own container (Bedrock, Polly, SES).
- Outline only: an external system. Dashed outline: optional (the Anthropic API is used only with a `claude-` model id) or,
  in the quality diagram, the whole product drawn as one box. Red dashed: exists only while a pull request is tested (the PR
  agent stack).
- Arrows point in the direction of the request.
- "App data" is two containers drawn as one: the DynamoDB table (topics, digests, ratings) and the media bucket in S3
  (podcast MP3s, article pictures).
- Left out to stay readable: Secrets Manager (passwords, cookie keys and the Anthropic key, read by the web app, daily run,
  agents and QA dashboard), Route 53 and ACM behind both CloudFront distributions, the daily run's Titan embedding calls,
  the agents' topic-catalogue reads, Polly writing each MP3 straight into the media bucket, the QA bucket (run reports and
  prompt versions), AWS Budgets, and the eval gate's results in the quality ledger (`golden_pr`, `redteam`).

AWS service icons are from the official [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/) set
(release 01/30/2026), used as AWS allows for architecture diagrams.
