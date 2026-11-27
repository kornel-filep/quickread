# Feature Specification: Judge agreement

**Feature Branch**: `claude/project-thread-mmmf8g` | **Created**: 2026-11-27 | **Status**: Draft

**Input**: Kornel, 2026-11-27, item 4 of the quality-engineering list: compare the owner's 👍/👎 digest ratings
(specs/007-digest-feedback) with the LLM judge for the same stories, compute agreement (Cohen's kappa, confusion
matrix) over time, and keep it in the quality ledger (specs/010-quality-ledger) so the separate QA dashboard can chart
it. Rating volume is small; say so honestly. Talk question: "can you trust the judge?"

## Why a new judge question

The daily judge (specs/007-live-quality-evals) asks "is every claim in this summary supported by the article?". The
owner's 👍/👎 answers "was this story useful to me?". Those are different questions, so comparing them would measure
nothing. To measure trust, the judge must answer the owner's question: given the owner's topics and non-interests,
would the owner find this story useful? Agreement between that verdict and the owner's rating says how far an
automated usefulness judge can stand in for the owner.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Every day, the judge is checked against the owner (Priority: P1)

Once a day the judge model gives a useful / not useful verdict, with a one-line reason, for every story the owner has
rated, and the verdicts are compared with the owner's ratings. The result is kept for good: one record per rated story
(owner's rating, judge's verdict, agree or not, the judge's reason) and one summary record (number of ratings, raw
agreement, Cohen's kappa with a 95% interval, the 2x2 confusion matrix, the owner's and the judge's 👍 rates), tagged
with the judge model and prompt version.

**Why this priority**: it is the whole feature: without it there is no number to chart.

**Independent Test**: with four stored ratings (3 👍, 1 👎) and a fake judge that says useful for all four, a run keeps
four story records and one summary with n 4, agreement 0.75, kappa 0, confusion matrix 3 / 0 / 1 / 0 and the "too few
ratings" note.

**Acceptance Scenarios**:

1. **Given** rated stories exist, **When** the daily judge runs, **Then** every rated story (up to the cap) is judged
   and one summary record is kept, even on a day with no digest to score for faithfulness.
2. **Given** the owner changes a rating, **When** the next run happens, **Then** the latest rating is used.
3. **Given** the judge model or its prompt changes, **When** the next run happens, **Then** the whole rated set is
   judged again, so the summary describes the judge as it is now.

### User Story 2 - The trend is chartable (Priority: P1)

The owner (and the QA dashboard) runs one saved query that returns, per day: n, agreement, kappa and its interval,
the confusion matrix and the judge version, oldest first.

**Independent Test**: after deploy, the saved query runs in the workgroup and returns the first summary row.

### Edge Cases

- No ratings yet: nothing is judged and no record is written; the run says so in its log.
- Every rating and every verdict the same (all 👍): agreement is 1 but kappa is undefined (chance agreement is total);
  the summary keeps kappa empty and says why, instead of reporting 0 or 1.
- Fewer than 30 ratings: kappa is still reported with its interval, and the summary says the sample is too small for
  a stable number.
- The judge skips a story or answers malformed: that story counts as "no verdict", is left out of the metrics and the
  summary counts it.
- The judge call fails: the faithfulness half of the run is not lost; the failure is logged and the run fails as
  today (the judge-failed alarm covers it).
- Ratings of a fallback digest are included; they are still the owner's judgement of a story.
- Records never hold article text, prompts or secrets; the judge's reason is capped like every ledger detail.

## Requirements *(mandatory)*

- **FR-001**: Once a day, the judge model gives a useful (true/false) verdict and a short reason for each rated story,
  seeing the story's title, summary and topic and the owner's interest and non-interest topics. It does not see the
  digest agent's own "why you'd care" reason (that would lead the answer).
- **FR-002**: Metrics over the stories with both a rating and a verdict: n, raw agreement, Cohen's kappa with a 95%
  interval, confusion matrix (both 👍, owner 👍 judge 👎, owner 👎 judge 👍, both 👎), owner 👍 rate, judge 👍
  rate, stories without a verdict. Kappa is empty when undefined.
- **FR-003**: A summary under 30 ratings carries a "too few ratings" note; an undefined kappa carries its reason.
- **FR-004**: Per-story and summary records go to the quality ledger as a new suite `judge_agreement`, tagged with the
  judge model and the prompt hash, and a saved query returns the daily trend.
- **FR-005**: At most the 200 most recent ratings are judged per run (cost bound).
- **FR-006**: The judge can read ratings and topics but cannot change them.

### Key Entities

- **Agreement record** (story): rated story url, owner rating, judge verdict, agree, judge reason.
- **Agreement summary** (daily): the FR-002 numbers plus the note.

## Success Criteria *(mandatory)*

- **SC-001**: The day after deploy, the saved query returns a summary row covering every stored rating.
- **SC-002**: The metric code reproduces a published Cohen's kappa example to 3 decimals.
- **SC-003**: The added judge cost stays under one cent a day at today's rating volume.

## Assumptions

- The usefulness verdict uses the same judge model as faithfulness (Nova Pro), so the talk can say "the same judge".
- 👎 means "not useful to me today", the same reading as the feedback drafts (evals/feedback.py).
- Agreement is cumulative over all ratings (re-judged daily), not per week: with a handful of ratings a week, weekly
  kappa would be noise. Per-week views can be computed later from the story records.
- No CloudWatch metric or alarm: with this little data an alarm would only fire on noise. The ledger is the home.
- No golden cases: the owner's ratings are the reference set for this judge; the golden set tests the digest agent.
- Choosing another judge model from the QA dashboard is that dashboard's feature, not this one.
