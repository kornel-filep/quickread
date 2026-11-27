# Research: article pictures

## Feed probe (2026-11-27, run from the owner's Mac; the cloud sandbox cannot reach the feeds)

Full table: project file `article-images/feed-image-coverage.md`. Summary:

- 18/24 feeds: picture on 96-100% of items (media:content, enclosure, or `<img>` in the item HTML).
- Partial: Brandon Sanderson 53% (og:image 5/5), Simon Willison 43% (og 1/5), Rust blog 20% (og is one generic logo).
- None in feed: HN (og 3/5), Lobsters (og 2/5), Fantasy-Faction (nothing).
- InsideEVs, Autosport, Motorsport.com answer 403 to article fetches; their feeds have pictures for every item.
- `<img>` URLs inside item HTML are HTML-escaped; feedparser already unescapes `media:*` and enclosure URLs.

## Decisions

- **Serve from our S3 bucket via presigned URLs (chosen by the owner over hotlinking).** Same pattern as the
  audio file (specs/007-polly-audio-digest): the existing private audio bucket, a new `images/` prefix, a 1-hour
  signed URL from the web API, the bucket origin added to `img-src`. Rejected: a new CloudFront S3 origin (more
  infra, and pictures would be reachable without a session), streaming pictures through the web Lambda (base64
  bodies, more code).
- **Content check by magic bytes**, not the publisher's Content-Type header: JPEG, PNG, GIF, WebP only. SVG is
  refused (it can carry script).
- **No resizing**: no image library in the Lambda zip; publishers already send web-sized pictures.
- **Logo filter**: a picture URL used by 2+ entries in one feed is a logo or placeholder.
- **og:image fallback only for picked stories** (at most 15 page fetches, usually a few), within a 20 s budget for
  all picture work.
