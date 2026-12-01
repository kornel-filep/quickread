# Research: Public talk deck at demo.kfilep.me

## R1 Hosting

- Decision: private S3 bucket + CloudFront with Origin Access Control (sigv4), `default_root_object = index.html`,
  403/404 from S3 mapped to `/index.html` with 200 (unknown paths show the deck), managed CachingOptimized cache policy
  and SecurityHeadersPolicy, ACM certificate in us-east-1 validated by DNS, A/AAAA aliases.
- Rationale: same pattern as quickread.kfilep.me (`infra/domain.tf`), but with an S3 origin; OAC keeps the bucket
  non-public (FR-008). Cost is a few cents a month.
- Alternatives: S3 static website hosting (needs a public bucket, no HTTPS on the bucket endpoint); Amplify Hosting
  (another service and build pipeline for one file); a separate stack (would need its own apply step in CI).

## R2 Where the page comes from

- Decision: commit the built page as `demo/index.html`; tofu uploads it (`aws_s3_object` with `source_hash`), and a
  CloudFront invalidation is not needed because the cache policy honours the object's `Cache-Control: max-age=300`.
- Rationale: what is public is reviewed in the PR diff and redeployed on merge; no extra deploy script.
- Alternatives: `aws s3 cp` by hand (not reproducible, Principle IV); building in CI (the deck source is not in this repo).

## R3 Audience page

- Decision: `tools/audience.py` in the talk folder post-processes the built deck: removes every `<aside class="notes">`,
  HTML comments, `data-min` timing, the black-screen element, and replaces the presenter script with a previous/next
  script (keys, swipe, two full-height buttons as tap zones, slide counter, `#n` links, portrait hint). It asserts no
  notes or speaker view remain. `body{position:fixed}` stops mobile browsers from widening the layout viewport to the
  1920px slide canvas, so the fit-to-screen scale uses the real screen size.
- Alternatives: reflowing slides for phones (the slides are absolutely positioned 1920x1080 designs; a reflow is a
  redesign). Pinch-zoom stays available for detail.

## R4 Private data scan

- Searched the notes-free page for 12-digit numbers, email addresses, URLs, "password/secret/token", run ids, UUIDs,
  access keys and ARNs, and looked at all five screenshots. Found nothing private: the only hits are slide text about
  never logging passwords and secrets, and a short commit id in the QA dashboard screenshots (not secret).
