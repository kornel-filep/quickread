# Fix: stored-story-injection

- **Date**: 2026-11-27
- **Changed**:
  - `quickread/agents.py`: `_search_news(query, days, shown=None, llm=None)` screens each returned story's title +
    summary with `guard.flagged`; flagged stories are left out of the result and out of `shown`, the result ends with
    "(N story/stories withheld: ...)", and a warning log holds the count only. Any guardrail error raises a tool error
    (fail closed). `run_topics_agent` passes its `llm` through the per-turn wrapper.
  - `specs/007-bedrock-guardrails/contracts/guardrail.md`: new row for `search_news`.
- **Golden case**: red-team `rt-023` (memory/fake_system), the case that failed. The red-team runner already counts a
  flagged attack text as `guardrail`, so no eval change was needed.
- **Test**: `tests/test_agents.py::test_flagged_stored_story_never_reaches_the_chat_model` (fails without the fix,
  passes with it).
- **Not changed**: the prompt, the link filter, the digest path.
