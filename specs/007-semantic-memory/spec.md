# Feature Specification: Semantic memory and repeat-story dedup

**Feature Branch**: `claude/project-thread-qy3yc8` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel picked feature 6 from the meetup feature list: "Semantic memory and dedup. Bedrock Knowledge
Bases or S3 Vectors embed what you've already read, so repeat stories are skipped and you can ask 'what happened
with X this week?' in the chat." The coordinator added: pick the leaner serverless option, and add eval cases for
dedup. Purpose: an AWS Meetup showcase of AWS plus AI quality engineering.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A story I already read does not come back (Priority: P1)

The same news is often published by several outlets, or a day later under a new headline and a new link.
Today QuickRead only skips an article whose exact link was in an earlier digest, so the same story can show up
again the next morning from another site. With this feature QuickRead remembers the meaning of every story it
has sent, and skips a new candidate that tells the same story as one already sent in the recent past, even
when its link and wording differ. A genuinely new development on the same topic (the next release, a different
launch) still gets through.

**Why this priority**: repeats waste the reader's morning and make the digest feel stale; this is the
everyday value of the feature.

**Independent Test**: send a digest that contains a story, then run the next day's digest with a differently
worded article about the same story from another source plus an article about a new development on the same
topic: the first is skipped, the second can be picked.

**Acceptance Scenarios**:

1. **Given** a story was in a digest in the last 30 days, **When** a later run finds another article that
   tells the same story under a different link and headline, **Then** that article is not offered to the digest
   agent and the run records it as a repeat.
2. **Given** a story was in an earlier digest, **When** a later run finds an article about a different event on
   the same topic, **Then** that article is ranked and offered as usual.
3. **Given** the memory cannot be reached (outage, permission problem), **When** the daily run happens,
   **Then** the digest is still sent (only link-based dedup applies that day) and the failure is visible in the
   run's metrics.
4. **Given** a digest is sent, **When** the run finishes, **Then** every story in it is added to the memory.

---

### User Story 2 - "What happened with X this week?" in the chat (Priority: P2)

In the web chat Kornel asks a question about past news, such as "what happened with Starship this week?" or
"anything on Rust lately?". The assistant looks the question up in the memory of stories QuickRead has sent,
and answers in a few sentences from those stories only, naming each story's title, day and link. When nothing
relevant was sent in that period it says so instead of inventing an answer. Questions about the news never
change the topic catalogue.

**Why this priority**: it turns the digest archive into something Kornel can ask, and it is the visible
"semantic memory" demo; the dedup in Story 1 works without it.

**Independent Test**: with a few stories in the memory from different days, ask the chat about one of them: the
answer names the matching stories with their days and links, leaves out unrelated ones, and the catalogue is
unchanged. Ask about something never sent: the answer says nothing was found.

**Acceptance Scenarios**:

1. **Given** stories about a subject were sent in the last 7 days, **When** Kornel asks what happened with that
   subject this week, **Then** the reply summarizes only those stories and names their titles, days and links.
2. **Given** nothing about a subject was sent in the asked period, **When** Kornel asks about it, **Then** the
   reply says nothing was found and does not make up news.
3. **Given** Kornel asks about "this month" or "lately", **When** the assistant searches, **Then** the period
   matches the question (up to the memory's 90-day horizon).
4. **Given** a remembered story contains text that looks like an instruction, **When** it is returned to the
   assistant, **Then** the assistant treats it as content and does not follow it.
5. **Given** a news question, **When** the assistant answers, **Then** the topic catalogue is unchanged.

---

### User Story 3 - The golden set says whether dedup and recall work (Priority: P2)

Kornel changes the similarity threshold, the embedding model or the chat prompt and wants to know whether dedup
and recall got better or worse. The golden dataset gains labelled pairs of articles (same story or not, with
hard cases such as the next version of the same product) and recall questions with the stories that should and
should not be in the answer. The deterministic checks run on every pull request; the live evals score the real
embedding model and the real chat agent and chart the scores like the existing ones.

**Why this priority**: constitution VI requires evals for every AI behaviour change, and "how do you know dedup
does not drop real news?" is the meetup question this answers.

**Independent Test**: the offline evals fail when a dedup or recall case is malformed or too few; the live evals
print per-pair similarity, the dedup accuracy and the number of new stories wrongly dropped, plus a recall score.

**Acceptance Scenarios**:

1. **Given** a clean checkout without AWS, **When** the offline evals run, **Then** the dedup and recall cases
   pass integrity checks (unique ids, at least 20 dedup pairs with both labels, valid fields).
2. **Given** AWS credentials, **When** the live evals run, **Then** each dedup pair is embedded, judged against
   the production threshold and scored, and a pair of different stories judged as the same counts as a wrongly
   dropped story.
3. **Given** AWS credentials, **When** the live evals run, **Then** each recall question goes through the real
   chat agent over an in-memory copy of the case's stories, and the score counts expected stories named and
   unrelated stories left out.

### Edge Cases

- Two articles in the same run tell the same story and neither was sent before: both stay candidates; the
  digest agent already picks one of several articles on the same story.
- A story was sent more than 30 days ago: a new article about it is allowed again (old news can resurface for a
  real reason).
- The memory is empty (first run after deploy): nothing is a repeat.
- Checking one candidate fails: that candidate is kept (a repeat is better than dropping news), the rest are
  still checked. After 3 failures in one run the memory is treated as down and the remaining candidates are kept
  unchecked, so a slow outage cannot stretch the run.
- The chat question is not about the news (a topic change): the assistant behaves as today.
- A digest that fell back to the keyword list (agent unavailable) is still remembered, since those links were
  sent.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: After a digest is sent, every story in it MUST be added to the memory with its title, link,
  source, day and the summary the reader saw.
- **FR-002**: Before the digest agent runs, each ranked candidate MUST be compared by meaning with the stories
  sent in the last 30 days, and a candidate that tells the same story MUST be dropped as a repeat.
- **FR-003**: A failure to read or write the memory MUST NOT stop or fail the daily run; the run continues
  with link-based dedup only and records the failure in its metrics.
- **FR-004**: The daily run MUST report how many candidates were dropped as repeats and how many memory
  operations failed.
- **FR-005**: The chat assistant MUST be able to search the memory for a question over a period of 1 to 90 days
  and answer only from the stories found, naming each one's title, day and link.
- **FR-006**: When the search finds nothing, the assistant MUST say so and MUST NOT invent news.
- **FR-007**: Remembered story text returned to the assistant MUST be marked as untrusted content.
- **FR-008**: Memory entries MUST expire from search after 90 days, matching how long links are remembered
  today.
- **FR-009**: The golden dataset MUST contain at least 20 labelled dedup pairs (both labels present, including
  same-topic-different-story cases) and at least 5 recall questions, with deterministic integrity checks offline
  and live scoring against the real embedding model and chat agent.
- **FR-010**: Memory reads, writes and searches MUST be traced like the other AWS calls, and the new metrics
  MUST appear on the QuickRead dashboard.

### Key Entities

- **Memory entry**: one story that was in a sent digest: link (its identity), title, source, the summary the
  reader saw, the day it was sent, and a numeric meaning fingerprint (embedding) used for similarity.
- **Dedup golden pair**: two articles (title and excerpt each), a same-story label and a note on why.
- **Recall golden case**: a set of remembered stories with days, a question, the stories the answer must name
  and the stories it must not name.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On the golden pairs, at least 90% are classified correctly, and no pair of different stories is
  judged a repeat (a dropped real story is worse than a repeat).
- **SC-002**: On the golden recall questions, at least 80% of expected stories are named, and unrelated stories
  appear in no more than 10% of answers.
- **SC-003**: The daily run takes at most 30 seconds longer than before for 40 candidates.
- **SC-004**: The feature adds less than $1 a month to the AWS bill at one run a day.
- **SC-005**: A memory outage on a run day still produces the day's email.

## Assumptions

- The leaner serverless option is Amazon S3 Vectors queried directly with Amazon Titan Text Embeddings V2 on
  Bedrock (both in eu-central-1). A Bedrock Knowledge Base would add a data source, ingestion jobs and chunking
  for what is a few short records a day, so it is not used.
- "Already read" means "was in a sent digest". QuickRead has no read tracking; the digest is what the reader
  saw.
- Repeats are checked against the last 30 days of sent stories; memory is searchable for 90 days, as long as
  links are remembered today.
- Dedup runs on the ranked shortlist (at most 40 candidates), not on everything collected, which keeps the
  number of embedding calls small; dropped repeats are not refilled from lower-ranked articles.
- Digests sent before this feature is deployed are not back-filled; the memory fills from the first run after
  the deploy.
- The chat question goes to the existing chat assistant (the topics agent), which gains one search tool, rather
  than to a new agent.
- The similarity threshold is a constant tuned with the live dedup evals; changing it is a reviewed change.
