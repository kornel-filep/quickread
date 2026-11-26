# Quickstart: Semantic memory and repeat-story dedup

## Offline (no AWS)

```sh
make check            # includes tests/test_memory.py and golden integrity for dedup.jsonl / recall.jsonl
```

## Live evals (AWS credentials with Bedrock in eu-central-1)

```sh
make eval-live        # adds: dedup accuracy, dedup wrongly dropped, recall expected named, recall unrelated named
```

The dedup section prints each pair's cosine distance next to its label, so `REPEAT_DISTANCE` in
`quickread/memory.py` can be tuned: pick a value below the smallest distance of any `same_story: false` pair.

## After deploy

1. Kornel re-applies `infra/ci` by hand (new deploy-role permissions for `s3vectors` and Titan), then merges.
2. The next daily run fills the memory; the run's log line shows `repeats=` and the dashboard's run widget shows
   `Repeats` and `MemoryErrors`.
3. In the web chat: "What happened with Starship this week?" answers from sent stories with links.
