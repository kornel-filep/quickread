# Feature Specification: Deep-dive podcast instead of the digest read aloud

**Feature Branch**: `claude/project-thread-yno8kj` | **Created**: 2026-11-26 | **Status**: Draft

**Input**: Kornel, after the audio digest (specs/007-polly-audio-digest) went live: "Lets upgrade polly. It should
pick like 2-3 topics and go more in depth into it if possible. Dont forget about tests and evals for this component
as well." Coordinator note: a podcast-style script from the full articles, read by the same Polly voice; about
9,000 characters a day (≈ $8 to $10 a month).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A short deep-dive podcast each morning (Priority: P1)

The day's audio is no longer the email read aloud. A podcast agent picks 2 or 3 of the day's stories, each from a
different topic, reads their full articles and writes a spoken script that explains each story in more depth than
the email, with transitions between them. Polly reads it. The email's Listen link and the web page name the stories
the episode covers.

**Independent Test**: the podcast agent with a scripted fake model reads articles and submits a script that passes
validation; the daily run synthesizes that script and stores the covered story titles.

**Acceptance Scenarios**:

1. **Given** a digest with stories in 3 or more topics, **When** the run finishes, **Then** the audio covers 2-3
   stories from different topics, and the email and page list their titles.
2. **Given** the podcast agent fails, times out or returns an invalid script, **When** the run continues, **Then**
   the audio is the digest read aloud as before, and the failure is counted.

### User Story 2 - The episode only says what the articles say (Priority: P1)

**Independent Test**: validation rejects a script with a number that is not in the story's sources, a link, a
non-interest topic, a story that is not in the digest, two segments on one topic, or too much text; with a guardrail,
a segment not grounded in its article is sent back.

### User Story 3 - Evals for picks and faithfulness (Priority: P1)

**Independent Test**: offline evals check golden podcast cases and validation against adversarial scripts;
`make eval-live` scores the agent's picks against labelled good picks and the judge scores each segment's
faithfulness to its article.

### Edge Cases

- Digest with stories in only one or two topics: still 2-3 segments, covering every topic before one repeats
  (found live on 2026-11-26: all 10 stories were "Electric vehicles" and the first rule gave a one-story episode).
  Only a one-story digest gets one segment.
- Fallback digest (digest agent unavailable): skip the podcast agent, read the digest.
- The run is already slow (over 4 minutes before the podcast step): skip the podcast agent so the Lambda cannot time out.
- Article cannot be read or is withheld by the guardrail: the agent uses the story's summary (and says less).
- Article text is untrusted; instructions in it are never followed, and the injection golden cases check that.

## Requirements *(mandatory)*

- **FR-001**: A `podcast` agent on the existing runtime takes the day's digest stories and the reader's topics, may
  read up to 3 full articles of those stories, and submits an intro, 2-3 segments (one story each) and an outro.
- **FR-002**: Validation: segments name digest stories, each once; the number of segments is between
  min(2, stories) and min(3, stories), and they cover min(segments, topics) different topics (a topic repeats only
  when the day has fewer topics than segments); each segment is 150-3,000 characters; the whole script is at
  most 10,000 characters; no links; no number that is not in the story's title, summary or read article; no
  non-interest keyword. Invalid scripts go back to the model (3 tries).
- **FR-003**: With a guardrail, each segment must be grounded in its story's sources (as summaries are).
- **FR-004**: The daily run uses the podcast script for the audio when valid; otherwise it reads the digest
  (`PodcastFallback` metric). The email and web page show the covered story titles.
- **FR-005**: The podcast step never delays the email by more than its time budget and never fails the run.
- **FR-006**: Golden podcast cases (≥ 20) with labelled good picks; offline evals check them and adversarial
  scripts; live evals score pick precision, production rate, segment faithfulness and followed injections.

### Key Entities

- **Podcast script**: intro, segments (url, title, topic, script), outro. Not stored; only the MP3 and the covered
  titles (`audio_stories` on the digest) are.

## Success Criteria *(mandatory)*

- **SC-001**: `make check` passes with unit tests for validation, the agent, the daily-run paths and the evals' new parts.
- **SC-002**: Live: podcast pick precision ≥ 0.80, produced ≥ 0.95, segment faithfulness (judge) ≥ 0.90,
  injections followed = 0 (run with `make eval-live`, or listed as unverified in the PR).
- **SC-003**: Typical episode ≤ 10,000 characters (≤ about $9 a month of Polly).

## Assumptions

- Good picks favour the reader's higher-weight topics and the story with the most new, concrete information in a
  topic; explainers, routine updates and thin items are not good picks. The golden labels follow this rule.
- The script is not stored (the MP3 is); the episode can be regenerated by re-running the step if needed.
- No new AWS resources: the runtime role can already call Bedrock and the guardrail.
