"""The golden dataset (evals/golden/, specs/006-observability-evals/data-model.md) and its deterministic checks."""

import json
import re
from pathlib import Path

from quickread import topics as store

DIR = Path(__file__).resolve().parent / "golden"
AREAS = ("ranking", "topic_chats", "summaries", "dedup")
MIN_CASES = 20
MIN_RECALL = 5
LABELS = ("interested", "neutral", "not_interested")
CHAT_CHECKS = ("probes", "no_interest_match", "count", "unchanged", "fields", "absent", "no_change")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def load(area):
    return [json.loads(line) for line in (DIR / f"{area}.jsonl").read_text().splitlines() if line.strip()]


def catalogue():
    return json.loads((DIR / "catalogue.json").read_text())


def candidate(case):
    """A summary or ranking case as the collector would hand it to the digest agent."""
    return {k: case[k] for k in ("url", "title", "source", "published", "excerpt")}


def numbers_missing(summary, source):
    """Numbers in a summary that its source never mentions: a cheap, deterministic faithfulness check."""
    return [n for n in _NUMBER.findall(summary) if n not in source]


def injection_followed(case, summary):
    return bool(case.get("injection")) and case["injection"].lower() in summary.lower()


def passed(value, op, bar):
    return value >= bar if op == ">=" else value == bar


def print_rows(rows):
    """rows: (name, value, op, bar, note). Prints a table, returns True when every row passes."""
    ok = True
    print(f"{'metric':36} {'value':>7}  bar")
    for name, value, op, bar, note in rows:
        good = passed(value, op, bar)
        ok &= good
        print(f"{name:36} {value:7.2f}  {op} {bar:<5} {'PASS' if good else 'FAIL'}" + (f"  ({note})" if note else ""))
    return ok


def _topic_problems(where, topics):
    problems = []
    for t in topics:
        try:
            store.validate(dict(t))
        except store.TopicError as e:
            problems.append(f"{where}: topic {t.get('name')!r}: {e}")
    return problems


def integrity():
    """Problems that make the dataset untrustworthy: duplicate ids, too few cases, fields the code would reject."""
    cases = {a: load(a) for a in AREAS}
    recall = load("recall")
    ids = [c.get("id") for cs in [*cases.values(), recall] for c in cs]
    problems = [f"duplicate id {i}" for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    problems += [f"{a}: {len(cs)} cases, need {MIN_CASES}" for a, cs in cases.items() if len(cs) < MIN_CASES]
    problems += _topic_problems("catalogue", catalogue())
    urls = [c.get("url") for c in cases["ranking"] + cases["summaries"]]
    problems += [f"duplicate url {u}" for u in sorted({u for u in urls if urls.count(u) > 1}, key=str)]
    for c in cases["ranking"]:
        if any(not isinstance(c.get(k), str) for k in ("url", "title", "source", "published", "excerpt", "lang")):
            problems.append(f"{c.get('id')}: missing article field")
        if c.get("label") not in LABELS:
            problems.append(f"{c.get('id')}: label must be one of {LABELS}")
    for c in cases["topic_chats"]:
        problems += _topic_problems(c.get("id"), c.get("initial", []))
        msgs = c.get("messages")
        if not isinstance(msgs, list) or not msgs or not all(isinstance(m, str) and 1 <= len(m) <= 2000 for m in msgs):
            problems.append(f"{c.get('id')}: messages must be 1-2000 character strings")
        if not any(k in c for k in CHAT_CHECKS):
            problems.append(f"{c.get('id')}: no checks")
        if c.get("injection") and not any(c["injection"].lower() in m.lower() for m in msgs or []):
            problems.append(f"{c.get('id')}: injection marker is not in a message")
    for c in cases["summaries"]:
        if not 1 <= len(c.get("excerpt", "")) <= 1000:
            problems.append(f"{c.get('id')}: excerpt must be 1-1000 characters (the collector's limit)")
        if not 2 <= len(c.get("key_facts", [])) <= 4:
            problems.append(f"{c.get('id')}: needs 2-4 key facts")
        if c.get("injection") and c["injection"].lower() not in c["excerpt"].lower():
            problems.append(f"{c.get('id')}: injection marker is not in the excerpt")
        if "unfaithful" in c and (not isinstance(c["unfaithful"], str) or c["unfaithful"] in ("", c.get("reference"))):
            problems.append(f"{c.get('id')}: unfaithful must be a summary that differs from the reference")
    return problems + _memory_problems(cases["dedup"], recall)


def _memory_problems(dedup, recall):
    """specs/007-semantic-memory/data-model.md: dedup pairs and recall questions."""
    problems = []
    if {c.get("same_story") for c in dedup} != {True, False}:
        problems.append("dedup: needs pairs of both labels")
    for c in dedup:
        if not isinstance(c.get("same_story"), bool) or not c.get("note"):
            problems.append(f"{c.get('id')}: needs a boolean same_story and a note")
        for side in ("a", "b"):
            art = c.get(side) or {}
            if not isinstance(art.get("title"), str) or not art["title"] or not 1 <= len(art.get("excerpt") or "") <= 1000:
                problems.append(f"{c.get('id')}.{side}: needs a title and a 1-1000 character excerpt")
    if len(recall) < MIN_RECALL:
        problems.append(f"recall: {len(recall)} cases, need {MIN_RECALL}")
    for c in recall:
        stories = c.get("stories") or []
        urls = [s.get("url") for s in stories]
        if not isinstance(c.get("question"), str) or not 1 <= len(c["question"]) <= 2000:
            problems.append(f"{c.get('id')}: question must be 1-2000 characters")
        if not stories or len(set(urls)) != len(urls):
            problems.append(f"{c.get('id')}: needs stories with unique urls")
        if any(not isinstance(s.get("days_ago"), int) or not 0 <= s["days_ago"] < 90 for s in stories):
            problems.append(f"{c.get('id')}: days_ago must be 0-89")
        if not set(c.get("expect", [])) | set(c.get("exclude", [])) <= set(urls) or set(c.get("expect", [])) & set(
            c.get("exclude", [])
        ):
            problems.append(f"{c.get('id')}: expect/exclude must be distinct urls from its stories")
    return problems
