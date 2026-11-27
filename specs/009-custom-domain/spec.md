# Feature Specification: QuickRead on its own domain

**Feature Branch**: `claude/project-thread-6dx16z` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel: "Also I think I have an URL purchased on Route53. Can you check whats up with it? Could we put
the app behind that URL?" Then, on the proposal to serve the web view at `quickread.kfilep.me` and send the digest
from `quickread@kfilep.me`: "Thats a good one. Go ahead. Do it."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Open QuickRead at a memorable address (Priority: P1)

Kornel opens `https://quickread.kfilep.me` in a browser, signs in with the existing password and uses the web
view (digests, topics chat, ratings, audio) exactly as on the old long address.

**Why this priority**: it is what Kornel asked for; the old address is an unreadable generated host name.

**Independent Test**: open the new address, sign in, list digests, send a chat message, rate an item.

**Acceptance Scenarios**:

1. **Given** the new address, **When** Kornel opens it, **Then** the page loads over HTTPS with a valid
   certificate and no browser warning.
2. **Given** a plain `http://` request, **When** it arrives, **Then** it is redirected to HTTPS.
3. **Given** a signed-in session on the new address, **When** Kornel uses chat, ratings and audio, **Then** they
   behave as before (nothing is served from a cache: every page and API call reflects current data).
4. **Given** the old address, **When** Kornel or an old email link opens it, **Then** it still works.

---

### User Story 2 - The digest email arrives in the inbox (Priority: P1)

The daily digest is sent from an address on Kornel's own domain that receiving mail servers can authenticate,
so it is not treated as a forged gmail.com message.

**Why this priority**: the 2026-11-27 digest landed in Spam; an unread digest defeats the product.

**Independent Test**: after the change, the next digest's headers show the sender `quickread@kfilep.me` and
passing SPF, DKIM and DMARC results for `kfilep.me`.

**Acceptance Scenarios**:

1. **Given** the daily run, **When** the digest (or a failure notice) is sent, **Then** it comes from
   `quickread@kfilep.me` and still goes to Kornel's own address.
2. **Given** the domain's mail records, **When** a receiving server checks them, **Then** DKIM and SPF pass and
   align with the sender domain, and a DMARC policy exists.
3. **Given** someone else sends mail claiming to be from `kfilep.me`, **When** it fails authentication, **Then**
   the published policy tells receivers to treat it as suspicious.

---

### User Story 3 - Links and monitoring follow the new address (Priority: P2)

Rating and "listen" links in new digest emails point at the new address, and the hourly sign-in check goes
through the new address so it catches a broken certificate, DNS record or edge as well as a broken app.

**Independent Test**: a newly rendered digest's links start with `https://quickread.kfilep.me/`; the hourly check
succeeds against the new address.

**Acceptance Scenarios**:

1. **Given** a new digest, **When** it is rendered, **Then** every rating and listen link uses the new address.
2. **Given** the hourly check, **When** the new address stops answering, **Then** the check fails and the existing
   alarm fires.

### Edge Cases

- Old emails carry links to the old address: those keep working because the old address stays up and link
  signatures do not include the host.
- The browser keeps sign-in per site: Kornel signs in once on the new address.
- A slow chat answer: the new front door allows at least as long as the slowest answer seen so far (7 s in the last
  two weeks) with room to spare, up to 60 seconds.
- The domain is registered elsewhere or its hosted zone is removed: the deploy fails at plan time instead of
  creating half the records.
- Mail domain verification still pending right after the deploy: sending is not switched until the domain is
  verified, or a failure is visible (alarm on the run) rather than silent.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The web view MUST be reachable at `https://quickread.<domain>` with a publicly trusted certificate
  that renews without manual work.
- **FR-002**: Plain HTTP requests to the new address MUST redirect to HTTPS.
- **FR-003**: Responses through the new address MUST NOT be cached; cookies, query strings, request bodies and
  all HTTP methods the app uses MUST reach the app unchanged, and the app's own security headers MUST reach the
  browser unchanged.
- **FR-004**: The existing address MUST keep working (old email links).
- **FR-005**: Digest and failure emails MUST be sent from `quickread@<domain>` to the owner's address.
- **FR-006**: The domain MUST publish DKIM keys, an SPF-aligned custom bounce (MAIL FROM) domain and a DMARC
  policy of `quarantine`.
- **FR-007**: Rating and listen links in new emails MUST use the new address.
- **FR-008**: The hourly sign-in check MUST go through the new address.
- **FR-009**: All of it MUST be defined in OpenTofu; the domain's existing registrar-created hosted zone is used
  as is, not recreated or imported.
- **FR-010**: Extra monthly cost MUST stay near zero (free tiers only at the current traffic).

### Key Entities

- **Domain**: `kfilep.me`, already registered and with a hosted zone in the account; its name is configuration.
- **Web address**: `quickread.<domain>`.
- **Sender address**: `quickread@<domain>`; the recipient stays the owner's verified address.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Kornel can sign in and see his digests at the new address on the first try after the deploy.
- **SC-002**: The hourly sign-in check through the new address succeeds in at least 99% of runs in its first week.
- **SC-003**: The first digest after the deploy passes SPF, DKIM and DMARC for the sender domain (visible in the
  message headers) and lands in the inbox, not Spam.
- **SC-004**: The month's bill shows no more than $1 of new charges for this feature.

## Assumptions

- Kornel picked `quickread.kfilep.me` and `quickread@kfilep.me` in the thread (2026-11-27).
- The apex `kfilep.me` and `www` stay unused by QuickRead, free for anything else Kornel wants later.
- The old address stays public and protected by the app's sign-in, as today; locking it so only the new front
  door can call it is out of scope (it would mean signing every browser POST).
- SES stays in sandbox: the only recipient is Kornel's already-verified address.
- DMARC aggregate reports are not collected (no mailbox on the domain); the policy is still enforced by receivers.
- Inbox placement also depends on content and Gmail's own judgment; authentication removes the known cause.
- The two stale certificate-validation records from 2022 in the hosted zone are left alone (harmless, not managed).
