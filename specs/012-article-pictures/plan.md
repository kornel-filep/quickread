# Implementation Plan: Article pictures on the digest page

**Branch**: `claude/project-thread-pqbszz` | **Date**: 2026-11-27 | **Spec**: [spec.md](spec.md)

## Summary

Pick a picture URL per candidate while parsing feeds, fall back to the article's `og:image` for picked stories
without one, download the picked pictures into the existing private audio bucket under `images/<day>/`, and let
the web API hand out 1-hour presigned URLs the digest page shows as a banner (first story) or thumbnails.

## Technical Context

Python 3.13 Lambdas (feedparser, boto3), React + Vite web UI, OpenTofu. No new dependency or service.

## Constitution Check

- I Spec-driven: this spec, plan and tasks.
- II Smallest change: one new module (`quickread/images.py`, ~60 lines), reuses `collect.fetch` (SSRF check,
  timeout, 2 MB cap), the audio bucket and its presigned-URL pattern. No resizing, no new bucket.
- III Serverless: S3 + existing Lambdas.
- IV OpenTofu: two IAM statement edits (daily `s3:PutObject` and web `s3:GetObject` on `images/*`).
- V Safety: picture URLs from feeds are untrusted: http(s) only, public-address check on every hop, size cap,
  magic-byte type check (no SVG), never shown to the model. Failures never stop the digest. Tests for the
  picker, og parser, logo filter, type sniffing, save loop and API signing.
- VI Observability: one EMF metric `ImagesStored` next to the run's other metrics; no alarm (cosmetic). Prompts,
  tools, model and validation are unchanged, so no golden cases change.

## Design

1. `collect.parse_feed`: `image` per item from `images.from_entry(entry)`; then null out URLs used by 2+ entries
   of the feed (logo filter).
2. `images.attach(items, candidates, day)` (20 s budget) in `daily.run` right after the digest is final (agent or
   fallback): for each item, candidate image or `og_image(article html)`; `fetch` → `sniff` → `PutObject`
   `images/<day>/<n>.<ext>` with the sniffed Content-Type; sets `item["image"]` to the key. Stops when the budget
   is spent. Whole call wrapped so any error leaves the digest without pictures.
3. `web.signed(digest)` (was `with_audio`): adds `audio_url` and replaces each item's `image` key with a presigned
   URL (`audio.url` generalised to any key). CSP gets `img-src 'self' <bucket origin>`.
4. `Digest.tsx`: `ItemCard` shows `item.image` as banner (n=1) or thumbnail; hides it on load error.
5. Infra: IAM statements above.

## Complexity Tracking

None.
