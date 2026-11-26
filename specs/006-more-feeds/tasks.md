# Tasks: More feeds, without one story taking over

- [x] T001 Verify the 25 proposed feeds with the app's fetcher; swap or drop failures (FR-001)
- [x] T002 Feed list in `infra/terraform.tfvars.example` (and local tfvars + `TFVARS` secret, applied)
- [x] T003 Per-topic cap in `quickread/rank.py` (FR-002)
- [x] T004 Test `test_one_topic_cannot_take_every_slot` in `tests/test_rank.py`
- [x] T005 Add 8 interest topics to the live catalogue (FR-003)
- [x] T006 `make check`; local collect + rank preview on live feeds (SC-001)

## Convergence (2026-11-26)

Converged. 24 feeds parse (0 errors). Preview on live feeds before the cap: GTA 19 of 40 slots, no AI or
history. After: GTA 10, Video games 10, AI 10, F1 10, EVs 6, GPUs 5, plus Rust, programming languages,
history. No fantasy-book item in the 3-day window today.
