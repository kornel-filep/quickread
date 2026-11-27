# Feature Specification: Article pictures on the digest page

**Feature Branch**: `claude/project-thread-pqbszz` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel: "Do these data sources for news provide any headline pictures or anything like that? I find the
page pretty stale, I think we could improve it with some visuals/pictures if they are present." Then, on the
proposal: "Copy into S3, serve from site".

**Today**: digest cards are text only. A live probe of the 24 configured feeds (2026-11-27, see research.md) found
that 18 feeds carry a picture for almost every story, and the article page's preview image (`og:image`) covers most
of the rest.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See a picture with each story (Priority: P1)

Kornel opens the digest page and sees the story's headline picture next to it: a wide banner on the first story,
a thumbnail on the others. Stories without a picture look as they do today.

**Why this priority**: it is the request.

**Independent Test**: run the daily job against feeds with images; the digest page shows a picture on stories
that had one and none on stories that did not, in light and dark mode, on desktop and phone.

**Acceptance Scenarios**:

1. **Given** a picked story whose feed entry has a picture, **When** the digest is built, **Then** the page shows
   that picture with the story.
2. **Given** a picked story with no feed picture but a preview image on its article page, **When** the digest is
   built, **Then** the page shows the preview image.
3. **Given** a story with neither, or whose picture cannot be downloaded or is not an image, **When** the page is
   shown, **Then** the card has no picture and no broken-image icon.
4. **Given** an older digest, **When** Kornel opens it, **Then** its pictures still show (they do not depend on the
   publisher keeping them online).

### User Story 2 - Pictures never contact publishers from the browser (Priority: P1)

Browsing the digest loads pictures only from QuickRead's own storage, never from publisher or CDN servers.

**Why this priority**: Kornel chose this over hotlinking for privacy and stability.

**Independent Test**: open the digest page with the browser's network panel: picture requests go only to
QuickRead's storage; the page's security policy still blocks images from any other origin.

### Edge Cases

- A feed puts the same picture on every item (a site logo): it is ignored for that feed.
- Picture URLs in feed HTML are HTML-escaped (`&amp;`): they are unescaped before use.
- A picture larger than the existing 2 MB fetch cap, or a non-raster file (SVG, HTML): skipped.
- Picture URLs pointing at private or internal addresses: refused (same check as article fetches).
- Picture work is slow: it stops after a fixed time budget so the digest and audio are not delayed much.
- Picture storage or download fails entirely: the digest and email still go out, without pictures.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Collection MUST record one picture URL per candidate when the feed entry has one, preferring
  `media:content`, then `media:thumbnail`, then an image enclosure, then the first `<img>` in the entry HTML.
- **FR-002**: A picture URL that appears on two or more entries of the same feed MUST be ignored for that feed.
- **FR-003**: For a picked story without a feed picture, the daily run MUST try the article page's `og:image`
  (or `twitter:image`).
- **FR-004**: The daily run MUST download each picked story's picture with the existing public-address check,
  timeout and size cap, accept only JPEG, PNG, GIF or WebP by content (magic bytes), and store it in QuickRead's
  private S3 bucket.
- **FR-005**: Picture URLs and picture bytes MUST NOT be sent to the model; titles and links keep coming from the
  candidate, never from the model.
- **FR-006**: The web view MUST serve stored pictures through short-lived signed URLs from QuickRead's bucket and
  allow only that origin in the page's `img-src` policy.
- **FR-007**: The digest page MUST show the first story's picture as a banner and the others as thumbnails, with
  no picture when none was stored or the picture fails to load. Pictures are decorative (empty alt text) and
  lazy-loaded.
- **FR-008**: Picture failures MUST NOT fail the run, the digest, the audio or the email.
- **FR-009**: The email is unchanged.

### Key Entities

- **Candidate.image**: remote picture URL from the feed (or none). Kept out of the model's brief.
- **Digest item.image**: S3 key of the stored picture (or absent). The web API turns it into a signed URL.

## Success Criteria *(mandatory)*

- **SC-001**: On a normal day, at least 3 of 4 digest stories show a picture (feeds probe: 18/24 feeds at ~100%).
- **SC-002**: The digest page makes no picture requests to any origin other than QuickRead's bucket.
- **SC-003**: Picture work starts no new fetch after 20 seconds, so it adds at most about 40 seconds to the daily run (one page and one picture fetch may still be in flight).

## Assumptions

- Thumbnails use the publisher's own picture size; no resizing (a 1-2 MB picture per story is fine for one user).
- Pictures are kept as long as digests, like the audio files.
- The rating page and the email get no pictures in this change.
