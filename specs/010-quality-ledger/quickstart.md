# Quickstart: Quality ledger

1. `make check` (unit tests cover `ledger.py`, the writers and the backfill parser; tofu test covers the bucket).
2. After the deploy: `uv run python scripts/ledger_backfill.py` with AWS credentials (prints records per suite).
3. Athena console → workgroup `quickread` → Saved queries → run `failure-mix`: 2026-11-27 shows `topic_repeat` for
   `podcast_check` (SC-002).
4. The next morning: `by-version` shows today's `podcast_check`, `digest_check`, `run` records with the deployed
   commit; two hours later `live_judge` (SC-001).
