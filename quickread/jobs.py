"""One shared collection of public news, one independent asynchronous job per reader."""

import gzip
import json
import logging
import os
from datetime import UTC, datetime

import boto3

from quickread import accounts, collect, digest, obs

SNAPSHOT = "feeds/current.json.gz"


def eligible(account):
    return account.get("status") == "active" and account["ready"] and not account.get("synthetic")


def enqueue(uid, day):
    boto3.client("lambda").invoke(
        FunctionName=os.environ["DAILY_FUNCTION"],
        InvocationType="Event",
        Payload=json.dumps({"reader": uid, "day": day}).encode(),
    )


def dispatch(event, context=None):
    control = accounts.get("CONTROL", "migration")
    if not control.get("verified") or control.get("paused"):
        return {"status": "closed"}
    day = digest.today()
    items, errors = collect.collect(json.loads(os.environ["FEEDS"]), covered=None)
    if not items and errors:
        raise RuntimeError("No news sources available")
    snapshot = {"items": items, "errors": len(errors), "at": accounts.now()}
    boto3.client("s3").put_object(
        Bucket=os.environ["AUDIO_BUCKET"], Key=SNAPSHOT, Body=gzip.compress(json.dumps(snapshot, ensure_ascii=False).encode())
    )
    if event.get("refresh"):
        return {"articles": len(items)}
    queued = failures = 0
    for account in accounts.rows("ACCOUNT"):
        if eligible(account):
            try:
                enqueue(account["sk"], day)
                queued += 1
            except Exception as exc:
                logging.error("Digest submission failed (%s)", type(exc).__name__)
                failures += 1
    obs.emf({"Queued": queued, "QueueFailures": failures})
    if failures:
        raise RuntimeError("Some submissions failed")
    return {"queued": queued}


def articles(sources, covered=()):
    obj = boto3.client("s3").get_object(Bucket=os.environ["AUDIO_BUCKET"], Key=SNAPSHOT)
    snapshot = json.loads(gzip.decompress(obj["Body"].read()))
    if accounts.now() - snapshot["at"] > 26 * 3600:
        raise RuntimeError("Collection expired")
    cutoff = datetime.now(UTC) - collect.MAX_AGE
    items = [
        it
        for it in snapshot["items"]
        if (sources == "both" or it.get("lang", "en") == sources)
        and (not it["published"] or datetime.fromisoformat(it["published"]) >= cutoff or it["url"] in covered)
    ]
    return items, snapshot["errors"]
