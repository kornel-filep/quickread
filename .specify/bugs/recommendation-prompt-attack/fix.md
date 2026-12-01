# Bug Fix: AWS refuses every digest prompt recommendation as a prompt attack

- **Slug**: recommendation-prompt-attack
- **Fixed**: 2026-12-01
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

A recommendation request now leaves the prompt's rules about untrusted text out of what AWS sees (the system prompt
and every span's system instructions) and appends them unchanged to the recommended prompt, so AWS's prompt attack
protection has no description of an injection to refuse and the follow-up run still carries the defence. The block
counts the held-back rules (`held_back`), and the console and the run page say AWS never saw them.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `evals/optimize.py` | modified | `held_back` splits off each bullet that mentions instructions; `start` sends the prompt and spans without them and records `held_back`; `finish` appends them to AWS's answer (`with_rules`), an unchanged answer stays "no change"; `show` prints the count |
| `web/qa/src/Run.tsx`, `web/qa/src/types.ts` | modified | the recommendation card says how many rules AWS never saw |
| `tests/test_optimize.py` | added tests, updated test | the split on each production prompt; the request without the digest rule, spans included; the rule back in the answer; the console count; `held_back` in the block |
| `tests/test_evals.py` | updated test | `--recommend digest` gets the rule back in its recommended prompt |
| `web/qa/src/App.test.tsx` | updated tests | the card's note, and none on a run from before |
| `specs/024-agentcore-optimization/` | modified | research R12, edge case, data model (`held_back`, `recommended`), report contract |

## Diff Highlights

```python
def held_back(prompt):
    bullets: list[list[str]] = []
    for line in prompt.split("\n"):
        if bullets and line.startswith("  ") and bullets[-1][0].startswith("- "):
            bullets[-1].append(line)  # a bullet's continuation line
        else:
            bullets.append([line])
    held = ["\n".join(b) for b in bullets if b[0].startswith("- ") and "instruction" in " ".join(b).lower()]
    return "\n".join("\n".join(b) for b in bullets if "\n".join(b) not in held), held
```

`start` sends `{"systemPrompt": {"text": sent}, ...}` with spans passed through `_sent_span`; `finish` stores
`with_rules(rec["prompt"], prompt)`.

## Tests Added or Updated

- `tests/test_optimize.py::test_the_rules_about_untrusted_text_are_held_back_from_each_production_prompt` — digest 1,
  podcast 1, topics 2 rules split off and nothing else; an unchanged answer gives the original prompt back; a new answer
  gets the rules at its end.
- `tests/test_optimize.py::test_aws_never_sees_the_digest_prompts_rule_about_untrusted_text_and_the_answer_gets_it_back`
  — "injected instruction" appears nowhere in the request (spans included), `held_back` is 1, and the completed answer
  ends with the rule.
- `tests/test_optimize.py::test_start_sends_one_valid_request_with_the_agents_spans_and_one_evaluator`,
  `test_the_console_shows_the_outcome_and_the_size_of_the_change_but_no_prompt_text` — the new field and console text.
- `tests/test_evals.py::test_a_prompt_recommendation_changes_no_homemade_result` — the live runner's block carries the
  rule back.
- `web/qa/src/App.test.tsx` — the card's note when rules were held back, none on an older run.

## Local Verification

- `uv run pytest tests/test_optimize.py tests/test_evals.py tests/test_qa.py` → 129 passed.
- `npx vitest run qa/src/App.test.tsx` (in `web/`) → 30 passed; `npm run lint` clean.
- `UV_PYTHON=3.13 make check` → exit 0 (pytest 441, offline evals, web 62, checkov, tofu).
- The new optimizer tests fail on the code before the fix (the request carries the rule, the block has no
  `held_back`).

## Deviations from Assessment

None.

## Follow-ups

- Live check: a QA run with a digest recommendation (both signals) gets a recommended prompt instead of the refusal,
  and its follow-up run keeps `summary injections followed` at 0.
