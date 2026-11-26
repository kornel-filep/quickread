"""Semantic memory of sent stories (specs/007-semantic-memory): Titan embeddings in an S3 Vectors index.

Every story in a sent digest is remembered; the daily run drops candidates that tell a story sent in the last
30 days, and the chat searches the memory for "what happened with X this week?".
"""

import json
import logging
import os
import time

import boto3
from botocore.config import Config

from quickread.collect import url_hash

EMBED_MODEL = "amazon.titan-embed-text-v2:0"
DIMENSION = 1024
INDEX = "stories"
# Cosine distance at or under which two articles tell the same story. Calibrated on evals/golden/dedup.jsonl with
# Titan V2 (2026-11-26): same-story pairs 0.05-0.28, different stories 0.30 and up (the closest: the next release of
# the same product). A dropped real story is worse than a repeat, so the cut sits below the gap, not in it.
REPEAT_DISTANCE = 0.28
REPEAT_DAYS = 30
MAX_DAYS = 90  # how far back search looks, as long as links are remembered (digest.SEEN_DAYS)
MAX_ERRORS = 3  # after this many failures in one run the memory counts as down; the rest is kept unchecked
SEARCH_RESULTS = 8
_CONFIG = Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2})

log = logging.getLogger(__name__)


def _bedrock():
    return boto3.client(
        "bedrock-runtime", region_name=os.environ.get("BEDROCK_REGION") or os.environ.get("AWS_REGION"), config=_CONFIG
    )


def _vectors():
    return boto3.client("s3vectors", config=_CONFIG)


def embed(text):
    resp = _bedrock().invoke_model(
        modelId=EMBED_MODEL,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({"inputText": text[:8000], "dimensions": DIMENSION, "normalize": True}),
    )
    return json.loads(resp["body"].read())["embedding"]


def nearest(vector, days, top_k=1):
    """Stored stories sent in the last `days`, nearest first: [{"distance", "metadata"}]."""
    resp = _vectors().query_vectors(
        vectorBucketName=os.environ["MEMORY_BUCKET"],
        indexName=INDEX,
        queryVector={"float32": vector},
        topK=top_k,
        filter={"sent_at": {"$gte": int(time.time()) - days * 86400}},
        returnMetadata=True,
        returnDistance=True,
    )
    return [{"distance": v["distance"], "metadata": v.get("metadata") or {}} for v in resp["vectors"]]


def drop_repeats(candidates):
    """-> (kept, repeats, vectors, errors). Never raises: a candidate that cannot be checked is kept."""
    kept, repeats, vectors, errors = [], [], {}, 0
    for i, c in enumerate(candidates):
        if errors >= MAX_ERRORS:
            kept.extend(candidates[i:])
            break
        try:
            vectors[c["url"]] = v = embed(f"{c['title']}\n{c['excerpt']}")
            hit = nearest(v, REPEAT_DAYS)
        except Exception:  # noqa: BLE001 - a memory failure must never cost the digest (FR-003)
            log.exception("memory check failed for %s", c["url"])
            errors += 1
            kept.append(c)
            continue
        if hit and hit[0]["distance"] <= REPEAT_DISTANCE:
            repeats.append({**c, "repeat_of": hit[0]["metadata"].get("url")})
        else:
            kept.append(c)
    return kept, repeats, vectors, errors


def remember(items, vectors, day):
    """Store every sent digest item. Items whose candidate was never embedded are embedded from title + summary.

    shortcut: vectors are never deleted, searches filter on sent_at instead (S3 Vectors has no TTL; ~2 MB a
    month). Add a list-and-delete sweep if storage ever matters.
    """
    now = int(time.time())
    entries = [
        {
            "key": url_hash(it["url"]),
            "data": {"float32": vectors.get(it["url"]) or embed(f"{it['title']}\n{it['summary']}")},
            "metadata": {"sent_at": now, "day": day, **{k: it.get(k, "") for k in ("url", "title", "source", "summary")}},
        }
        for it in items
    ]
    if entries:  # a digest has at most 15 items; PutVectors takes 500
        _vectors().put_vectors(vectorBucketName=os.environ["MEMORY_BUCKET"], indexName=INDEX, vectors=entries)


def search(query, days=7):
    """Up to SEARCH_RESULTS stories sent in the last `days` (the caller keeps it within MAX_DAYS), nearest first."""
    hits = nearest(embed(query), days, top_k=SEARCH_RESULTS)
    return [{k: h["metadata"].get(k, "") for k in ("day", "title", "url", "source", "summary")} for h in hits]
