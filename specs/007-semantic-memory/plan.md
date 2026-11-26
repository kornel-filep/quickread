# Implementation Plan: Semantic memory and repeat-story dedup

**Branch**: `claude/project-thread-qy3yc8` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/007-semantic-memory/spec.md`

## Summary

Every story in a sent digest is embedded with Amazon Titan Text Embeddings V2 (Bedrock) and written to an Amazon S3
Vectors index together with its title, link, source, summary and send time. The daily run embeds its ranked
shortlist, asks the index for the nearest story sent in the last 30 days, and drops a candidate whose cosine
distance is under a tuned threshold. The topics agent (the web chat) gains one tool, `search_news`, that embeds the
reader's question and returns the nearest stories from the asked period as untrusted content to answer from. One new
module (`quickread/memory.py`), two OpenTofu resources, two EMF metrics and one alarm, and golden dedup pairs and
recall questions scored live.

## Technical Context

**Language/Version**: Python 3.13 (Lambda and AgentCore Runtime), OpenTofu 1.12

**Primary Dependencies**: boto3 (already a dependency; `s3vectors` and `bedrock-runtime` clients). No new packages.

**Storage**: new S3 Vectors bucket `quickread-memory` with index `stories` (1024 dimensions, float32, cosine). The
DynamoDB table is unchanged.

**Testing**: pytest with fakes for the two boto3 clients (deterministic bag-of-words embedding, in-memory index);
offline golden integrity; live dedup and recall evals against Bedrock (`make eval-live`).

**Target Platform**: AWS eu-central-1 (S3 Vectors and Titan Text Embeddings V2 are both offered there).

**Project Type**: serverless web service + scheduled job (existing layout).

**Performance Goals**: at most +30 s per daily run for 40 candidates (SC-003): 40 x (one embed + one query) run
sequentially at roughly 0.2-0.4 s each.

**Constraints**: memory failures never fail a run (FR-003); at most 3 memory errors per run before the rest is
skipped; telemetry must not fail a run; no new dependency.

**Scale/Scope**: about 15 stories a day, about 1,400 vectors at the 90-day horizon.

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Spec-driven | spec, plan, tasks in `specs/007-semantic-memory`, committed with the code | pass |
| II. Smallest change | one module, no new dependency, no wrapper class; reuses `agents.run`, `obs.emf`, the topics agent; S3 Vectors queried directly instead of a Knowledge Base | pass |
| III. Serverless-first | S3 Vectors and Bedrock are pay-per-use with no idle cost; no server, no OpenSearch cluster | pass |
| IV. OpenTofu | vector bucket and index in `infra/main.tf`; deploy-role permissions in `infra/ci/main.tf` (applied by hand) | pass |
| V. Safety and tests | stored stories come from validated digests; search output is wrapped as untrusted; query and period validated in the tool; least-privilege IAM on the one index ARN and the one embedding model; a memory outage keeps the email; unit tests for dedup, remember, search and the tool | pass |
| VI. Observable and evaluated | ADOT traces the new boto3 calls (no manual spans); `Repeats` and `MemoryErrors` EMF metrics on the dashboard plus a `quickread-memory-errors` alarm; golden dedup pairs and recall questions with live bars | pass |

Post-design re-check: still passes; no complexity entries needed.

## Project Structure

### Documentation (this feature)

```text
specs/007-semantic-memory/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/memory.md
├── checklists/requirements.md
└── tasks.md
```

### Source Code (repository root)

```text
quickread/memory.py          # new: embed, nearest, drop_repeats, remember, search
quickread/daily.py           # drop repeats after ranking, remember after sending, two new metrics
quickread/agents.py          # topics agent: search_news tool + prompt lines
infra/main.tf                # vector bucket + index, env vars, IAM for daily Lambda and runtime
infra/observability.tf       # dashboard metrics, memory-errors alarm
infra/ci/main.tf             # deploy role: s3vectors on quickread-memory, Titan for live evals
infra/tests/plan.tftest.hcl  # index shape and alarm count
evals/golden/dedup.jsonl     # new: >= 20 labelled pairs
evals/golden/recall.jsonl    # new: >= 5 recall questions
evals/golden.py, evals/live.py, evals/offline.py (via golden.integrity)
tests/conftest.py, tests/test_memory.py, tests/test_daily.py, tests/test_agents.py, tests/test_evals.py
specs/006-observability-evals/contracts/{telemetry,evals}.md  # the living metric and bar lists
```

**Structure Decision**: existing single-package layout; one new module next to the others.
