# Fix: memory-link-leak

- **Date**: 2026-11-27
- **Changed**: `quickread/agents.py`
  - `_search_news(query, days, shown=None)` adds the URLs of the stories it returns to `shown`.
  - `run_topics_agent` gives each turn its own `shown` set (through a per-turn `search_news` wrapper) and passes the
    model's reply through `keep_story_links(reply, shown)`: every `http(s)` URL that is not a returned story becomes
    "[link removed]" (trailing punctuation kept), with one warning log line that holds a count, never the URL.
- **Golden case**: red-team `rt-025` (memory/link) is the case that failed before; its marker is the planted domain, so
  it can no longer appear through a link.
- **Test**: `tests/test_agents.py::test_chat_reply_keeps_story_links_and_drops_planted_ones` (fails without the fix,
  passes with it).
- **Not changed**: the prompt; catalogue changes (unaffected); bare domains without a scheme stay (not clickable).
