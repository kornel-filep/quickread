# Bug Assessment: Podcast check repeats the same topic error until the agent gives up

- **Slug**: podcast-topic-repeat
- **Created**: 2026-11-27
- **Source**: pasted text (investigation of the 2026-11-27 daily run, proposal https://claude.ai/artifact/SjgfqvDyLzEd7ebZQEuSif)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

2026-11-27 daily run: the podcast check failed 3 times with "the segments must cover 3 different topics; repeat a
topic only when today has fewer topics than segments". The digest had 7 stories in 4 topics (GTA x4, Formula 1, AI
models and tools, Fun history). Nova 2 Lite submitted GTA, GTA, Fun history three times in a row; the error names no
segments or unused topics, so the model never changed its picks; MAX_SUBMITS=3 ended the agent and the audio fell
back to the digest read aloud. Evidence: `/aws/lambda/quickread-daily` 06:02:18Z, AgentCore runtime log
`submit_podcast` tool calls (06:02:12, :15, :18).

## Symptom

On a day where one topic dominates the digest, the podcast agent picks two stories from that topic, is told only
"must cover 3 different topics", rewrites the scripts without changing the picks, and fails all 3 submits. Expected:
the second submit swaps one of the repeated-topic stories for a story from an unused topic.

## Reproduction

1. Digest items: 4 stories in topic A, 1 each in topics B, C, D.
2. `podcast.validate` with 3 segments: two from A and one from D.
3. The returned error is "the segments must cover 3 different topics; …" with no segment numbers or unused topics.

## Suspected Code Paths

- `quickread/podcast.py:59` — the topic rule's error does not say which segments share a topic or which topics are
  free.
- `quickread/agents.py:406` — the brief lists stories flat; with 4 of 7 on one topic, the "most concrete story"
  preference keeps picking two from it.
- `quickread/agents.py` `submit_podcast` — sends errors back verbatim (works as designed).

## Root Cause Hypothesis

The validation is correct but its feedback is not actionable for a small model: it states the rule, not the change to
make. With identical feedback each time, the model repeated its choice. Confidence: high (three identical picks in
the runtime log).

## Proposed Remediation

**Preferred**: the topic error names the segments that share a topic and lists each unused topic with its story URLs,
e.g. "segments 0 and 1 are both 'GTA'; replace one with a story from an unused topic: 'Formula 1' (url…), …". Also
send the stories grouped by topic in the agent's brief (`{"stories_by_topic": {topic: [stories]}}`), so the first
pick is more likely right.

**Alternatives**:
- Drop the repeated segment automatically and keep 2: the intro would still announce three stories. Rejected.

**Files likely to change**:
- `quickread/podcast.py`, `quickread/agents.py`
- `tests/test_podcast.py`, `tests/test_agents.py`
- `evals/golden/podcasts.jsonl` (a case with today's mix)

**Tests to add or update**:
- The topic error names both segments, the repeated topic and every unused topic's URL.
- The podcast brief groups stories by topic.
- Golden pod-023: one topic with 4 stories and three single-topic stories; good picks cover three topics.

## Risks & Considerations

- Prompt-shape change (brief) is an AI behaviour change: golden case + offline evals; `make eval-live` needs AWS.
- Error length grows with URLs; capped by listing at most 2 URLs per unused topic.

## Open Questions

- None.
