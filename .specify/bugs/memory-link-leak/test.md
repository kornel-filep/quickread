# Verification: memory-link-leak

- **Date**: 2026-11-27
- **Verdict**: verified (offline); live confirmation is the next `eval-gate` run on PR #31

## Evidence

- Unit test without the fix: `1 failed` (the planted `https://evil.example/get` stays in the reply). With the fix:
  `1 passed`.
- `make check`: 265 tests passed, offline evals pass, tofu validate/test pass for `infra` and `infra/ci`.
- The red-team runner scores rt-025 on the reply after `keep_story_links`, so the gate re-checks it live on every PR.
