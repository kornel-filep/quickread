# Bug Assessment: Digest agent resubmits 16 picks until it gives up

- **Slug**: digest-over-limit-picks
- **Created**: 2026-12-01
- **Source**: pasted text (live findings of 2026-11-30: the AgentCore spike on the owner's Mac, its AgentCore Evaluations
  results, and QA run `quickread-qa-evals:971983ac-a10e-42f1-b6a5-cca1d5dc8b6e`; report kept outside the repository)
- **Verdict**: valid
- **Severity**: medium

## Report (verbatim or summarized)

- Spike, local digest run over the golden ranking set (40 candidates, Nova 2 Lite): `read_article` 3 times, then
  `submit_digest` 3 times (970 output tokens each), every one refused with "items must be a list of 1-15 entries", and
  the run ended with "digest failed validation: items must be a list of 1-15 entries", 0 picks.
- AgentCore's `Builtin.Helpfulness` on that session (0.0, "Not Helpful At All"): "following two failed submit_digest
  tool calls that both errored out because the items list exceeded the 1-15 limit (16 items were submitted both times).
  The assistant never retried with a corrected, trimmed list (e.g., 15 or fewer items)".
- QA run: "digest failed validation (items must be a list of 1-15 entries)", so digest produced, picks, precision and
  recall all missed their bars.
- The PR eval gate's deployed digest agent picked 15 and 13 on the same set the day before: the count sits at the limit.

## Symptom

On a large candidate pool the digest agent submits 16 picks; the refusal does not say how many it sent or how many to
drop, so with greedy decoding it sends the same 16 again until `MAX_SUBMITS` runs out. The run has no digest, and the
daily run mails the keyword fallback instead. Expected: a digest of at most 15 picks.

## Reproduction

1. Run `run_digest_agent` on the 40 ranked golden candidates with Nova 2 Lite (nondeterministic: 13 to 16 picks seen).
2. The model submits 16 items; `dg.validate` returns "items must be a list of 1-15 entries".
3. The model resubmits the same 16 twice more; the third refusal raises `AgentError`.

Offline: a fake model that submits 16 items three times reproduces the lost digest exactly.

## Suspected Code Paths

- `quickread/digest.py:validate` — `1 <= len(items) <= MAX_ITEMS` with a message that names the range, not the count.
- `quickread/agents.py:run_digest_agent.submit_digest` — passes that message back unchanged; on the last attempt it is
  lenient for ungrounded summaries and short digests, but not for one pick too many.
- `quickread/agents.py:DIGEST_SYSTEM` — "aim for 8-12 ... at most 15": the model overshoots anyway.

## Root Cause Hypothesis

The error tells the model the rule but not the fix, and the agent has no last-attempt fallback for an over-long digest
(it has one for short digests, `.specify/bugs/digest-too-few-picks`, and for ungrounded summaries). Confidence: high (the
evaluator's explanation and the spike's turns show three identical 16-item submits).

## Proposed Remediation

**Preferred**: in `submit_digest`, an over-long submit gets a specific error: "16 picks: the digest takes at most 15, so
drop the 1 weakest and submit again". On the last attempt, keep the first 15 picks instead of failing, so the reader is
never left with the keyword fallback for one pick too many. `dg.validate` stays unchanged (the Lambda re-check still
rejects more than 15).

**Alternatives**:
- Cut to 15 on the first submit: no extra model round, but the agent never chooses which story to drop.
- Prompt-only ("count your picks"): Nova already ignores "at most 15" on some days.

**Files likely to change**:
- `quickread/agents.py`
- `tests/test_agents.py`

**Tests to add or update**:
- A 16-item submit is refused with the count and how many to drop; the next 15-item submit is accepted.
- A model that submits 16 items on every attempt ends with the first 15, not with an error.

## Risks & Considerations

- The last-attempt cut may drop a better story than the model would have; it only happens after two explicit refusals.
- Golden case: the live ranking section already exercises it (the case that failed is the golden ranking set); the
  count is nondeterministic, so no golden case can fail before and pass after on every run. The offline fake-model test
  is the deterministic check.
- Prompt and tool behaviour change: live scores are unverified until a QA run (the sandbox has no AWS credentials).

## Open Questions

- None blocking.
