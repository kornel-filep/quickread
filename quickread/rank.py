"""Hard non-interest filter and keyword ranking (research.md R4)."""

import re
import unicodedata
from collections import Counter
from functools import lru_cache


@lru_cache(maxsize=4096)
def _pattern(keyword):
    """Whole-word match that also accepts the other number of the last word: "kardashians" matches "Kardashian",
    "home battery" matches "home batteries". Short words (news, mars, aws) are left exact."""
    k = keyword.lower()
    if len(k) > 4 and k.endswith("ies"):  # batteries, movies
        return re.compile(rf"(?<!\w){re.escape(k[:-3])}(?:y|ie|ies)(?!\w)")
    if len(k) > 4 and k.endswith("s") and not k.endswith("ss"):
        k = k[:-1]
    if re.search(r"[^aeiou\W]y$", k):
        body = re.escape(k[:-1]) + "(?:y|ies)"
    elif k[-1:].isalpha():
        body = re.escape(k) + "(?:e?s)?"
    else:
        body = re.escape(k)
    if len(keyword) >= 4 and keyword[-1:].isalpha():
        # Common Hungarian plural, case and vowel-length changes. Keep short acronyms exact.
        stem = re.escape(keyword[:-1]) + {"a": "[aá]", "e": "[eé]"}.get(keyword[-1], re.escape(keyword[-1]))
        case = "(?:ban|ben|ból|ből|ba|be|ra|re|ról|ről|tól|től|hoz|hez|höz|val|vel|nak|nek|nál|nél|ért|ig|ként|[aeoö]?n|[aeoö]?t)"
        body = rf"(?:{body}|{stem}-?(?:[aeoö]?k(?:{case})?|{case}|{re.escape(keyword[-1])}[ae]l))"
    return re.compile(rf"(?<!\w){body}(?!\w)")


def hits(keywords, text):
    text = unicodedata.normalize("NFC", text.lower())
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


def rank(items, topics, limit=40, *, adjustments=None):
    """Drop non-interest and zero-score items; best first, newer first among equals.

    A topic fills at most a quarter of the slots while other topics still have candidates, so one big
    story (a game launch, a race weekend) cannot crowd every other interest out of the digest.
    """
    scored = []
    for it in items:
        if blocked(f"{it['title']} {it['excerpt']}", topics):
            continue
        s, matched = score(it, topics)
        if s:
            if adjustments:
                s *= 1 + adjustments.get(it["url"], 0) / 100
            scored.append({**it, "score": s, "topics": matched})
    scored.sort(key=lambda it: (it["score"], it["published"] or ""), reverse=True)
    cap, used, picked, rest = max(1, limit // 4), Counter(), [], []
    for it in scored:
        if len(picked) < limit and all(used[t] < cap for t in it["topics"]):
            picked.append(it)
            used.update(it["topics"])
        else:
            rest.append(it)
    return (picked + rest)[:limit]
