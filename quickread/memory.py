"""Semantic memory of sent stories (specs/007-semantic-memory): Titan embeddings in an S3 Vectors index.

Every story in a sent digest is remembered; the daily run retrieves candidates for comparison, and the chat searches the memory for "what happened with X this week?".
"""

import json
import logging
import os
import time

import boto3
from botocore.config import Config

from quickread import readers
from quickread.collect import url_hash

EMBED_MODEL = "amazon.titan-embed-text-v2:0"
DIMENSION = 1024
INDEX = "stories"
# Cosine distance at or under which two articles tell the same story. Calibrated on evals/golden/dedup.jsonl with
# Titan V2 (2026-11-26): same-story pairs 0.05-0.28, different stories 0.30 and up (the closest: the next release of
# the same product). A dropped real story is worse than a repeat, so the cut sits below the gap, not in it.
REPEAT_DISTANCE = 0.28
RELATED_DISTANCE = 0.45  # Retrieval only. The golden dedup gate still measures the original Titan threshold.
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
        filter={"$and": [{"reader": {"$eq": readers.current()}}, {"sent_at": {"$gte": int(time.time()) - days * 86400}}]},
        returnMetadata=True,
        returnDistance=True,
    )
    return [
        {"distance": v["distance"], "metadata": v.get("metadata") or {}}
        for v in resp["vectors"]
        if v.get("metadata", {}).get("reader") == readers.current()
    ]


def related(candidates):
    """Return possible matches. Distance alone cannot establish a repeat."""
    matches, vectors, errors = {}, {}, 0
    deadline = time.monotonic() + 120
    for c in candidates:
        if time.monotonic() >= deadline:
            errors += 1
            break
        if errors >= MAX_ERRORS:
            break
        try:
            vectors[c["url"]] = v = embed(f"{c['title']}\n{c['excerpt']}")
            hits = nearest(v, MAX_DAYS, top_k=3)
            matches[c["url"]] = [h["metadata"] for h in hits if h["distance"] <= RELATED_DISTANCE]
        except Exception:  # noqa: BLE001 - keep unchecked candidates when memory fails
            log.warning("memory check failed")
            errors += 1
    return matches, vectors, errors


def remember(items, vectors, day):
    """Store every sent digest item. Items whose candidate was never embedded are embedded from title + summary."""
    now = int(time.time())
    entries = [
        {
            "key": readers.current() + "/" + url_hash(it["url"]),
            "data": {"float32": vectors.get(it["url"]) or embed(f"{it['title']}\n{it['summary']}")},
            "metadata": {
                "reader": readers.current(),
                "sent_at": now,
                "day": day,
                **{k: it.get(k, "") for k in ("url", "title", "source", "summary")},
            },
        }
        for it in items
    ]
    if entries:  # a digest has at most 25 items; PutVectors takes 500
        _vectors().put_vectors(vectorBucketName=os.environ["MEMORY_BUCKET"], indexName=INDEX, vectors=entries)


def search(query, days=7):
    """Up to SEARCH_RESULTS stories sent in the last `days` (the caller keeps it within MAX_DAYS), nearest first."""
    hits = nearest(embed(query), days, top_k=SEARCH_RESULTS)
    return [{k: h["metadata"].get(k, "") for k in ("day", "title", "url", "source", "summary")} for h in hits]
