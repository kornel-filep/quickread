"""Collect candidate articles from RSS/Atom feeds."""

import calendar
import hashlib
import html
import http.client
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
USER_AGENT = "QuickRead/0.1 (private news digest)"
HUNGARIAN = {"https://telex.hu/rss", "https://hvg.hu/rss", "https://24.hu/feed/"}
HU_WORDS = set(
    "a az és vagy de hogy egy mint ez azt is volt nem már még csak lesz van új szerint után két pedig több között".split()
)
TRACKING = re.compile(r"^(utm_.*|fbclid|gclid|mc_cid|mc_eid|ref|ref_src|cmpid|_hsenc|_hsmi)$", re.I)
EN_WORDS = set(
    "the an and or but of to in on at by for with from as is are was were been has have had "
    "it its this that these those will would can could should not no new how what why who when "
    "after over into about than more most says said".split()
)


def check_public(url):
    """Validate the initial URL and each redirect before it reaches the transport."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None or "\\" in parts.netloc:
        raise ValueError(f"not an http(s) URL: {url}")
    _addresses(parts.hostname, parts.port or 443)


def _addresses(host, port):
    addresses = [ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError("Non-public article address")
    return addresses


def _connect(address, timeout, source):
    # Revalidate at connect time and pass only an IP literal. TLS still verifies the original hostname.
    host, port = address
    for ip in _addresses(host, port):
        try:
            return socket.create_connection((str(ip), port), timeout, source)
        except OSError:
            continue
    raise OSError("Article connection failed")


class _PublicHTTP(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    def http_open(self, req):
        def connection(host, **kwargs):
            cls = http.client.HTTPSConnection if req.type == "https" else http.client.HTTPConnection
            conn = cls(host, **kwargs)
            conn._create_connection = _connect
            return conn

        return self.do_open(connection, req)

    https_open = http_open


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _PublicHTTP(), _CheckedRedirects)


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
    try:
        parts = urlsplit((url or "").strip())
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username is not None or "\\" in parts.netloc:
        return None
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k)])
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    netloc = host + (f":{port}" if port is not None else "")
    link = urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", query, ""))
    return link if len(link.encode()) <= 2048 else None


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


def hungarian(text):
    words = re.findall(r"[^\W\d_]+", text.lower())
    return bool(re.search("[őű]", text, re.I) or (sum(w in HU_WORDS for w in words) >= 2 and re.search("[áéíóöúü]", text, re.I)))


_AUDIO_WORDS = EN_WORDS | set(
    "you your we our they their them she he her his here there now today tomorrow yesterday just also so "
    "but still each much first next last before since during under while down up through between may might did do does "
    "gets makes includes adds brings starts takes shows means comes opens ends launches uses goes needs".split()
)


def english_audio(text):
    """Reject foreign sentences and untrusted links even inside an otherwise English script."""
    for part in re.split(r"(?<=[.!?])\s+|\n", text):
        if not part.strip():
            continue
        if re.search(
            r"https?://|www\.|[őű]|\b(?:helyesbítés|vagy|hogy|megjelent|magyarul|hírek|frissítés|igen|nem|szia|köszönöm|indult|indul|rakéta|az|egy|ma|itt|lesz|szerint|csak)\b",
            part,
            re.I,
        ):
            return False
        part = re.sub(r"(?:[\w-]+\.)+[a-z]{2,}(?: \(\d{4}-\d\d-\d\d\))?:", "", part, flags=re.I)
        words = re.findall(r"[^\W\d_]+", part.lower())
        if len(words) < 6:
            if not re.sub("[ ·—–’“”]", " ", part).isascii():
                return False
        elif not any(w in _AUDIO_WORDS for w in words) or hungarian(part):
            return False
    return True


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
        source = ""
        try:
            source = urlsplit(feed_url).hostname or ""
            entries = parse_feed(fetch(feed_url, "application/rss+xml, application/atom+xml, application/xml, text/xml"), source)
        except Exception as e:  # noqa: BLE001 - keep other feeds. Do not copy feed paths or query strings.
            errors.append(f"{source}: {type(e).__name__}")
            continue
        for it in entries:
            published = datetime.fromisoformat(it["published"]) if it["published"] else None
            if covered is not None and published and now - published > MAX_AGE and it["url"] not in covered:
                continue
            text = f"{it['title']} {it['excerpt']}"
            if feed_url in HUNGARIAN:
                if not hungarian(text):
                    continue
                it["lang"] = "hu"
            elif not is_english(text):
                continue
            if it["url"] in seen:
                continue
            seen.add(it["url"])
            items.append(it)
    return items, errors
