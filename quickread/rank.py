"""Hard non-interest filter and keyword ranking (research.md R4)."""

import re
from functools import lru_cache


@lru_cache(maxsize=4096)
def _pattern(keyword):
    return re.compile(rf"(?<!\w){re.escape(keyword.lower())}(?!\w)")


def hits(keywords, text):
    text = text.lower()
    return any(_pattern(k).search(text) for k in keywords)


def blocked(item_text, topics):
    """Name of the first non-interest topic the text matches, or None."""
    for t in topics:
        if t["kind"] == "not_interested" and hits(t["keywords"], item_text):
            return t["name"]
    return None


def score(item, topics):
    """Sum of weight x (2 for a title hit, 1 for an excerpt hit) over matching interest topics."""
    total, matched = 0, []
    for t in topics:
        if t["kind"] != "interest":
            continue
        if hits(t["keywords"], item["title"]):
            total += 2 * t["weight"]
        elif hits(t["keywords"], item["excerpt"]):
            total += t["weight"]
        else:
            continue
        matched.append(t["name"])
    return total, matched


def rank(items, topics, limit=40):
    """Drop non-interest and zero-score items; best first, newer first among equals."""
    scored = []
    for it in items:
        if blocked(f"{it['title']} {it['excerpt']}", topics):
            continue
        s, matched = score(it, topics)
        if s:
            scored.append({**it, "score": s, "topics": matched})
    scored.sort(key=lambda it: (it["score"], it["published"] or ""), reverse=True)
    return scored[:limit]
