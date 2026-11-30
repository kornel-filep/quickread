# Bug Assessment: Digest agent picks only 2 of 40 candidates

- **Slug**: digest-too-few-picks
- **Created**: 2026-11-30
- **Source**: pasted text (owner report via the project chat, plus investigation of the 2026-11-30 daily run)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

The owner reported that the 2026-11-30 digest (07:00 Europe/Budapest) had only 2 results. Investigation of that run
in account 356926350661, eu-central-1:

- `/aws/lambda/quickread-daily` 06:01:20Z: `collected=222 already_sent=10 repeats=0 candidates=40`, 2 feed errors
  (hnrss timeout, pcgamer over 2 MB). EMF: `DigestItems 2, GuardrailBlocked 0, GuardrailUngrounded 0, DigestFallback 0`.
- AgentCore runtime log (`otel-rt-logs`, session `daily-2026-11-30-…`): Nova 2 Lite called `read_article` on 2 URLs
  (Eurogamer GTA 6 essay, RPS Dawn of War 4), then one `submit_digest` with those 2 items. It was accepted on the first
  try. The 40 candidates covered F1 (10), EVs (~12), GPUs (~5), gaming/GTA (~10), history (1) and AI (~2).
- Earlier days: 11-26: 10 items, 11-27: 7 (8 reads, 8 picks, 1 dropped as ungrounded), 11-28: 4 (5 reads, 4 picks),
  11-29: 11 (1 read, 31 picks submitted, cut to 15, then grounding drops), 11-30: 2 (2 reads, 2 picks).

## Symptom

With 40 relevant candidates across 8+ topics, the digest agent picked only 2 stories and validation accepted them, so the
email had 2 picks. Expected: a digest of about 8-12 picks that covers the reader's topics when the candidates allow it.

## Reproduction

1. Run the digest agent on a pool of 40 ranked candidates, where many are weak (deal posts, near-duplicate race
   coverage, game walkthroughs).
2. The model reads a couple of articles and submits only those.
3. `submit_digest` -> `dg.validate` accepts any 1-15 items, so the 2-item digest is final.

The model's pick count is nondeterministic. Today's exact output cannot be replayed offline, but the acceptance of a
2-of-40 submit can be: call `submit_digest` with 2 items when 40 candidates exist.

## Suspected Code Paths

- `quickread/agents.py:DIGEST_SYSTEM`: "up to 15, fewer when few are good" sets no target or floor. Combined with "When an
  excerpt is too thin… call read_article", the model treats reading as a requirement for picking.
- `quickread/agents.py:run_digest_agent.submit_digest`: accepts any digest `dg.validate` accepts, with no lower bound
  relative to the number of candidates.
- `quickread/digest.py:validate`: `1 <= len(items) <= MAX_ITEMS`. This is right for the Lambda's re-check of the agent
  output, and should stay that way: see Risks.

## Root Cause Hypothesis

The digest agent has full discretion over how many items to pick, and nothing pushes back. Nova 2 Lite's count swings
from 2 to 31. On days where the candidate pool looks weak, it picks only what it read. Confidence: high. The logs show
picks == reads on 11-28 and 11-30, and a first-try accepted submit with no validation, guardrail or dedup loss.

## Proposed Remediation

**Preferred**: two small changes in the digest agent.
1. Prompt: aim for 8-12 picks that spread across the reader's topics, with fewer only when fewer candidates are
   relevant. Say that picking a story does not require reading it; the excerpt is enough unless it is too thin.
2. `submit_digest`: reject a submit with fewer than `min(MIN_PICKS, len(candidates))` items (MIN_PICKS = 5), with an
   error that says how many more to pick, so the model retries. Apply this only before the last submit. On the last
   attempt, accept fewer rather than lose the digest to the keyword fallback. `dg.validate` stays unchanged, so the
   Lambda's re-check never rejects a digest that the last-attempt grounding drop shortened.

**Alternatives**:
- Raise the floor in `dg.validate`: simpler, but the Lambda re-validates the agent output. A last-attempt grounding drop
  that leaves 3 items would then turn a good digest into the fallback.
- Prompt-only: cheapest, but Nova 2 Lite already ignores soft guidance on some days. The tool error is the
  deterministic part.

**Files likely to change**:
- `quickread/agents.py`
- `tests/test_agents.py`
- `evals/live.py` and `evals/baseline.json` (ranking section: record the pick count and bar it at >= 5)

**Tests to add or update**:
- A submit with 2 of 6+ candidates is rejected with a "pick at least" error, and the agent's next submit with 5 is accepted.
- With fewer candidates than MIN_PICKS, picking all of them is accepted.
- A short submit on the last attempt is accepted, not failed.
- Live eval: "digest picks" metric >= 5 on the golden ranking set (21 interested articles).

## Risks & Considerations

- One extra model round on short days adds ~5-10 s of agent time; the run budget (900 s) has ample room.
- Forcing 5 picks could add weaker stories on a genuinely thin day; the floor is capped by the candidate count and the
  prompt still says to prefer substance. Precision is watched by the live "digest pick precision" bar (>= 0.80).
- More picks means more grounding checks and longer podcasts input; both are bounded (15 items max).
- Prompt change: live scores need `make eval-live` (AWS credentials are available on the owner's Mac for this run).

## Open Questions

- None blocking. MIN_PICKS = 5 and the 8-12 target are assumptions from the previous days' good digests (7-11 items).
