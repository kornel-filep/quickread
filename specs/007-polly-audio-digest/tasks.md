# Tasks: Audio digest read aloud by Amazon Polly

- [x] T001 `quickread/audio.py`: `script()`, `synthesize()` (start task, bounded wait), `url()` (FR-001, FR-002, FR-007)
- [x] T002 [P] `tests/test_audio.py`: script content and order, wait on completed / failed / timeout
- [x] T003 `quickread/daily.py`: synthesize after validation, never block the email, `AudioFailed` metric (FR-003, FR-006)
- [x] T004 `quickread/digest.py` `render()`: Listen link or "audio unavailable" line (FR-004)
- [x] T005 [P] `tests/test_daily.py`, `tests/test_digest.py`: audio ready, audio failed, no picks, link in HTML and text
- [x] T006 `quickread/web.py`: `audio_url` on returned digests, CSP `media-src` for the bucket host (FR-005)
- [x] T007 [P] `tests/test_web.py`: audio_url present / absent, CSP
- [x] T008 `web/src/api.ts`, `web/src/pages/Digest.tsx`: audio player; `Digest.test.tsx`
- [x] T009 `infra/main.tf`: audio bucket (private, SSE, public access blocked), IAM for daily (Polly, PutObject; the web URL lookup comes from specs/007-digest-feedback) and web (GetObject), env `AUDIO_BUCKET`; `.checkov.yaml` reasons; tofu test (FR-002)
- [x] T010 `infra/observability.tf` dashboard + `contracts/telemetry.md`: `AudioFailed`
- [x] T011 README status line; `make check` (SC-001)
- [ ] T012 Deploy and live check of the email link and player (SC-002), or list as unverified

## Convergence (2026-11-26)

Converged for the code: FR-001 to FR-007 are built and tested (`tests/test_audio.py`, `test_daily.py`,
`test_digest.py`, `test_web.py`, `Digest.test.tsx`, tofu plan test). Also needed and done: the CI deploy role
(`infra/ci/main.tf`) may manage `quickread-audio-*` buckets; it must be re-applied before this merges.
T012 (live check) runs after deploy.
