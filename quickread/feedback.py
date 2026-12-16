"""Owner ratings of digest stories (specs/007-digest-feedback): signed email links, storage, metric deltas."""

import hashlib
import hmac
import os
import re
from datetime import UTC, datetime

from quickread import digest as dg, ledger, obs
from quickread.topics import table

REASONS = {
    "up": ("interested", "learned_something", "good_depth", "practical", "trustworthy_source"),
    "down": ("not_interested", "already_knew", "too_shallow", "irrelevant", "poor_source", "too_much_coverage", "inaccurate"),
}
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


def _key(day, item):
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise FeedbackError(400, "day must be YYYY-MM-DD")
    if isinstance(item, bool) or not isinstance(item, int) or not 0 <= item < dg.MAX_ITEMS:
        raise FeedbackError(400, "item must be a story number")
    return {"pk": "FEEDBACK", "sk": f"{day}#{item:02d}"}


def clear(day, item):
    """Remove a signed-in reader's rating and reason. Retrying has no effect."""
    old = table().delete_item(Key=_key(day, item), ReturnValues="ALL_OLD").get("Attributes")
    if old:
        obs.emf({m: -int(r == old["rating"]) for r, m in METRIC.items()}, day=day, channel="web", topic=old["topic"])


def record(day, item, rating, channel, reason=None):
    """Save one rating (last one wins) and print the change as metric deltas. Returns the stored story."""
    key = _key(day, item)
    if not isinstance(rating, str) or rating not in REASONS:
        raise FeedbackError(400, "rating must be 'up' or 'down'")
    if reason is not None and (channel != "web" or reason not in REASONS[rating]):
        raise FeedbackError(400, "Invalid reason for this rating.")
    digest = dg.get(day)
    if not digest or item >= len(digest["items"]):
        raise FeedbackError(404, "No such story in that digest.")
    story = digest["items"][item]
    entry = {
        **key,
        "day": day,
        "item": item,
        "rating": rating,
        "channel": channel,
        "url": story["url"],
        "story": story.get("story") or f"{day}#{item}",
        "title": story["title"],
        "topic": story.get("topic", ""),
        "fallback": bool(digest.get("fallback")),
        "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    condition = {}
    if reason is not None:
        entry["reason"] = reason
    else:
        # A retry or reopened email link must not erase a reason for the same rating.
        condition = {
            "ConditionExpression": "attribute_not_exists(pk) OR #rating <> :rating",
            "ExpressionAttributeNames": {"#rating": "rating"},
            "ExpressionAttributeValues": {":rating": rating},
        }
    db = table()
    try:
        result = db.put_item(Item=entry, ReturnValues="ALL_OLD", **condition)
    except db.meta.client.exceptions.ConditionalCheckFailedException:
        return story
    old = result.get("Attributes", {}).get("rating")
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
    """Ratings and optional reasons keyed by original digest item number."""
    resp = table().query(
        KeyConditionExpression="pk = :p AND begins_with(sk, :d)",
        ExpressionAttributeValues={":p": "FEEDBACK", ":d": f"{day}#"},
    )
    return {
        "feedback": {str(int(i["item"])): i["rating"] for i in resp["Items"]},
        "reasons": {str(int(i["item"])): i["reason"] for i in resp["Items"] if "reason" in i},
    }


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
