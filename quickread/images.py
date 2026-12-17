"""Article pictures for the digest page (specs/012-article-pictures).

Picture URLs come from untrusted feeds and pages. They are fetched only through collect.fetch (public addresses,
timeout, 2 MB cap), kept only when the bytes are JPEG, PNG, GIF or WebP, stored in the private audio bucket, and
never shown to the model.
"""

import logging
import os
import re
import time
from urllib.parse import urljoin

import boto3

from quickread import collect, readers

log = logging.getLogger()
BUDGET_SECONDS = 20  # no new fetch starts after this; worst case adds one page + one picture fetch (2 x TIMEOUT)
ACCEPT = "image/webp, image/jpeg, image/png, image/gif"
_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


def og_image(html, page_url):
    """The page's og:image (or twitter:image) as an absolute http(s) URL, else None."""
    for tag in _META.findall(html or ""):
        attrs = {k.lower(): a or b for k, a, b in _ATTR.findall(tag)}
        if (attrs.get("property") or attrs.get("name") or "").lower() in ("og:image", "twitter:image", "twitter:image:src"):
            return collect.web_url(urljoin(page_url, attrs.get("content", "")))
    return None


def sniff(data):
    """(extension, Content-Type) for JPEG, PNG, GIF or WebP bytes, else None. SVG and anything else are refused."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg", "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "image/png"
    if data[:4] == b"GIF8":
        return "gif", "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


def attach(items, candidates, day, s3=None, budget=BUDGET_SECONDS):
    """Store a picture for each digest item in the audio bucket and set item["image"] to its key.

    The candidate's feed picture first, else the article's og:image. Returns how many were stored; a story whose
    picture is missing, too big, not an image or fails in any way just has none (FR-008).
    """
    by_url = {c["url"]: c for c in candidates}
    deadline, stored = time.monotonic() + budget, 0
    for n, it in enumerate(items):
        if time.monotonic() > deadline:
            log.info("picture budget spent after %d of %d stories", n, len(items))
            break
        try:
            src = (by_url.get(it["url"]) or {}).get("image")
            if not src:
                src = og_image(collect.fetch(it["url"], "text/html").decode("utf-8", "replace"), it["url"])
            if not src:
                continue
            data = collect.fetch(src, ACCEPT)
            kind = sniff(data)
            if not kind:
                continue
            key = f"images/{readers.current()}/{day}/{n}.{kind[0]}"
            s3 = s3 or boto3.client("s3")
            s3.put_object(Bucket=os.environ["AUDIO_BUCKET"], Key=key, Body=data, ContentType=kind[1])
            it["image"] = key
            stored += 1
        except Exception as e:  # noqa: BLE001 - a missing picture never costs the digest (FR-008)
            log.warning("no picture for story %d: %s", n, type(e).__name__)
    return stored
