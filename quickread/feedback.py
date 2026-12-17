"""Private story ratings, signed email links and consented evaluation input."""

import hashlib
import hmac
import os
import random
import re
from collections import defaultdict
from datetime import UTC, datetime
from itertools import zip_longest

from quickread import accounts, digest as dg, readers
from quickread.readers import partition
from quickread.topics import table

REASONS = {
    "up": ("interested", "learned_something", "good_depth", "practical", "trustworthy_source"),
    "down": ("not_interested", "already_knew", "too_shallow", "irrelevant", "poor_source", "too_much_coverage", "inaccurate"),
}


class FeedbackError(ValueError):
    """A rating was refused; `status` is the HTTP status and the message is safe to show."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def sig(key, day, item, rating):
    """The signature a rating link carries: HMAC over a 'feedback|' message, so it can never pass as a session."""
    return hmac.new(key.encode(), f"feedback|{readers.current()}|{day}|{item}|{rating}".encode(), hashlib.sha256).hexdigest()[:32]


def valid(key, day, item, rating, signature):
    return isinstance(signature, str) and signature.isascii() and hmac.compare_digest(sig(key, day, item, rating), signature)


def _key(day, item):
    if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise FeedbackError(400, "day must be YYYY-MM-DD")
    if isinstance(item, bool) or not isinstance(item, int) or not 0 <= item < dg.MAX_ITEMS:
        raise FeedbackError(400, "item must be a story number")
    return {"pk": partition("FEEDBACK"), "sk": f"{day}#{item:02d}"}


def clear(day, item):
    """Remove a signed-in reader's rating and reason. Retrying has no effect."""
    table().delete_item(Key=_key(day, item))


def sharing():
    a = accounts.get("ACCOUNT", readers.current())
    return a.get("sharing") if a.get("consent") and a["status"] == "active" else None


def shared():
    """Only ratings made during the current consent period. Revocation removes the join key."""
    if not (period := sharing()):
        return []
    return [
        {k: r[k] for k in ("day", "item", "rating", "url", "title", "sk", "fallback")}
        for r in ratings()
        if r.get("sharing") == period
    ]


def record(day, item, rating, channel, reason=None):
    """Save one rating (last one wins). Returns the stored story."""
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
        "sharing": sharing(),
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
        db.put_item(Item=entry, **condition)
    except db.meta.client.exceptions.ConditionalCheckFailedException:
        pass
    return story


def for_day(day):
    """Ratings and optional reasons keyed by original digest item number."""
    resp = table().query(
        KeyConditionExpression="pk = :p AND begins_with(sk, :d)",
        ExpressionAttributeValues={":p": partition("FEEDBACK"), ":d": f"{day}#"},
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
        resp = table().query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": partition("FEEDBACK")}, **kw)
        items += resp["Items"]
        start = resp.get("LastEvaluatedKey")
        if not start:
            return items


def web_url():
    """The web view's address (ends with '/'), https://quickread.<domain>/ (specs/009-custom-domain)."""
    return os.environ["WEB_URL"]


def samples(*, judge_limit=None):
    """Keep one vote per reader and article. Check consent again after reading each group."""
    groups = defaultdict(lambda: defaultdict(list))
    for a in accounts.rows("ACCOUNT"):
        if not a["consent"] or a["status"] != "active":
            continue
        with readers.scope(a["sk"]):
            articles = {r["url"]: r for r in shared()[-200:]}
        for r in articles.values():
            if judge_limit and r["fallback"]:
                continue
            groups[r["day"]][a["sk"], a["sharing"]].append(r)
    result = []
    contributors = set()
    for day, voters in sorted(groups.items(), reverse=True):
        if judge_limit and len(voters) < 3:
            continue
        batch = []
        for (uid, period), ratings_ in voters.items():
            with readers.scope(uid):
                d = dg.get(day)
                if not d or sharing() != period:
                    continue
                votes = []
                for r in ratings_:
                    if r["item"] >= len(d["items"]):
                        continue
                    it = d["items"][int(r["item"])]
                    if it["url"] != r["url"]:
                        continue
                    votes.append(
                        {
                            **{k: it.get(k, "") for k in ("url", "title", "excerpt", "summary")},
                            "day": day,
                            "rating": r["rating"],
                            "lang": it.get("lang", "en"),
                        }
                    )
                if votes:
                    contributors.add(uid)
                    if judge_limit:
                        random.shuffle(votes)
                    batch.append(votes)
        if judge_limit:
            if len(batch) < 3:
                continue
            random.shuffle(batch)
        # Round robin keeps three independent votes even when a judge batch is cut short.
        result.extend(v for row in zip_longest(*batch) for v in row if v)
        if judge_limit and len(result) >= judge_limit:
            break
    return result[:judge_limit] if len(contributors) >= 3 else []
