"""Deep-dive podcast script: validation and the spoken text (specs/008-podcast-deep-dive)."""

import re
from datetime import date

from quickread import collect, digest as dg, rank

MAX_SEGMENTS = 3
SEGMENT_CHARS = (150, 3000)
INTRO_CHARS, OUTRO_CHARS = 400, 300
MAX_CHARS = 10000  # ≈ $9 a month of Polly generative speech at one episode a day
_LINK = re.compile(r"https?://|www\.", re.I)


def topic_of(item):
    return item.get("topic") or item["url"]  # an item without a topic counts as its own topic


def validate(script, items, topics, sources=None):
    """Check the podcast agent's script against the day's digest items. Returns (script, errors).

    `sources` maps url -> the text the agent saw for that story (title, summary, read article); with it, every number
    in a segment must appear in its story's sources and every number in the intro and outro in some source. Title and
    topic come from the digest item, never from the model.
    """
    if not isinstance(script, dict):
        return None, ["the podcast must be an object with 'intro', 'segments' and 'outro'"]
    indices = {it["url"]: i for i, it in enumerate(items)}
    n_topics = len({topic_of(it) for it in items})
    lo, hi = min(2, len(indices)), min(MAX_SEGMENTS, len(indices))
    raw = script.get("segments")
    if not isinstance(raw, list) or not lo <= len(raw) <= hi:
        return None, [f"segments must be a list of {lo}-{hi} entries, one story each"]
    intro, outro = str(script.get("intro") or "").strip(), str(script.get("outro") or "").strip()
    errors, segments = [], []
    used_topics = {}  # topic -> indexes of the segments that cover it
    if not 1 <= len(intro) <= INTRO_CHARS:
        errors.append(f"intro must be 1-{INTRO_CHARS} characters")
    if len(outro) > OUTRO_CHARS:
        errors.append(f"outro must be at most {OUTRO_CHARS} characters")
    for i, seg in enumerate(raw):
        if not isinstance(seg, dict):
            errors.append(f"segment {i}: must be an object")
            continue
        url = seg.get("url")
        if not isinstance(url, str) or url not in indices:
            errors.append(f"segment {i}: ID is not one of today's stories")
            continue
        index = indices[url]
        item, body = items[index], str(seg.get("script") or "").strip()
        if item["url"] in {s["url"] for s in segments}:
            errors.append(f"segment {i}: another segment already covers this story")
            continue
        used_topics.setdefault(topic_of(item), []).append(i)
        minimum, maximum = SEGMENT_CHARS
        if not minimum <= len(body) <= maximum:
            fix = (
                f"add at least {minimum - len(body)} characters. Ask a question about a reported detail and answer it with the article's facts"
                if len(body) < minimum
                else f"remove at least {len(body) - maximum} characters"
            )
            errors.append(f"segment {i}: script must be {minimum}-{maximum} characters ({len(body)} for ID {index}), {fix}.")
        if sources is not None and (missing := dg.numbers_missing(body, sources.get(item["url"], ""))):
            errors.append(
                f"segment {i}: numbers {list(dict.fromkeys(missing))} are not in this story's article; say only what it says"
            )
        segments.append({"url": item["url"], "title": item["title"], "topic": item.get("topic", ""), "script": body})
    if len(used_topics) < min(len(segments), n_topics):  # a topic repeats only on a day with fewer topics
        # Name the clash and the free topics: the bare rule made Nova repeat its picks (docs/bugs/podcast-topic-repeat)
        clash = "; ".join(f"segments {' and '.join(map(str, ix))} are all '{t}'" for t, ix in used_topics.items() if len(ix) > 1)
        free = {}
        for index, it in enumerate(items):
            if topic_of(it) not in used_topics:
                free.setdefault(it.get("topic") or f"Story {index}", []).append(f"ID {index}")
        options = ", ".join(f"'{t}' ({' or '.join(ids[:2])})" for t, ids in free.items())
        errors.append(f"the segments must cover {min(len(segments), n_topics)} different topics: {clash}; replace one "
                      f"with a story from an unused topic: {options}")  # fmt: skip
    for name, part in (("intro", intro), ("outro", outro)):
        if sources is not None and (missing := dg.numbers_missing(part, "\n".join(sources.values()))):
            errors.append(f"{name}: numbers {list(dict.fromkeys(missing))} are not in any article; remove them")
    spoken = " ".join([intro, outro, *(s["script"] for s in segments)])
    if not all(collect.english_audio(part) for part in [intro, outro, *(s["script"] for s in segments)]):
        errors.append("Use English throughout the script")
    if _LINK.search(spoken):
        errors.append("do not read links aloud: remove every URL")
    if bad := rank.blocked(spoken, topics):
        errors.append(f"the script matches the non-interest '{bad}'")
    if len(spoken) > MAX_CHARS:
        errors.append(f"the whole script must be at most {MAX_CHARS} characters (now {len(spoken)})")
    if errors:
        return None, errors
    return {"intro": intro, "segments": segments, "outro": outro}, []


def text(script, day):
    """The episode as Polly reads it: a dated opener, the intro, each segment, the outro."""
    d = date.fromisoformat(day)
    parts = [f"QuickRead deep dive for {d:%A, %B} {d.day}. {script['intro']}", *(s["script"] for s in script["segments"])]
    return "\n\n".join(parts + ([script["outro"]] if script["outro"] else []))
