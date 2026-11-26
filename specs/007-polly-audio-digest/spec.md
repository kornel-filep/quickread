# Feature Specification: Audio digest read aloud by Amazon Polly

**Feature Branch**: `claude/project-thread-yno8kj` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel picked feature 7 from the AWS Meetup showcase list: "Audio digest. Amazon Polly reads the
morning summary as a podcast you can listen to on the commute." Coordinator note: the audio file is stored in
S3, linked from the email and playable in the web UI. English only.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Listen to today's digest from the email (Priority: P1)

Each morning's digest email has a "Listen" link. Kornel taps it on his phone, signs in if needed, and the
day's digest page opens with an audio player that reads the intro and every pick aloud.

**Why this priority**: this is the feature: the digest without reading it.

**Independent Test**: run the daily job with a fake speech service; the stored digest names an audio file,
and the email's HTML and text both contain a link to that day's digest page.

**Acceptance Scenarios**:

1. **Given** a digest with picks, **When** the daily run finishes, **Then** an MP3 of the digest is in
   private storage and the email links to `<web view>/digest/<day>`.
2. **Given** the link is opened while signed out, **When** Kornel signs in, **Then** he lands on that day's
   digest with the player.

### User Story 2 - Play any day's audio in the web view (Priority: P1)

The digest page shows an audio player above the picks whenever that day has audio, for the latest digest and
for earlier days.

**Independent Test**: web API returns a playable, short-lived audio address for a day with audio and none for a
day without; the page renders a player only when an address is present.

**Acceptance Scenarios**:

1. **Given** a day with audio, **When** the page loads, **Then** a player is shown and plays the MP3.
2. **Given** an older day without audio (before this feature), **When** the page loads, **Then** no player.

### Edge Cases

- Speech synthesis fails or takes too long: the email still goes out on time, says the audio is unavailable
  today, and a metric records the failure. Audio never blocks or fails the digest.
- No picks today ("Nothing new matched"): no audio, no link.
- Fallback digest (agent unavailable): it is still read aloud; it is the same list Kornel would read.
- Article text is untrusted: it is read as plain text, never interpreted as speech markup.
- The audio file is private: only the signed-in web view hands out a time-limited address to it.

## Requirements *(mandatory)*

- **FR-001**: After a digest with at least one pick is validated (or falls back), the daily run turns it into
  speech: a spoken intro with the date, then each pick as "number, title, source, summary", then a sign-off.
- **FR-002**: The MP3 is written to a private, encrypted bucket that only QuickRead's roles can read or write.
- **FR-003**: The stored digest records the audio file only when synthesis completed.
- **FR-004**: The email (HTML and text) links to the day's digest page when audio exists, and says the audio is
  unavailable when synthesis failed.
- **FR-005**: The web API includes a time-limited audio address (at most 1 hour) in a digest it returns when
  that digest has audio; the page shows an audio player for it.
- **FR-006**: A synthesis failure or timeout is logged and counted (`AudioFailed` metric) and never stops the
  email.
- **FR-007**: Speech is English, from a single voice.

### Key Entities

- **Digest** (existing): gains an optional `audio` attribute, the MP3's storage key.

## Success Criteria *(mandatory)*

- **SC-001**: `make check` passes with tests for the script, the synthesis wait, the daily-run paths (audio
  ready, audio failed, no picks), the email link and the web API audio address.
- **SC-002**: After deploy, the next digest email has a working Listen link and the page plays the audio
  (verified live, or listed as unverified in the PR).
- **SC-003**: Speech cost stays under about $5 a month for a typical digest (≈ 5,000 characters a day).

## Assumptions

- "Linked from the email" means a link to the private web view, not a public file: the digest is personal and
  the web view already guards it with a password. A direct S3 link would need to be public or expire within
  hours (Lambda role credentials), which is worse for an email kept in an inbox.
- Voice: Polly generative engine, US English voice "Ruth" (generative voices are available in eu-central-1;
  $30 per 1M characters). Not configurable: changing it is a one-line code change.
- Audio is kept as long as digests are (no expiry); about 1 GB a year costs cents.
- No alarm for audio failures: the email itself tells Kornel; the metric is on the dashboard.
