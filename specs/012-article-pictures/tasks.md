# Tasks: Article pictures on the digest page

- [x] T001 `quickread/images.py`: `from_entry`, `og_image`, `sniff`, `attach` (FR-001, FR-003, FR-004, FR-008)
- [x] T002 `quickread/collect.py`: candidate `image` + per-feed logo filter (FR-001, FR-002)
- [x] T003 `quickread/daily.py`: call `images.attach` after the digest is final; `ImagesStored` metric (FR-008)
- [x] T004 `quickread/web.py` + `quickread/audio.py`: presigned picture URLs, CSP `img-src` (FR-006)
- [x] T005 `infra/main.tf`: daily PutObject and web GetObject on `images/*`; plan test asserts them (FR-004, FR-006)
- [x] T006 `web/src`: `Item.image`, banner/thumbnail in `ItemCard`, hide on error (FR-007)
- [x] T007 Tests: `tests/test_images.py`, collect, daily, web, `Digest.test.tsx`
- [x] T008 `make check`; screenshots light/dark/phone; `/ponytail-review`

## Converge (2026-11-27)

Converged: FR-001..FR-009 are implemented and tested (`tests/test_images.py`, `test_collect`-level feed parsing in
`test_images.py`, `test_daily.py`, `test_web.py`, `test_agents.py::test_picture_urls_never_reach_the_model`,
`web/src/pages/Digest.test.tsx`). Live behaviour (real feeds, real bucket) is checked after deploy.
