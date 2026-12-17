from conftest import EMAIL, SENDER, sent_emails

from quickread import digest as dg

TOPICS = [
    {"name": "Rust", "kind": "interest", "keywords": ["rust"], "weight": 2},
    {"name": "Crypto", "kind": "not_interested", "keywords": ["crypto"], "weight": 2},
]
CANDS = [
    {"url": "https://a.example/1", "title": "Rust 2.0", "source": "feed", "excerpt": "Rust news", "topics": ["Rust"]},
    {"url": "https://a.example/2", "title": "Rust in the kernel", "source": "feed", "excerpt": "More Rust", "topics": ["Rust"]},
]


def item(url="https://a.example/1", summary="It shipped.", reason="You follow Rust.", **kw):
    return {"url": url, "summary": summary, "reason": reason, "topic": "Rust", **kw}


def test_valid_digest_takes_title_from_candidate():
    d, errors = dg.validate({"intro": "Hi", "items": [item(title="FAKE TITLE", excerpt="FAKE")]}, CANDS, TOPICS)
    assert errors == [] and d["items"][0]["title"] == "Rust 2.0" and d["fallback"] is False
    assert d["items"][0]["excerpt"] == "Rust news"  # the live judge reads what the agent saw (specs/007)


def test_rejections():
    cases = {
        "unknown url": [item(url="https://evil.example/")],
        "duplicate": [item(), item()],
        "empty summary": [item(summary="")],
        "long reason": [item(reason="x" * 201)],
        "five sentences": [item(summary="One. Two. Three. Four. Five.")],
        "non-interest in summary": [item(summary="Great for crypto traders.")],
        "not an object": ["https://a.example/1"],
    }
    for name, items in cases.items():
        d, errors = dg.validate({"intro": "", "items": items}, CANDS, TOPICS)
        assert d is None and errors, name
    assert dg.validate({"items": []}, CANDS, TOPICS)[0] is None
    assert dg.validate({"items": [item()] * 26}, CANDS, TOPICS)[0] is None
    assert dg.validate("not a dict", CANDS, TOPICS)[0] is None


def test_render_escapes_everything():
    d, _ = dg.validate(
        {"intro": "<b>hi</b>", "items": [item(summary="<script>alert(1)</script>", reason="<img src=x onerror=1>")]},
        CANDS,
        TOPICS,
    )
    subject, html, text = dg.render(d, "2026-11-26")
    assert subject == "QuickRead 2026-11-26: 1 pick"
    assert "<script>" not in html and "<img" not in html and "&lt;script&gt;" in html
    assert "<script>alert(1)</script>" in text  # plain text part is not HTML


def test_render_audio_link_or_notice():
    d, _ = dg.validate({"intro": "hi", "items": [item()]}, CANDS, TOPICS)
    link = "https://web.example/digest/2026-11-26"
    _, html, text = dg.render(d, "2026-11-26", listen=link)
    assert f'href="{link}"' in html and f"Listen to today's digest: {link}" in text
    _, html, text = dg.render(d, "2026-11-26", audio_failed=True)
    assert "audio version is unavailable" in html and "audio version is unavailable" in text and "Listen" not in text
    _, html, text = dg.render(d, "2026-11-26")
    assert "audio" not in html and "Listen" not in text
    _, html, text = dg.render({**d, "audio_stories": ["<b>Rust</b> 2.0", "Starship"]}, "2026-11-26", listen=link)
    assert "deep dive" in html and "&lt;b&gt;Rust&lt;/b&gt; 2.0 · Starship" in html
    assert f"Listen to today's deep dive (<b>Rust</b> 2.0; Starship): {link}" in text


def test_fallback_lists_top_candidates():
    d = dg.fallback(CANDS * 10, "timeout")
    assert d["fallback"] and len(d["items"]) == 10 and "timeout" not in d["intro"] and "top matches" in d["intro"]


def test_store_once_per_day_and_sent_markers(aws):
    d = dg.fallback(CANDS, "x")
    assert dg.store("2026-11-26", d) is True
    assert dg.store("2026-11-26", d) is False
    assert dg.get("2026-11-26")["items"][0]["url"] == "https://a.example/1"
    assert dg.recent_days() == ["2026-11-26"]
    urls = {it["url"] for it in d["items"]}
    assert dg.already_sent([*urls, "https://a.example/unseen"]) == urls
    assert not dg.store("2026-11-26", {"items": [{"url": "https://a.example/unseen"}]})
    assert not dg.already_sent(["https://a.example/unseen"])


def test_send(aws, monkeypatch):
    client = dg.boto3.client

    def ses(service, **kw):
        assert service == "ses" and kw["config"].retries["total_max_attempts"] == 1
        return client(service, **kw)

    monkeypatch.setattr(dg.boto3, "client", ses)
    dg.send(EMAIL, "subj", "<p>x</p>", "x")
    [msg] = sent_emails()
    assert msg.destinations["ToAddresses"] == [EMAIL] and msg.source == SENDER and msg.subject == "subj"


def test_render_rating_links_only_when_given():
    d, _ = dg.validate({"intro": "hi", "items": [item()]}, CANDS, TOPICS)
    _, html, text = dg.render(d, "2026-11-26")
    assert "Useful" not in html and "Useful" not in text
    _, html, text = dg.render(d, "2026-11-26", lambda i, r: f"https://w.example/rate/{i}/{r}?a=1&b=2")
    assert 'href="https://w.example/rate/0/up?a=1&amp;b=2">👍 Useful' in html
    assert 'href="https://w.example/rate/0/down?a=1&amp;b=2">👎 Not for me' in html
    assert "👍 Useful: https://w.example/rate/0/up?a=1&b=2" in text


def test_briefing_only_includes_the_lead_summary():
    d = dg.fallback(CANDS, "timeout")
    lead = d["items"][0]
    lead.update(summary="Full lead", reason="Private reason")
    d["items"] = [lead, dict(lead, title="Other story", summary="Other summary", source="Source B")]
    _, html, text = dg.render(d, "2026-11-26", lambda i, r: f"https://w.example/{i}/{r}")
    for part in (html, text):
        assert "Full lead" in part and "Other story" in part and "Source B" in part
        assert "Other summary" not in part and "Private reason" not in part
        assert "https://w.example/1/up" in part


def test_supporting_links_come_only_from_eligible_candidates():
    other = CANDS[1]["url"]

    def validate(links):
        return dg.validate({"items": [item(supporting=links)]}, CANDS, TOPICS)[0]

    assert validate(["https://invented.example"]) is None
    assert validate([CANDS[0]["url"]]) is None
    assert validate([{}]) is None
    d = validate([other])
    assert d["items"][0]["sources"] == [{"url": other, "title": "Rust in the kernel"}]
    assert dg.validate(d, CANDS, TOPICS)[0] == d
