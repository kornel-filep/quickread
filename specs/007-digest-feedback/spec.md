# Feature Specification: Digest feedback loop

**Feature Branch**: `claude/project-thread-fkn1n1` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel picked feature 3 from the coordinator's list for the AWS Meetup showcase: "Feedback loop. Add
👍/👎 links in the email and the web UI that write to DynamoDB, so real ratings flow back into the golden dataset
and into a CloudWatch quality metric."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Rate a story straight from the morning email (Priority: P1)

Kornel reads the digest email on his phone. Under each story there are two links, "👍 Useful" and "👎 Not for me".
He taps one; a QuickRead page opens, says the rating was saved for that story, and offers a link to the digest.
He does not have to sign in to rate, because the link itself proves it came from his email.

**Why this priority**: the email is where the digest is read, so almost every rating will come from there. Without
it the loop has no data.

**Independent Test**: send a digest, open one of its rating links in a browser that is not signed in, and see the
rating saved for that story; change the link's story number or rating by hand and see it refused.

**Acceptance Scenarios**:

1. **Given** a sent digest, **When** Kornel opens the 👍 link under story 3, **Then** story 3 of that day is saved as
   👍 and the page names the story.
2. **Given** story 3 is already rated 👍, **When** he opens its 👎 link, **Then** the rating becomes 👎 (one rating per
   story, the last one wins).
3. **Given** a rating link whose day, story number or rating was edited, **When** it is opened, **Then** nothing is
   saved and the page says the link is not valid.
4. **Given** the email is fetched by a mail scanner that follows links without running scripts, **When** it fetches a
   rating link, **Then** no rating is saved.

---

### User Story 2 - Rate and see ratings in the web view (Priority: P2)

On the digest page of the web view each story card has 👍 and 👎 buttons. The current rating is shown as pressed,
also for ratings given from the email. Pressing the other button changes the rating.

**Why this priority**: the web view is the second place digests are read, and it shows what was already rated.

**Independent Test**: sign in, rate a story on the digest page, reload, and see the rating still pressed.

**Acceptance Scenarios**:

1. **Given** a signed-in session on a digest, **When** Kornel presses 👎 on a story, **Then** the button shows as
   pressed and the rating is saved.
2. **Given** a story rated from the email, **When** the web view opens that day, **Then** that rating shows as pressed.
3. **Given** the save fails, **When** he presses a button, **Then** the previous state comes back and a short error is
   shown.

---

### User Story 3 - See the digest's quality as a CloudWatch metric (Priority: P2)

Every saved rating updates two counts in CloudWatch (useful and not useful). The QuickRead dashboard charts them and
an approval rate (useful as a share of all ratings), so real-world quality sits next to the golden-set scores.

**Why this priority**: this is the meetup's "is it still good in production?" signal from the owner's own judgement.

**Independent Test**: rate a story, then change the rating; the useful and not-useful counts over that period net out
to the one current rating.

**Acceptance Scenarios**:

1. **Given** an unrated story, **When** it is rated 👍, **Then** the useful count goes up by one.
2. **Given** a 👍 story, **When** it is re-rated 👎, **Then** the useful count goes down by one and the not-useful count
   up by one, so the totals always match the stored ratings.
3. **Given** the same rating is given twice, **When** the second one is saved, **Then** the counts do not change.

---

### User Story 4 - Turn real ratings into golden-set candidates (Priority: P3)

Kornel runs one command with AWS credentials. It reads the saved ratings and writes draft golden ranking cases: 👍
stories as "should be picked", 👎 stories as "fine to drop". He reviews the drafts, rewrites them as synthetic cases
and adds the ones he wants to the golden set, which the evals then score on every pull request.

**Why this priority**: it closes the loop for the demo, but it is an occasional manual step, and the golden set must
stay synthetic and reviewed (constitution VI, `.claude/rules/evals.md`).

**Independent Test**: with some saved ratings in a test table, run the command and get one draft case per rating in
the golden ranking format, outside the committed golden files.

**Acceptance Scenarios**:

1. **Given** saved ratings, **When** the command runs, **Then** it writes one draft per rating with a fresh id after the
   last golden ranking id, a synthetic example URL and a label from the rating.
2. **Given** no ratings, **When** the command runs, **Then** it says so and writes nothing.

### Edge Cases

- A rating for a day with no stored digest, or a story number outside that digest: refused, nothing saved.
- The fallback digest (keyword list when the agent failed): ratable like any other, and the rating records that the
  digest was a fallback so it can be told apart.
- The signing secret cannot be read when the daily email is built: the email still goes out, without rating links.
- An old digest from before this feature: the web view can still rate it; its email simply had no links.
- Rating links never expire; a rating link only ever sets that one rating.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every story in the digest email MUST carry a 👍 and a 👎 link, in the HTML and the plain-text part.
- **FR-002**: A rating link MUST be bound to one day, one story and one rating by a signature only QuickRead can make;
  an altered link MUST save nothing.
- **FR-003**: Opening a rating link MUST NOT need a signed-in session, and MUST NOT save anything unless the page's own
  script runs (a link scanner that only fetches the URL saves nothing).
- **FR-004**: The signed-in web view MUST show each story's current rating and let Kornel set or change it.
- **FR-005**: There MUST be at most one rating per story per day; a new rating replaces the old one.
- **FR-006**: A rating MUST be refused unless its day has a stored digest and its story number exists in it; the story's
  title, link and topic are taken from the stored digest, never from the request.
- **FR-007**: Each change of rating MUST update a useful count and a not-useful count in CloudWatch so that their running
  totals equal the stored ratings; repeating a rating changes nothing.
- **FR-008**: The QuickRead dashboard MUST show the useful and not-useful counts and the approval rate.
- **FR-009**: A command MUST export saved ratings as draft golden ranking cases to a file outside the committed golden set.
- **FR-010**: The daily email MUST still be sent if rating links cannot be built.
- **FR-011**: Ratings, metrics and logs MUST NOT contain the password, cookies or signing key.

### Key Entities

- **Rating**: day, story position in that day's digest, rating (useful / not useful), where it came from (email or web),
  when it was last set, and copies of the story's title, link, topic and whether the digest was a fallback.
- **Rating link**: the day, story position, rating and signature; it carries no other data.
- **Draft golden case**: a golden ranking case (id, synthetic URL, title, source, published, excerpt, label, language).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Rating a story from the email takes one tap and one page load, with no sign-in.
- **SC-002**: 100% of altered rating links are refused (automated tests cover day, story and rating changes).
- **SC-003**: After any sequence of ratings and changes, the dashboard's useful and not-useful totals equal the stored
  ratings.
- **SC-004**: The export produces a draft case for 100% of saved ratings in under a minute.
- **SC-005**: No digest email is lost because of this feature (the email goes out even when links cannot be built).

## Assumptions

- Rating labels: 👍 = "Useful", 👎 = "Not for me". No free-text comment (smallest change; can be added later).
- No undo or "clear rating" in this version; a rating can only be switched.
- Rating links are signed with the web view's existing secret (with a separate purpose prefix), so no new secret.
- Auto-saving on page load once the page's script runs is enough protection against link scanners for a single-user,
  private app; a wrong rating can be switched from the web view.
- 👎 means "not useful today", not "never show this topic"; it does not change topics or ranking. Learning from ratings
  is out of scope.
- No alarm on the approval rate: a low rating is not something to act on at night. Continuous live evaluation with alarms
  is a separate feature (sibling work).
- Drafts are exported, not appended: the golden set stays synthetic and reviewed (constitution VI).
