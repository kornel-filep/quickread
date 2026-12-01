# Bug Fix: Nova 2 Lite refuses cache points in tool loops

- **Slug**: nova-cachepoint-tool-loop
- **Fixed**: 2026-12-01
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

On Nova, `agents.cached()` now marks only user messages without tool results (the last two of those), so a tool loop
keeps its cache point on the brief and every call reads the cached system prompt and brief instead of being refused and
running uncached. Claude keeps its marks on the last two user messages.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `quickread/agents.py` | modified | `cached()`: on Nova, skip user messages that hold a `toolResult` block when choosing the two marked messages |
| `tests/test_agents.py` | updated test | the loop test now expects the brief as the only marked message on Nova and no mark next to tool results |
| `tests/test_agents.py` | added test | `cached()` on Nova vs Claude for the same loop |

## Diff Highlights

```python
nova = not claude.is_claude(MODEL)
marked = [
    i for i, m in enumerate(messages) if m["role"] == "user" and not (nova and any("toolResult" in b for b in m["content"]))
][-2:]
```

## Tests Added or Updated

- `tests/test_agents.py::test_cache_points_mark_the_system_prompt_and_the_brief_never_tool_results_on_nova` — the last
  call of a two-tool loop marks only the brief, no request marks a message with tool results (was `[2, 4]`), and no
  request holds more than 3 cache points (the providers allow 4).
- `tests/test_agents.py::test_claude_keeps_its_marks_on_the_last_two_user_messages` — same loop: Nova marks `[0]`,
  Claude `[0, 2]`.

## Local Verification

- `uv run pytest tests/test_agents.py` → 40 passed.
- `uv run ruff format quickread/agents.py` → joined the comprehension onto one line (flagged by bug-test's first `make check`).
- Both tests fail on the code before the fix (`assert [2, 4] == [0]`) and pass after it.

## Deviations from Assessment

None.

## Follow-ups

- Live check: the next QA run's log has no "the model refused the cache points" warning, and its cached reads cover
  every call of each loop.
