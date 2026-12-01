# Feature Specification: Public talk deck at demo.kfilep.me

**Feature Branch**: `claude/project-thread-0iloj7`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Public audience-only copy of the "Quality Engineering for Vibes" talk deck at https://demo.kfilep.me: no password, no speaker notes or speaker view, previous/next only (arrow keys, swipe, tap zones), fits phones in portrait and landscape and laptops; hosted on the existing kfilep.me domain, managed from this repository and deployed on merge."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Follow the talk on a phone (Priority: P1)

Someone at the meetup (or later) opens https://demo.kfilep.me on their phone and pages through the slides at their own
pace, holding the phone upright or sideways.

**Why this priority**: this is the reason the page exists: the audience gets the slides without asking for a file.

**Independent Test**: open the address on a phone-sized screen in both orientations, swipe and tap through slides.

**Acceptance Scenarios**:

1. **Given** a phone held upright, **When** the page opens, **Then** the first slide is shown whole, centred, with no
   sign-in and no horizontal scrolling, plus a hint that turning the phone gives bigger slides.
2. **Given** any slide, **When** the reader swipes left or taps the right side of the screen, **Then** the next slide
   shows; swiping right or tapping the left side goes back.
3. **Given** the phone turned sideways, **When** the screen rotates, **Then** the slide refits to the new screen.

---

### User Story 2 - Read it on a laptop (Priority: P2)

A reader opens the address in a desktop browser and moves with the arrow keys, Page Up/Down (a clicker) or a click on
either side.

**Independent Test**: open the address in a 1440x900 window and use the keys and clicks.

**Acceptance Scenarios**:

1. **Given** the deck is open, **When** the reader presses → or ←, **Then** it moves one slide forward or back and
   stops at the first and last slide.
2. **Given** a link ending in `#8`, **When** it opens, **Then** slide 8 is shown, so a slide can be shared.

---

### User Story 3 - Nothing private is published (Priority: P1)

The owner publishes the deck knowing the page carries only what the audience saw on screen.

**Independent Test**: search the published page for speaker notes, presenter tools, the AWS account id, email
addresses, passwords, run links or keys.

**Acceptance Scenarios**:

1. **Given** the published page, **When** it is searched, **Then** it contains no speaker notes, no speaker view, no
   timing plan, no black-screen or other presenter controls, and none of the private values above.

### Edge Cases

- First and last slide: going further does nothing (no wrap-around).
- A vertical swipe (scrolling attempt) or a pinch does not change slides.
- Readers who ask for reduced motion get the diagrams without moving dots.
- An unknown path on the site shows the deck rather than an error page.
- Plain http is redirected to https.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The deck MUST be reachable at https://demo.kfilep.me without a password or sign-in.
- **FR-002**: The published page MUST NOT contain speaker notes, the speaker view, the per-slide timing plan or the
  black-screen, full-screen and animation toggles of the presenter version.
- **FR-003**: Navigation MUST be previous/next only: arrow keys and Page Up/Down, horizontal swipe, and tap or click
  zones on the left (back) and right (forward) of the screen. Zones are real buttons with accessible names.
- **FR-004**: Each slide MUST fit whole inside the screen on phones (portrait and landscape) and laptops, keeping its
  16:9 proportions, and refit when the window or orientation changes.
- **FR-005**: The current slide number MUST be shown and kept in the address (`#n`) so a slide link opens that slide.
- **FR-006**: The page MUST be served only over HTTPS with a valid certificate for demo.kfilep.me.
- **FR-007**: The site MUST be defined in the repository's infrastructure code and deployed by the existing deploy on
  merge; changing the deck file and merging updates the live page.
- **FR-008**: The stored files MUST NOT be publicly readable except through the site address.
- **FR-009**: Before publishing, the page MUST be checked for the AWS account id, email addresses, passwords, keys and
  run links, and the build MUST fail if speaker notes or the speaker view remain.

### Key Entities

- **Audience deck**: one self-contained page (slides, pictures and navigation inlined), built from the talk's source
  deck with the presenter parts removed.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a 390x664 phone screen upright, 750x342 sideways and a 1440x900 laptop, every slide fits within the
  screen with no scrolling.
- **SC-002**: A reader moves through all slides using only swipes, only taps or only arrow keys.
- **SC-003**: A search of the live page finds zero speaker notes and zero of the private values in FR-009.
- **SC-004**: The site costs close to nothing while idle (no always-on servers).

## Assumptions

- The owner asked for this public page in words; it is the owner's talk, not a QuickRead feature, so the "single user,
  private" product constraint (about QuickRead's data and features) does not apply to it.
- The deck source and its build tools stay in the owner's talk folder outside this repository; the repository holds the
  built audience page, which is what gets published and reviewed.
- Slides keep their designed layout and scale to fit; they are not reflowed for small screens. Readers can pinch-zoom.
- Commit ids shown in dashboard screenshots are not secret. Screenshots were checked by eye: no account id, email or
  run link appears in them.
