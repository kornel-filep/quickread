"""Collect candidate articles from RSS/Atom feeds."""

import calendar
import hashlib
import html
import ipaddress
import re
import socket
import urllib.request
from collections import Counter
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser

MAX_BYTES = 2_000_000
TIMEOUT = 10
MAX_AGE = timedelta(days=3)
EXCERPT_CHARS = 1000
USER_AGENT = "QuickRead/0.1 (personal news digest)"
TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|ref|ref_src|cmpid|_hsenc|_hsmi)$", re.I)
EN_WORDS = set(
    "the an and or but of to in on at by for with from as is are was were been has have had "
    "it its this that these those will would can could should not no new how what why who when "
    "after over into about than more most says said".split()
)


def check_public(url):
    """Refuse non-http(s) URLs and hosts that resolve to private, loopback or link-local addresses.

    Article links come from untrusted feeds; without this a feed could point the agent at internal endpoints.
    shortcut: the check and the connection resolve DNS separately (rebinding window); pin the IP if that ever matters.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not an http(s) URL: {url}")
    for info in socket.getaddrinfo(parts.hostname, parts.port or 443, proto=socket.IPPROTO_TCP):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError(f"refusing non-public address for {parts.hostname}")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_CheckedRedirects)


def fetch(url, accept="*/*"):
    """GET a public http(s) URL with a timeout and a size cap. Returns bytes."""
    check_public(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})  # noqa: S310 - check_public allows http(s) only
    with _opener.open(req, timeout=TIMEOUT) as resp:
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"response over {MAX_BYTES} bytes: {url}")
    return data


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "template"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(html):
    p = _Text()
    p.feed(html or "")
    p.close()
    return re.sub(r"\s+", " ", " ".join(p.parts)).strip()


def normalize_url(url):
    """Canonical form for dedupe: http(s) only, lower-case host, no fragment or tracking params."""
    parts = urlsplit((url or "").strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k)])
    netloc = parts.hostname.lower() + (f":{parts.port}" if parts.port else "")
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", query, ""))


def web_url(url):
    """`url` HTML-unescaped and trimmed if it is http(s), else None."""
    url = html.unescape((url or "").strip())
    return url if re.match(r"https?://", url, re.I) else None


_IMG = re.compile(r"""<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)""", re.I)


def entry_image(e):
    """The entry's picture URL (specs/012-article-pictures FR-001): media:content, media:thumbnail, an image
    enclosure, then the first <img> in its HTML. Media without a type counts; the bytes are checked when stored."""
    for m in e.get("media_content") or []:
        if (m.get("medium") or m.get("type") or "image").startswith("image") and web_url(m.get("url")):
            return web_url(m.get("url"))
    for m in e.get("media_thumbnail") or []:
        if web_url(m.get("url")):
            return web_url(m.get("url"))
    for enc in e.get("enclosures") or []:
        if (enc.get("type") or "").startswith("image/") and web_url(enc.get("href")):
            return web_url(enc.get("href"))
    found = _IMG.search((e.get("summary") or "") + "".join(c.get("value", "") for c in e.get("content") or []))
    return web_url(found[1]) if found else None


def url_hash(url):
    return hashlib.sha256(url.encode()).hexdigest()


def is_english(text):
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < 6:
        return text.isascii()
    return sum(w in EN_WORDS for w in words) / len(words) >= 0.08


def parse_feed(data, source):
    """Feed bytes -> list of candidate dicts. Entries without a usable link are dropped."""
    feed = feedparser.parse(data)
    if feed.bozo and not feed.entries:
        raise ValueError(f"unreadable feed {source}: {feed.get('bozo_exception')}")
    items = []
    for e in feed.entries:
        url = normalize_url(e.get("link"))
        title = html_to_text(e.get("title", ""))
        if not url or not title:
            continue
        when = max(filter(None, (e.get("published_parsed"), dict.get(e, "updated_parsed"))), default=None)
        published = datetime.fromtimestamp(calendar.timegm(when), UTC) if when else None
        summary = e.get("summary") or (e.get("content") or [{}])[0].get("value", "")
        items.append(
            {
                "url": url,
                "title": title[:300],
                "source": source,
                "published": published.isoformat() if published else None,
                "excerpt": html_to_text(summary)[:EXCERPT_CHARS],
                "image": entry_image(e),
            }
        )
    seen = Counter(it["image"] for it in items if it["image"])
    for it in items:  # the same picture on several entries is a logo or placeholder (FR-002)
        if seen[it["image"]] > 1:
            it["image"] = None
    return items


def collect(feeds, now=None, *, covered=()):
    """Fetch every feed; return (candidates, errors). One bad feed never stops the run."""
    now = now or datetime.now(UTC)
    seen, items, errors = set(), [], []
    for feed_url in feeds:
        try:
            entries = parse_feed(
                fetch(feed_url, "application/rss+xml, application/atom+xml, application/xml, text/xml"), feed_url
            )
        except Exception as e:  # noqa: BLE001 - any feed failure is logged and skipped (FR-002)
            errors.append(f"{feed_url}: {e}")
            continue
        for it in entries:
            published = datetime.fromisoformat(it["published"]) if it["published"] else None
            if covered is not None and published and now - published > MAX_AGE and it["url"] not in covered:
                continue
            if it["url"] in seen or not is_english(f"{it['title']} {it['excerpt']}"):
                continue
            seen.add(it["url"])
            items.append(it)
    return items, errors
