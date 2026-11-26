# Feature Specification: A nicer web view built from shadcn/ui and ui-layouts

**Feature Branch**: `claude/project-thread-yz5fhn` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel: "Okay. Lets improve the web UI next. Use Shadcn. With ui-layouts. https://www.ui-layouts.com/"
Coordinator brief: keep it serverless and cheap, keep the password protection and the existing capabilities working,
add UI tests, keep `make check` passing.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Read today's digest comfortably (Priority: P1)

Kornel signs in on a phone or laptop and lands on the latest digest: an intro and one card per item with the title
(linking to the article), source, topic, summary and why it was picked. Earlier digests are one tap away.

**Why this priority**: reading the digest is what the web view is for.

**Independent Test**: with stored digests, sign in, see the latest digest as cards, open an earlier day, open the
article link.

**Acceptance Scenarios**:

1. **Given** a stored digest for today, **When** Kornel signs in, **Then** today's intro and items are shown as cards.
2. **Given** several stored digests, **When** Kornel picks an earlier day, **Then** that day's digest is shown and the
   address bar holds `/digest/YYYY-MM-DD`, which also works when opened directly or bookmarked.
3. **Given** no digests, **When** Kornel signs in, **Then** a friendly empty state says the first one arrives tomorrow
   morning and points to the topics chat.

---

### User Story 2 - Talk to the topics assistant (Priority: P1)

Kornel types a request ("more on Rust, no more crypto") and sees the conversation as chat bubbles, with a visible
"thinking" state while the agent works, without leaving the page.

**Why this priority**: topics are only changed by chatting (constitution product constraint).

**Independent Test**: send a message, see it as a bubble, see a loading state, then the reply bubble.

**Acceptance Scenarios**:

1. **Given** a signed-in session, **When** Kornel sends a 1 to 2000 character message, **Then** it appears in the
   thread, a loading state shows, and the agent's reply appears below it.
2. **Given** the agent is down, **When** Kornel sends a message, **Then** a short error reply is shown and the typed
   message is not lost.
3. **Given** an empty or over-long message, **When** Kornel tries to send it, **Then** it is not sent.

---

### User Story 3 - See topics and recent changes (Priority: P2)

Kornel opens Topics and sees the catalogue grouped by category (interests with their weight and keywords, and
"not interested" entries marked as such) and the last 20 changes, with undone changes marked.

**Independent Test**: with stored topics and history, open Topics and check grouping, labels and the change list.

**Acceptance Scenarios**:

1. **Given** topics in two categories, **When** Kornel opens Topics, **Then** both categories are listed with their
   topics, and each topic shows kind or weight and its keywords.
2. **Given** a chat that changed a topic, **When** the reply arrives, **Then** Topics shows the change without a manual
   reload.

---

### User Story 4 - Stay private (Priority: P1)

Only someone with the password sees any digest, topic or chat. Sign-in uses a password field with show/hide.

**Acceptance Scenarios**:

1. **Given** no session, **When** anyone requests digest, topic or chat data, **Then** it is refused and the sign-in
   screen is shown.
2. **Given** a wrong password, **When** Kornel signs in, **Then** an error shows and no session is created.
3. **Given** a session, **When** Kornel signs out, **Then** the session cookie is cleared and data is refused again.

### Edge Cases

- Stored and model-written text (titles, summaries, replies, topic names) is shown as text, never as markup.
- An expired or tampered session mid-use sends Kornel back to sign-in instead of showing a broken page.
- A digest day that does not exist shows "No digest for that day."
- Article links open the article; links that are not http(s) are not made clickable.
- Long replies and long topic lists stay readable on a 375 px wide screen with no sideways scrolling.

## Requirements *(mandatory)*

- **FR-001**: The web view MUST be rebuilt with shadcn/ui components and at least the ui-layouts components that fit
  (password input with show/hide, animated tabs for navigation), installed through their shadcn registries so more can
  be added the same way.
- **FR-002**: Sign-in MUST keep the existing password check, signed session cookie (7 days, `Secure`, `HttpOnly`,
  `SameSite=Strict`) and sign-out; every data request without a valid session MUST be refused.
- **FR-003**: The view MUST show the latest digest, links to the last 30 digests, any single digest by day, the topic
  catalogue grouped by category, the last 20 topic changes, and the topics chat (1 to 2000 characters, same agent
  session per browser session).
- **FR-004**: The URLs `/`, `/digest/YYYY-MM-DD`, `/topics` and `/login` MUST keep working when opened directly.
- **FR-005**: All stored or model-written text MUST be rendered as text; responses MUST keep `no-store` for data and a
  strict Content-Security-Policy (no third-party scripts, styles or fonts; no framing).
- **FR-006**: The layout MUST work from 375 px phone width up to desktop, in light and dark system themes.
- **FR-007**: The UI MUST have automated tests for sign-in, digest display, day switching, topics display, chat
  (success, failure, validation) and text escaping, run by `make check`.
- **FR-008**: Hosting MUST stay serverless with no new always-on cost.

## Success Criteria *(mandatory)*

- **SC-001**: Kornel can go from opening the link to reading the latest digest in under 10 seconds on a phone.
- **SC-002**: Every capability of the old web view (sign in/out, latest and past digests, topics, history, chat) is
  available in the new one.
- **SC-003**: `make check` passes, including the new UI tests.
- **SC-004**: Monthly hosting cost of the web view does not grow measurably (no new always-on resources).

## Assumptions

- "Existing APIs" means the web view's capabilities and URLs; the HTML form endpoints become JSON endpoints behind
  the same session, since the new UI calls them from the browser. Nothing else (email, agents) calls them.
- ui-layouts components come from its shadcn registry (`https://www.ui-layouts.com/r/<name>.json`); its site shows
  copy-paste install, the registry files exist in its MIT-licensed repository.
- Topics stay read-only in the UI (changes go through the chat), per the constitution.
- The chat thread lives in the browser tab; it is not persisted server side (the agent keeps its own session memory).
