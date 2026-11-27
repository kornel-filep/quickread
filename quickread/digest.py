"""Digest validation, fallback, rendering, storage and sending."""

import html
import os
import re
import time
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

from quickread import rank
from quickread.collect import url_hash
from quickread.topics import table

MAX_ITEMS = 15
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
SEEN_DAYS = 90


def validate(digest, candidates, topics):
    """Check agent output against the candidates (data-model.md Digest item). Returns (digest, errors).

    Title, link and source come from the candidate, never from the model.
    """
    if not isinstance(digest, dict):
        return None, ["digest must be an object with 'intro' and 'items'"]
    by_url = {c["url"]: c for c in candidates}
    errors, items, used = [], [], set()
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
        cand = by_url.get(url)
        if not cand:
            errors.append(f"item {i}: url is not one of the candidates")
            continue
        if url in used:
            errors.append(f"item {i}: duplicate url")
            continue
        if not 1 <= len(summary) <= 600:
            errors.append(f"item {i}: summary must be 1-600 characters")
        elif len(re.findall(r"[.!?](?:\s|$)", summary)) > 4:
            errors.append(f"item {i}: summary must be at most 4 sentences")
        if not 1 <= len(reason) <= 200:
            errors.append(f"item {i}: reason must be 1-200 characters")
        bad = rank.blocked(f"{cand['title']} {cand['excerpt']} {summary}", topics)
        if bad:
            errors.append(f"item {i}: matches non-interest '{bad}'")
        used.add(url)
        items.append(
            {
                "title": cand["title"],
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
    return [n for n in _NUMBER.findall(text) if n not in source]


def fallback(candidates, why):
    """Plain list of the top candidates when the agent gave no valid digest (FR-008)."""
    return {
        "intro": f"The summarizer was unavailable today ({why[:120]}), so these are the top matches by keyword.",
        "items": [
            {
                "title": c["title"],
                "url": c["url"],
                "source": c.get("source", ""),
                "summary": c["excerpt"][:300],
                "reason": "Matches: " + ", ".join(c.get("topics", [])),
                "topic": (c.get("topics") or [""])[0],
            }
            for c in candidates[:10]
        ],
        "fallback": True,
    }


def render(digest, day, link=None, listen=None, audio_failed=False):
    """-> (subject, html, text). Every article- or model-derived string is escaped.

    `link(item, rating)` -> URL adds the owner's rating links under each story (specs/007-digest-feedback).
    `listen`: link to the day's page with the audio player; `audio_failed`: say the audio is missing today
    (specs/007-polly-audio-digest).
    """
    n = len(digest["items"])
    subject = f"QuickRead {day}: {n} pick{'s' if n != 1 else ''}"
    e = html.escape

    def rate_html(i):
        if not link:
            return ""
        return (
            f'<p style="margin:4px 0;font-size:14px"><a href="{e(link(i, "up"))}">👍 Useful</a> · '
            f'<a href="{e(link(i, "down"))}">👎 Not for me</a></p>'
        )

    def rate_text(i):
        return f"\n👍 Useful: {link(i, 'up')}\n👎 Not for me: {link(i, 'down')}" if link else ""

    rows = "".join(
        f'<li style="margin-bottom:16px"><a href="{e(it["url"])}"><strong>{e(it["title"])}</strong></a>'
        f'<br><span style="color:#666">{e(it["source"])}{" · " + e(it["topic"]) if it["topic"] else ""}</span>'
        f'<p style="margin:4px 0">{e(it["summary"])}</p><p style="margin:4px 0;color:#444"><em>{e(it["reason"])}</em></p>'
        f"{rate_html(i)}</li>"
        for i, it in enumerate(digest["items"])
    )
    audio_html = audio_text = ""
    stories = digest.get("audio_stories") or []  # the podcast's deep dives (specs/008-podcast-deep-dive)
    if listen and stories:
        audio_html = (
            f'<p><a href="{e(listen)}"><strong>&#9654; Listen to today&#39;s deep dive</strong></a><br>'
            f'<span style="color:#666">{e(" · ".join(stories))}</span></p>'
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
        f'<html><body style="font-family:sans-serif;max-width:640px"><h2>QuickRead, {e(day)}</h2>'
        f"{audio_html}<p>{e(digest['intro'])}</p><ol>{rows}</ol></body></html>"
    )
    text = f"QuickRead, {day}\n\n{audio_text}{digest['intro']}\n\n" + "\n\n".join(
        f"{i + 1}. {it['title']}\n{it['url']}\n{it['summary']}\nWhy: {it['reason']}{rate_text(i)}"
        for i, it in enumerate(digest["items"])
    )
    return subject, body, text


def notice(subject, message):
    """A plain email (failure, empty catalogue, nothing new)."""
    return subject, f"<html><body><p>{html.escape(message)}</p></body></html>", message


def store(day, digest):
    """Save the day's digest once. Returns False if one already exists for that day (FR-001)."""
    try:
        table().put_item(
            Item={"pk": "DIGEST", "sk": day, **digest, "created_at": datetime.now(UTC).isoformat(timespec="seconds")},
            ConditionExpression="attribute_not_exists(sk)",
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def get(day):
    return table().get_item(Key={"pk": "DIGEST", "sk": day}).get("Item")


def recent_days(limit=30):
    resp = table().query(
        KeyConditionExpression="pk = :p",
        ExpressionAttributeValues={":p": "DIGEST"},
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
        req = {name: {"Keys": [{"pk": "SEEN", "sk": h} for h in chunk]}}
        while req:
            resp = db.batch_get_item(RequestItems=req)
            sent.update(chunk[it["sk"]] for it in resp["Responses"].get(name, []))
            req = resp.get("UnprocessedKeys") or None
    return sent


def mark_sent(urls):
    expires = int(time.time()) + SEEN_DAYS * 86400
    with table().batch_writer() as w:
        for u in set(urls):
            w.put_item(Item={"pk": "SEEN", "sk": url_hash(u), "ttl": expires})


def send(subject, html_body, text):
    addr = os.environ["EMAIL"]
    boto3.client("ses").send_email(
        Source=os.environ["SENDER"],  # quickread@<domain>: DKIM and SPF align, unlike the owner's gmail (specs/009)
        Destination={"ToAddresses": [addr]},
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {"Html": {"Data": html_body, "Charset": "UTF-8"}, "Text": {"Data": text, "Charset": "UTF-8"}},
        },
    )
