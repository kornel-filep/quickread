# Bug Verification: podcast topic error now names the clash and the free topics

- **Slug**: podcast-topic-repeat
- **Verified**: 2026-11-27
- **Verdict**: verified

## Reproduction

`tests/test_podcast.py::test_topic_error_names_the_clash_and_the_unused_topics` replays the 2026-11-27 shape on the test
items: three segments, two from one topic, while another topic is unused.

| Code | Result |
|------|--------|
| `quickread/podcast.py` from `origin/main` (6569015) | 1 failed: the error has no segment numbers and no unused topic |
| this branch | 18 passed |

## Checks

- `make check` passes: unit tests, offline evals ("podcast scripts handled" 1.00, golden integrity with pod-023), tofu.
- The podcast brief sends `stories_by_topic` (`tests/test_evals.py` fake model reads it; the live eval agent run uses it).

## Not verified

- Live behaviour on Nova 2 Lite: `make eval-live` was not run in this session. From the next daily run, the quality
  ledger records every podcast attempt with its codes, so first-try pass rate and `topic_repeat` counts before (the
  backfilled 2026-11-27 failure) and after this fix are queryable in Athena.
