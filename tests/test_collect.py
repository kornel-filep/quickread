from pathlib import Path

import pytest
from conftest import NOW

from quickread import collect

FIX = Path(__file__).parent / "fixtures"


def fake_fetch(url, accept="*/*"):
    if "tech" in url:
        return (FIX / "tech.xml").read_bytes()
    if "space" in url:
        return (FIX / "space.xml").read_bytes()
    raise TimeoutError("feed down")


@pytest.mark.parametrize(
    "raw,want",
    [
        ("https://News.Example/a?utm_source=x&id=3#frag", "https://news.example/a?id=3"),
        ("http://example.com", "http://example.com/"),
        ("https://example.com/p?fbclid=1&gclid=2", "https://example.com/p"),
        ("https://[2606:4700:4700::1111]:443/news", "https://[2606:4700:4700::1111]:443/news"),
        ("https://[invalid/news", None),
        ("javascript:alert(1)", None),
        ("ftp://example.com/x", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_url(raw, want):
    assert collect.normalize_url(raw) == want


@pytest.mark.parametrize(
    "text,english",
    [
        ("The Rust team has published the roadmap for the next edition of the language", True),
        ("Die neue Version der Programmiersprache bringt schnellere Kompilierung und bessere Fehlermeldungen", False),
        ("El nuevo cohete despegó con éxito desde la base y alcanzó la órbita prevista", False),
        ("A kormány bejelentette, hogy jövőre új adórendszert vezet be az országban", False),
        ("Rust 2.0 released", True),
        ("Új verzió", False),
    ],
)
def test_is_english(text, english):
    assert collect.is_english(text) is english


def test_html_to_text_drops_scripts():
    assert collect.html_to_text("<p>Hi <b>there</b></p><script>alert(1)</script><style>p{}</style>") == "Hi there"


def test_collect_filters_and_dedupes(monkeypatch):
    monkeypatch.setattr(collect, "fetch", fake_fetch)
    items, errors = collect.collect(["https://f/tech.xml", "https://f/space.xml", "https://f/down.xml"], now=NOW)
    urls = [i["url"] for i in items]
    assert urls == [
        "https://news.example/rust-2",  # tracking param stripped
        "https://news.example/crypto-rust",
        "https://news.example/chef",
        "https://space.example/starship-refuel",  # fragment stripped; duplicate rust-2 from this feed dropped
    ]
    assert errors == ["f: TimeoutError"]
    assert items[0]["excerpt"].startswith("The Rust core team")  # HTML stripped


def test_unreadable_feed_is_an_error(monkeypatch):
    monkeypatch.setattr(collect, "fetch", lambda url, accept="": b"\x00not xml at all")
    items, errors = collect.collect(["https://f/bad.xml"], now=NOW)
    assert items == [] and len(errors) == 1


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/",
        "http://[::1]/",
        "http://localhost:8080/",
    ],
)
def test_fetch_refuses_non_public_targets(url):
    with pytest.raises(ValueError):
        collect.fetch(url)


def test_redirects_are_checked():
    import urllib.request

    handler = collect._CheckedRedirects()
    req = urllib.request.Request("https://example.com/")
    with pytest.raises(ValueError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://169.254.169.254/")


def test_recent_revision_survives_old_publication_date(monkeypatch):
    atom = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Rust correction</title>
    <link href="https://eval.example/a"/><published>2020-01-01T00:00:00Z</published>
    <updated>{NOW.isoformat()}</updated></entry></feed>"""
    monkeypatch.setattr(collect, "fetch", lambda *args: atom.encode())
    items, errors = collect.collect(["https://eval.example/feed"], now=NOW)
    assert not errors and items[0]["url"] == "https://eval.example/a"


def test_old_feed_entry_can_revise_an_active_story(monkeypatch):
    known = "https://eval.example/a"
    atom = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Rust correction</title>
    <link href="{known}"/><published>2020-01-01T00:00:00Z</published></entry>
    <entry><title>Unrelated</title><link href="https://eval.example/b"/><published>2020-01-01T00:00:00Z</published></entry></feed>"""
    monkeypatch.setattr(collect, "fetch", lambda *args: atom.encode())
    items, errors = collect.collect(["https://eval.example/feed"], now=NOW, covered={known})
    assert not errors and [it["url"] for it in items] == [known]


def test_public_feed_snapshot_keeps_reporting_link_but_no_feed_tokens(monkeypatch):
    monkeypatch.setattr(collect, "fetch", fake_fetch)
    items, errors = collect.collect(
        ["https://feeds.example/secret-marker/tech.xml?key=private-marker", "https://feeds.example/down.xml?key=private-marker"],
        now=NOW,
    )
    assert items and errors
    assert "private-marker" not in repr((items, errors)) and "secret-marker" not in repr(items)
    assert items[0]["source"] == "feeds.example"
    assert items[0]["url"] == "https://news.example/rust-2"


def test_invalid_or_oversized_link_cannot_remove_other_articles():
    links = ["https://news.example:bad/one", "https://news.example/" + "a" * 10000, "https://news.example/good"]
    data = (
        "<rss><channel>" + "".join(f"<item><title>A story</title><link>{url}</link></item>" for url in links) + "</channel></rss>"
    )
    items = collect.parse_feed(data.encode(), "news.example")
    assert [it["url"] for it in items] == [links[-1]]
