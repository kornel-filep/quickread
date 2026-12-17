"""Topic catalogue: topics, their change history and undo, in one DynamoDB table."""

import os
import re
import secrets
import unicodedata
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

from quickread.readers import partition

KINDS = ("interest", "not_interested")


class TopicError(ValueError):
    """A change was refused; the message is safe to show to the agent and the owner."""


def table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def topic_id(name):
    return re.sub(r"[\W_]+", "-", unicodedata.normalize("NFC", name.lower())).strip("-")


def _clean(item):
    """DynamoDB item -> plain topic dict (Decimals to int, keys dropped)."""
    return {
        "id": item["sk"],
        "name": item["name"],
        "category": item["category"],
        "kind": item["kind"],
        "keywords": list(item["keywords"]),
        "weight": int(item["weight"]),
        "version": int(item["version"]),
        "updated_at": item["updated_at"],
    }


def validate(t):
    """Validate and normalise a topic dict in place (data-model.md Topic)."""
    name = str(t.get("name", "")).strip()
    category = str(t.get("category", "")).strip()
    if not 1 <= len(name) <= 60 or not topic_id(name):
        raise TopicError("name must be 1-60 characters and contain a letter or digit")
    if not 1 <= len(category) <= 40:
        raise TopicError("category must be 1-40 characters")
    if t.get("kind") not in KINDS:
        raise TopicError(f"kind must be one of {KINDS}")
    keywords = t.get("keywords")
    if not isinstance(keywords, list) or not 1 <= len(keywords) <= 20:
        raise TopicError("keywords must be a list of 1-20 strings")
    keywords = sorted({str(k).strip().lower() for k in keywords})
    if any(not 2 <= len(k) <= 40 for k in keywords):
        raise TopicError("each keyword must be 2-40 characters")
    weight = t.get("weight", 2)
    if isinstance(weight, bool) or not isinstance(weight, int) or not 1 <= weight <= 3:
        raise TopicError("weight must be an integer 1-3")
    t.update(name=name, category=category, keywords=keywords, weight=weight)
    return t


def list_topics():
    resp = table().query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": partition("TOPIC")})
    items = resp["Items"]
    # shortcut: no pagination, a 1 MB page holds thousands of topics; paginate if a catalogue ever gets that big.
    return ordered(items)


def ordered(items):
    return sorted((_clean(i) for i in items), key=lambda t: (t["category"].lower(), t["name"].lower()))


def get_topic(tid):
    item = table().get_item(Key={"pk": partition("TOPIC"), "sk": tid}).get("Item")
    return _clean(item) if item else None


def history(limit=20):
    resp = table().query(
        KeyConditionExpression="pk = :p",
        ExpressionAttributeValues={":p": partition("HISTORY")},
        ScanIndexForward=False,
        Limit=limit,
    )
    return resp["Items"]


def _history_put(action, tid, before, after):
    # microseconds keep entries in write order; the suffix only breaks exact ties
    sk = f"{datetime.now(UTC).isoformat(timespec='microseconds')}#{secrets.token_hex(4)}"
    item = {"pk": partition("HISTORY"), "sk": sk, "topic_id": tid, "action": action, "undone": False}
    if before:
        item["before"] = before
    if after:
        item["after"] = after
    return {"Put": {"TableName": table().name, "Item": item}}


def _topic_put(t, expect_version):
    """Put for a topic, conditioned on the version we read (None = must not exist)."""
    item = {
        "pk": partition("TOPIC"),
        "sk": t["id"],
        **{k: t[k] for k in ("name", "category", "kind", "keywords", "weight", "version", "updated_at")},
    }
    put = {"TableName": table().name, "Item": item}
    if expect_version is None:
        put["ConditionExpression"] = "attribute_not_exists(sk)"
    else:
        put["ConditionExpression"] = "version = :v"
        put["ExpressionAttributeValues"] = {":v": expect_version}
    return {"Put": put}


def _topic_delete(tid, expect_version):
    return {
        "Delete": {
            "TableName": table().name,
            "Key": {"pk": partition("TOPIC"), "sk": tid},
            "ConditionExpression": "version = :v",
            "ExpressionAttributeValues": {":v": expect_version},
        }
    }


def _transact(ops, conflict_msg):
    try:
        table().meta.client.transact_write_items(TransactItems=ops)
    except ClientError as e:
        if e.response["Error"]["Code"] == "TransactionCanceledException":
            raise TopicError(conflict_msg) from e
        raise


def add_topic(name, category, kind, keywords, weight=2):
    t = validate({"name": name, "category": category, "kind": kind, "keywords": keywords, "weight": weight})
    t.update(id=topic_id(t["name"]), version=1, updated_at=_now())
    _transact([_topic_put(t, None), _history_put("add", t["id"], None, t)], f"topic '{t['id']}' already exists")
    return t


def update_topic(tid, **changes):
    current = get_topic(tid)
    if not current:
        raise TopicError(f"no topic '{tid}'")
    unknown = set(changes) - {"name", "category", "kind", "keywords", "weight"}
    if unknown:
        raise TopicError(f"cannot change {sorted(unknown)}")
    t = validate({**current, **changes})
    t.update(version=current["version"] + 1, updated_at=_now())
    _transact(
        [_topic_put(t, current["version"]), _history_put("update", tid, current, t)],
        f"topic '{tid}' changed meanwhile, list topics and try again",
    )
    return t


def remove_topic(tid):
    current = get_topic(tid)
    if not current:
        raise TopicError(f"no topic '{tid}'")
    _transact(
        [_topic_delete(tid, current["version"]), _history_put("remove", tid, current, None)],
        f"topic '{tid}' changed meanwhile, list topics and try again",
    )
    return current


def undo_last_change():
    """Revert the newest change that is not an undo and not already undone. Returns that entry."""
    last = None
    start = None
    while last is None:
        kw = {"ExclusiveStartKey": start} if start else {}
        resp = table().query(
            KeyConditionExpression="pk = :p",
            ExpressionAttributeValues={":p": partition("HISTORY")},
            ScanIndexForward=False,
            Limit=50,
            **kw,
        )
        last = next((h for h in resp["Items"] if h["action"] != "undo" and not h.get("undone")), None)
        start = resp.get("LastEvaluatedKey")
        if last is None and not start:
            raise TopicError("nothing to undo")
    tid, before, after = last["topic_id"], last.get("before"), last.get("after")
    current = get_topic(tid)
    if (current["version"] if current else None) != (int(after["version"]) if after else None):
        raise TopicError(f"topic '{tid}' changed after that change, undo it by hand")
    if before:
        restored = dict(before)  # exact prior state, version included, so older undos still line up
        op = _topic_put(restored, int(after["version"]) if after else None)
    else:
        restored = None
        op = _topic_delete(tid, int(after["version"]))
    mark = {
        "Update": {
            "TableName": table().name,
            "Key": {"pk": partition("HISTORY"), "sk": last["sk"]},
            "UpdateExpression": "SET undone = :t",
            "ConditionExpression": "undone = :f",
            "ExpressionAttributeValues": {":t": True, ":f": False},
        }
    }
    _transact([op, mark, _history_put("undo", tid, current, restored)], "the change was undone meanwhile")
    return last
