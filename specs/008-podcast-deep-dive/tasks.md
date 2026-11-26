# Tasks: Deep-dive podcast

- [x] T001 Move `numbers_missing` to `quickread/digest.py`; `evals/golden.py` re-uses it
- [x] T002 `quickread/podcast.py`: `validate()` and `text()` (FR-002); `tests/test_podcast.py`
- [x] T003 `quickread/agents.py`: shared article reader; `run_podcast_agent` with grounding (FR-001, FR-003); tests
- [x] T004 `main.py`: route `agent: podcast`; test
- [x] T005 `quickread/audio.py`: `synthesize(text, day)`, 360 s wait; `quickread/daily.py`: podcast step with budget and fallback, `audio_stories`, `PodcastFallback` (FR-004, FR-005); tests
- [x] T006 Email and web page list the covered stories; tests
- [x] T007 `evals/golden/podcasts.jsonl` (20 cases) + integrity; `evals/data/adversarial_podcasts.json` + offline metric (FR-006)
- [x] T008 `evals/live.py`: podcast run, pick precision, produced, judge faithfulness, injections; bars in `contracts/evals.md`
- [x] T009 Dashboard + `contracts/telemetry.md`: `PodcastFallback`; README
- [x] T010 `make check`; `/ponytail-review`
- [ ] T011 After deploy: one live podcast on the latest digest, and `make eval-live` podcast scores (or unverified)

## Convergence (2026-11-26)

Converged for the code: FR-001 to FR-006 are built and tested (`tests/test_podcast.py`, podcast tests in
`test_agents.py`, `test_daily.py`, `test_digest.py`, `test_evals.py`, `test_main.py`, `Digest.test.tsx`; offline
metric "podcast scripts handled"; golden integrity covers `podcasts.jsonl`). The article reader was also made shared
(`agents.read_text`, `agents.Withheld`) instead of copied. T011 runs with AWS credentials.
