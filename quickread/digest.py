"""Digest validation, fallback, rendering, storage and sending."""

import html
import os
import re
import time
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import boto3
from botocore.config import Config

from quickread import accounts, rank
from quickread.collect import url_hash
from quickread.readers import partition
from quickread.topics import table

MAX_ITEMS = 25
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
SEEN_DAYS = 90


def today():
    return datetime.now(ZoneInfo(os.environ.get("TIMEZONE", "Europe/Budapest"))).date().isoformat()


def validate(digest, candidates, topics, language="en"):
    """Check agent output against the candidates (data-model.md Digest item). Returns (digest, errors).

    Title, link and source come from the candidate, never from the model.
    """
    if not isinstance(digest, dict):
        return None, ["digest must be an object with 'intro' and 'items'"]
    by_url = {c["url"]: c for c in candidates}
    errors, items, used = [], [], {}
    raw = digest.get("items")
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ITEMS:
        return None, [f"items must be a list of 1-{MAX_ITEMS} entries"]
    intro = str(digest.get("intro") or "").strip()
    if len(intro) > 400:
        errors.append("intro must be at most 400 characters")
    for i, it in enumerate(raw):
        if not isinstance(it, dict):
            errors.append(f"item {i}: must be an object")
            continue
        url, summary, reason = it.get("url"), str(it.get("summary") or "").strip(), str(it.get("reason") or "").strip()
        cand = by_url.get(url) if isinstance(url, str) else None
        if not cand:
            errors.append(f"item {i}: url is not one of the candidates")
            continue
        if url in used:
            errors.append(f"duplicate url in primary URL of item {i} and {used[url]}. Keep only one occurrence.")
            continue
        if not 1 <= len(summary) <= 600:
            errors.append(f"item {i}: summary must be 1-600 characters")
        elif len(re.findall(r"[.!?](?:\s|$)", summary)) > 4:
            errors.append(f"item {i}: summary must be at most 4 sentences")
        if not 1 <= len(reason) <= 200:
            errors.append(f"item {i}: reason must be 1-200 characters")
        translated = cand.get("lang", "en") != language
        headline = it.get("headline") if translated else ""
        if translated and (
            not isinstance(headline, str) or not 1 <= len(headline.strip()) <= 300 or re.search(r"https?://", headline)
        ):
            errors.append(f"item {i}: give a translated headline")
            headline = ""
        bad = rank.blocked(f"{cand['title']} {cand['excerpt']} {summary} {headline} {reason}", topics)
        if bad:
            errors.append(f"item {i}: matches non-interest '{bad}'")
        used[url] = f"primary URL of item {i}"
        links = it.get("supporting", [])
        if (
            not isinstance(links, list)
            or len(links) > 3
            or any(
                not isinstance(u, str) or u not in by_url or rank.blocked(f"{by_url[u]['title']} {by_url[u]['excerpt']}", topics)
                for u in links
            )
            or len(set(links)) != len(links)
        ):
            errors.append(f"item {i}: invalid supporting URLs")
            continue
        role = f"supporting links of item {i}"
        duplicate = next((used[u] for u in links if u in used), None)
        if duplicate:
            errors.append(f"duplicate url in {role} and {duplicate}. Keep only one occurrence.")
            continue
        used.update(dict.fromkeys(links, role))
        items.append(
            {
                **({"supporting": links, "sources": [{"url": u, "title": by_url[u]["title"]} for u in links]} if links else {}),
                "title": cand["title"],
                **({"headline": headline} if translated else {}),
                **({"lang": "hu"} if cand.get("lang") == "hu" else {}),
                "url": url,
                "source": cand.get("source", ""),
                "summary": summary,
                "reason": reason,
                "topic": str(it.get("topic") or "")[:60],
                "excerpt": cand.get("excerpt", ""),  # what the agent saw; the live judge needs it (specs/007)
            }
        )
    if errors:
        return None, errors
    return {"intro": intro, "items": items, "fallback": False}, []


def numbers_missing(text, source):
    """Numbers in `text` that its source never mentions: a cheap, deterministic faithfulness check."""

    # Accept decimal comma for decimals, but never silently reinterpret a thousands separator.
    def decimal(n):
        return n.replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", n) else n

    available = {decimal(n) for n in _NUMBER.findall(source)}
    return [n for n in _NUMBER.findall(text) if decimal(n) not in available]


WEEKDAYS = (
    ("monday", "hétfő"),
    ("tuesday", "kedd"),
    ("wednesday", "szerda"),
    ("thursday", "csütörtök"),
    ("friday", "péntek"),
    ("saturday", "szombat"),
    ("sunday", "vasárnap"),
)


def changed_weekday(text, source):
    return any(rank.hits(pair, text) and not rank.hits(pair, source) for pair in WEEKDAYS)


def fallback(candidates, why, language="en"):
    """Use original reporting when a summary or translation cannot be verified."""
    hu = language == "hu"
    items = []
    for c in candidates[:10]:
        same = c.get("lang", "en") == language
        items.append(
            {
                "title": c["title"],
                "url": c["url"],
                "source": c.get("source", ""),
                "lang": c.get("lang", "en"),
                "summary": c["excerpt"][:300]
                if same
                else ("Az eredeti cikk angolul olvasható." if hu else "Read the original article in Hungarian."),
                "reason": ("Kapcsolódó témák: " if hu else "Matches: ") + ", ".join(c.get("topics", [])),
                "topic": (c.get("topics") or [""])[0],
            }
        )
    return {
        "intro": "Ma az eredeti cikkeket mutatjuk a témáid alapján. Az összefoglaló nem érhető el."
        if hu
        else "Summaries are unavailable today. Here are the top matches by keyword.",
        "items": items,
        "fallback": True,
        "language": language,
    }


def render(digest, day, link=None, listen=None, audio_failed=False, *, page=None, unsubscribe=None):
    """-> (subject, html, text). Every article- or model-derived string is escaped.

    `link(item, rating)` -> URL adds the owner's rating links under each story (specs/007-digest-feedback).
    `listen`: link to the day's page with the audio player; `audio_failed`: say the audio is missing today
    (specs/007-polly-audio-digest).
    """
    hu = digest.get("language") == "hu"
    useful, dislike = ("Hasznos", "Nem érdekel") if hu else ("Useful", "Not for me")
    previous = "Korábbi cikk" if hu else "Earlier coverage"
    open_label = "A QuickRead megnyitása" if hu else "Open QuickRead"
    stop = "Leiratkozás a reggeli hírlevélről" if hu else "Unsubscribe from morning briefings"
    n = len(digest["items"])
    subject = f"QuickRead {day}: {n} pick{'s' if n != 1 else ''}"
    if hu:
        subject = f"QuickRead {day} · {n} hír"
    e = html.escape

    def rate_html(i):
        if not link:
            return ""
        return (
            f'<p style="margin:4px 0;font-size:14px"><a href="{e(link(i, "up"))}">👍 {useful}</a> · '
            f'<a href="{e(link(i, "down"))}">👎 {dislike}</a></p>'
        )

    def rate_text(i):
        return f"\n👍 {useful}: {link(i, 'up')}\n👎 {dislike}: {link(i, 'down')}" if link else ""

    rows = []
    lines = []
    for i, it in enumerate(digest["items"]):
        title, source, url = it.get("headline") or it["title"], it["source"], it["url"]
        summary = "" if i else it["summary"]
        change = it.get("change")
        earlier = it.get("previous")
        if change and earlier:
            summary = f"{summary} {change}".strip()
        rows.append(
            '<div style="border-top:1px solid #888;padding:16px 0">'
            f'<a style="color:inherit;text-decoration:none;font-size:{20 if i else 28}px;font-weight:bold" '
            f'href="{e(url)}">{e(title)}</a>'
            f'<div style="margin-top:4px">{e(source)}</div>'
            + (f'<p style="margin:8px 0">{e(summary)}</p>' if summary else "")
            + (f'<a href="{e(earlier)}">{previous}</a>' if change and earlier else "")
            + f"{rate_html(i)}</div>"
        )
        lines.append(
            f"{i + 1}. {title} — {source}\n{url}"
            + (f"\n{summary}" if summary else "")
            + (f"\n{previous}: {earlier}" if change and earlier else "")
            + rate_text(i)
        )

    open_html = open_text = ""
    if page:
        open_html = (
            f'<a href="{e(page)}" style="display:inline-block;background:#161616;color:white;padding:12px 28px;'
            f'border-radius:28px;font-weight:bold;text-decoration:none">{open_label}</a>'
        )
        open_text = f"{open_label}: {page}\n\n"
    audio_html = audio_text = ""
    stories = digest.get("audio_stories") or []  # the podcast's deep dives (specs/008-podcast-deep-dive)
    if hu and listen:
        audio_html = f'<p><a href="{e(listen)}">Az angol hanganyag meghallgatása</a></p>'
        audio_text = f"Angol hanganyag: {listen}\n\n"
    elif hu and audio_failed:
        audio_html = "<p>Ma nem érhető el hanganyag.</p>"
        audio_text = "Ma nem érhető el hanganyag.\n\n"
    elif listen and stories:
        audio_html = (
            f'<p><a href="{e(listen)}"><strong>&#9654; Listen to today&#39;s deep dive</strong></a><br>'
            f"<span>{e(' · '.join(stories))}</span></p>"
        )
        audio_text = f"Listen to today's deep dive ({'; '.join(stories)}): {listen}\n\n"
    elif listen:
        audio_html = f'<p><a href="{e(listen)}"><strong>&#9654; Listen to today&#39;s digest</strong></a></p>'
        audio_text = f"Listen to today's digest: {listen}\n\n"
    elif audio_failed:
        audio_html, audio_text = (
            "<p><em>The audio version is unavailable today.</em></p>",
            "The audio version is unavailable today.\n\n",
        )
    body = (
        '<html><head><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="color-scheme" content="light dark"><style>a{color:inherit}'
        "@media(prefers-color-scheme:dark){body{background:#101113!important;color:#fafafa!important}"
        ".actions>a{background:#fafafa!important;color:#101113!important}}</style></head>"
        '<body style="font:16px/1.45 sans-serif;background:white;color:#161616;max-width:640px;'
        'margin:auto;padding:20px;overflow-wrap:anywhere">'
        f'<h1 style="margin:0">QuickRead</h1>{e(day)}<p>{e(digest["intro"])}</p>'
        f'<div class="actions" style="text-align:center;margin:20px 0">{open_html}{audio_html}</div>'
        f"{''.join(rows)}</body></html>"
    )
    text = f"QuickRead, {day}\n\n{digest['intro']}\n\n{open_text}{audio_text}" + "\n\n".join(lines)
    if unsubscribe:
        body = body.replace("</body>", f'<p><a href="{e(unsubscribe)}">{stop}</a></p></body>')
        text += f"\n\n{stop}: {unsubscribe}"
    return subject, body.replace("<html>", '<html lang="hu">' if hu else '<html lang="en">'), text


def store(day, digest, *checks):
    """Store the digest and its repeat markers together. Only the first writer can send mail."""
    record = {**digest, "pk": partition("DIGEST"), "sk": day, "created_at": datetime.now(UTC).isoformat(timespec="seconds")}
    expires = int(time.time()) + SEEN_DAYS * 86400
    seen = [
        ("Put", {"Item": {"pk": partition("SEEN"), "sk": url_hash(url), "ttl": expires}})
        for url in {it["url"] for it in digest["items"]}
    ]
    try:
        accounts.transact(*checks, accounts.insert(record), *seen)
    except accounts.Refused:
        if get(day):
            return False
        raise
    return True


def get(day):
    return table().get_item(Key={"pk": partition("DIGEST"), "sk": day}, ConsistentRead=True).get("Item")


def recent_days(limit=30):
    resp = table().query(
        KeyConditionExpression="pk = :p",
        ExpressionAttributeValues={":p": partition("DIGEST")},
        ScanIndexForward=False,
        Limit=limit,
        ProjectionExpression="sk",
    )
    return [i["sk"] for i in resp["Items"]]


def already_sent(urls):
    """Subset of urls that appeared in an earlier digest."""
    sent, urls = set(), list(dict.fromkeys(urls))
    db = boto3.resource("dynamodb")
    name = table().name
    for i in range(0, len(urls), 100):
        chunk = {url_hash(u): u for u in urls[i : i + 100]}
        req = {name: {"Keys": [{"pk": partition("SEEN"), "sk": h} for h in chunk]}}
        while req:
            resp = db.batch_get_item(RequestItems=req)
            sent.update(chunk[it["sk"]] for it in resp["Responses"].get(name, []))
            req = resp.get("UnprocessedKeys") or None
    return sent


def send(addr, subject, html_body, text):
    # SES has no idempotency key. A lost response must not trigger a second delivery.
    boto3.client("ses", config=Config(retries={"total_max_attempts": 1})).send_email(
        Source=os.environ["SENDER"],  # quickread@<domain>: DKIM and SPF align, unlike the owner's gmail (specs/009)
        Destination={"ToAddresses": [addr]},
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {"Html": {"Data": html_body, "Charset": "UTF-8"}, "Text": {"Data": text, "Charset": "UTF-8"}},
        },
    )
