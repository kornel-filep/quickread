"""Owner ratings of digest stories (specs/007-digest-feedback): signed email links, storage, metric deltas."""

import hashlib
import hmac
import os
import re
from datetime import UTC, datetime

from quickread import digest as dg, ledger, obs
from quickread.topics import table

RATINGS = ("up", "down")
METRIC = {"up": "FeedbackUseful", "down": "FeedbackNotUseful"}


class FeedbackError(ValueError):
    """A rating was refused; `status` is the HTTP status and the message is safe to show."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def sig(key, day, item, rating):
    """The signature a rating link carries: HMAC over a 'feedback|' message, so it can never pass as a session."""
    return hmac.new(key.encode(), f"feedback|{day}|{item}|{rating}".encode(), hashlib.sha256).hexdigest()[:32]


def valid(key, day, item, rating, signature):
    return isinstance(signature, str) and hmac.compare_digest(sig(key, day, item, rating), signature)


def check(day, item, rating):
    """Validate the request's shape (data-model.md Rating.day, Rating.item, Rating.rating)."""
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise FeedbackError(400, "day must be YYYY-MM-DD")
    if isinstance(item, bool) or not isinstance(item, int) or not 0 <= item < dg.MAX_ITEMS:
        raise FeedbackError(400, "item must be a story number")
    if rating not in RATINGS:
        raise FeedbackError(400, "rating must be 'up' or 'down'")


def record(day, item, rating, channel):
    """Save one rating (last one wins) and print the change as metric deltas. Returns the stored story."""
    check(day, item, rating)
    digest = dg.get(day)
    if not digest or item >= len(digest["items"]):
        raise FeedbackError(404, "No such story in that digest.")
    story = digest["items"][item]
    old = (
        table()
        .put_item(
            Item={
                "pk": "FEEDBACK",
                "sk": f"{day}#{item:02d}",
                "day": day,
                "item": item,
                "rating": rating,
                "channel": channel,
                "url": story["url"],
                "title": story["title"],
                "topic": story.get("topic", ""),
                "fallback": bool(digest.get("fallback")),
                "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            ReturnValues="ALL_OLD",
        )
        .get("Attributes", {})
        .get("rating")
    )
    if old != rating:  # deltas keep CloudWatch's running totals equal to the stored ratings (research R5)
        obs.emf(
            {m: int(r == rating) - int(r == old) for r, m in METRIC.items()},
            day=day,
            channel=channel,
            topic=story.get("topic", ""),
        )
        ledger.write("feedback", day, [{"subject": story["url"], "passed": rating == "up", "detail": story.get("topic") or None}])
    return story


def for_day(day):
    """{"<item>": rating} for one digest day."""
    resp = table().query(
        KeyConditionExpression="pk = :p AND begins_with(sk, :d)",
        ExpressionAttributeValues={":p": "FEEDBACK", ":d": f"{day}#"},
    )
    return {str(int(i["item"])): i["rating"] for i in resp["Items"]}


def ratings():
    """Every stored rating, oldest day first (all pages)."""
    items, start = [], None
    while True:
        kw = {"ExclusiveStartKey": start} if start else {}
        resp = table().query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": "FEEDBACK"}, **kw)
        items += resp["Items"]
        start = resp.get("LastEvaluatedKey")
        if not start:
            return items


def web_url():
    """The web view's address (ends with '/'), https://quickread.<domain>/ (specs/009-custom-domain)."""
    return os.environ["WEB_URL"]
