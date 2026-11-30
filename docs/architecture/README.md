# QuickRead architecture (C4)

[C4 model](https://c4model.com/) diagrams of QuickRead **as deployed on 29 November 2026**. They were drawn from what
the code deploys, not from plans: [`infra/`](../../infra/) (OpenTofu), [`infra/qa/`](../../infra/qa/),
[`infra/ci/`](../../infra/ci/) and [`.github/workflows/check.yml`](../../.github/workflows/check.yml).

| Level | Diagram | Excalidraw source |
|---|---|---|
| C1, system context | [`quickread-c1-context.svg`](quickread-c1-context.svg) | [`quickread-c1-context.excalidraw`](quickread-c1-context.excalidraw) |
| C2, containers | [`quickread-c2-containers.svg`](quickread-c2-containers.svg) | [`quickread-c2-containers.excalidraw`](quickread-c2-containers.excalidraw) |

![C1 system context](quickread-c1-context.svg)

![C2 containers](quickread-c2-containers.svg)

## Editing

Open the `.excalidraw` file at [excalidraw.com](https://excalidraw.com) (menu, Open) or with the Excalidraw extension for
VS Code, then export the SVG again with the same name. Each box, its icons and its text are one group, and arrows are
bound to their boxes, so moving a box keeps the picture together.

Keep the diagrams true to the deployed system: when a change adds, removes or rewires an AWS resource, update C2 in the same
pull request.

## Notation

- Dark blue: the owner (the only user). Blue: the system in scope (C1) or one of its containers (C2).
- Orange: an AWS managed service QuickRead calls but does not run as its own container (Bedrock, Polly, SES).
- Grey: an external system. Dashed box or arrow: optional (the Anthropic API is used only with a `claude-` model id).
- Arrows point in the direction of the request.
- C2 leaves out a few arrows to stay readable: every Lambda, the eval runner and CI also write to the quality ledger, and
  the web app, daily run, agents and QA dashboard read their keys from Secrets Manager. The daily run also calls Bedrock
  for Titan embeddings, and QA eval runs can test Claude through the Anthropic API.

AWS service icons are from the official [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/) set
(release 01/30/2026), used as AWS allows for architecture diagrams.
