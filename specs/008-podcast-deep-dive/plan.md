# Implementation Plan: Deep-dive podcast

**Branch**: `claude/project-thread-yno8kj` | **Date**: 2026-11-26 | **Spec**: [spec.md](spec.md)

## Summary

`quickread/podcast.py` validates a podcast script and turns it into spoken text. `agents.run_podcast_agent` is a
third agent in the same Converse tool loop (`read_article`, `submit_podcast`), sharing the digest agent's article
reader (fetch, 8,000-character cut, guardrail screening) and grounding check. `main.py` routes `agent: podcast`.
`daily.py` calls it through the runtime after the digest is final, re-validates the answer, and passes the text to
`audio.synthesize`; on any failure it reads the digest as before. Evals: `evals/golden/podcasts.jsonl` (20 cases built
from the summary cases' articles, with labelled good picks), offline integrity + adversarial validation, live pick
precision and judge faithfulness.

## Technical Context

- **Time budget** (daily Lambda timeout 900 s): podcast step only if the run is under 240 s old; runtime call read
  timeout 240 s; Polly wait raised to 360 s for ~9,000 characters (3,000 took 46 s live). Worst case ≈ 840 s.
- **Re-validation in the Lambda**: the Lambda has no article texts, so it re-checks structure, links, lengths and
  non-interests (`sources=None` skips the number check, which the runtime already ran with the texts).
- **Faithfulness**: deterministic number check (`digest.numbers_missing`, moved from evals so production can use it),
  guardrail grounding per segment when on, and the live judge.
- **Eval articles**: the live runner serves each golden story's excerpt as its "full article" by swapping
  `collect.fetch`, so the run is offline apart from Bedrock.

## Constitution Check

- I: this spec, plan and tasks in the PR. II: one module and one agent function; reuses the loop, reader, grounding
  and the summary judge; no new dependency or config. III: no new resources. IV: only the dashboard metric changes.
- V: untrusted article text is wrapped and screened as for the digest; validation at the model-output boundary in
  the runtime and again in the Lambda; tests for every new branch.
- VI: the agent runs through `agents.run` (`invoke_agent podcast` and `execute_tool` spans); `PodcastFallback` EMF
  metric on the run line and dashboard; golden cases and bars added (this is an AI behaviour change).

## Project Structure

`quickread/podcast.py` (new), `quickread/agents.py`, `quickread/digest.py`, `quickread/audio.py`,
`quickread/daily.py`, `main.py`, `web/src/api.ts`, `web/src/pages/Digest.tsx`, `infra/observability.tf`,
`evals/golden/podcasts.jsonl`, `evals/data/adversarial_podcasts.json`, `evals/golden.py`, `evals/offline.py`,
`evals/live.py`, `specs/006-observability-evals/contracts/{evals,telemetry}.md`, tests.

## Complexity Tracking

| Addition | Why | Simpler option rejected |
|---|---|---|
| A third agent | the deep dive needs to choose stories and read full articles | a fixed "top 3 items" read aloud cannot go deeper than the email |
