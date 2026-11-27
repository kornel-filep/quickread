# Bug Fix: podcast topic error now names the clash and the free topics

- **Slug**: podcast-topic-repeat
- **Fixed**: 2026-11-27
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

When the segments repeat a topic on a day with enough topics, the error now says which segments share which topic
and lists every unused topic with up to two of its story URLs. The podcast agent's brief sends the stories grouped by
topic, so one story per topic is the obvious pick.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `quickread/podcast.py` | modified | `validate()` keeps topic → segment indexes; the topic error reads "the segments must cover 3 different topics: segments 0 and 1 are all 'GTA'; replace one with a story from an unused topic: 'Formula 1' (url), …" |
| `quickread/agents.py` | modified | podcast brief: `stories_by_topic` instead of a flat `stories` list; prompt says the stories come grouped by topic |
| `evals/golden/podcasts.jsonl` | added case | pod-023: one topic with 4 of 7 stories (the 2026-11-27 mix) |
| `tests/test_evals.py` | modified | the fake model reads the grouped brief |

## Tests Added or Updated

- `tests/test_podcast.py::test_topic_error_names_the_clash_and_the_unused_topics`: fails on the old message (no
  segment numbers, no unused topic), passes now.
- Existing rejection test still matches "must cover 2 different topics".
- Offline evals pass with pod-023 (golden integrity checks its good picks); its pick quality is scored live.

## Deviations from Assessment

- None. The quality ledger (`specs/010-quality-ledger`) ships in the same PR so the attempts before and after this
  fix are recorded.
