import pytest

from quickread import podcast

TOPICS = [
    {"name": "Rust", "category": "Tech", "kind": "interest", "keywords": ["rust"], "weight": 3},
    {"name": "Crypto", "category": "Finance", "kind": "not_interested", "keywords": ["bitcoin"], "weight": 2},
]
ITEMS = [
    {"url": "https://a.example/rust", "title": "Rust 1.96", "source": "s", "summary": "Faster builds.", "topic": "Rust"},
    {"url": "https://a.example/rust2", "title": "Cargo audit", "source": "s", "summary": "Audit built in.", "topic": "Rust"},
    {"url": "https://a.example/space", "title": "Starship catch", "source": "s", "summary": "Caught.", "topic": "Space"},
    {"url": "https://a.example/battery", "title": "Battery prices", "source": "s", "summary": "Cheaper.", "topic": "Energy"},
]
SOURCES = {
    "https://a.example/rust": "Rust 1.96\nBuilds are up to 15% faster on large workspaces.",
    "https://a.example/space": "Starship catch\nThe tower caught the upper stage on the 7th flight.",
}
BODY = "The Rust team shipped a release that makes large builds up to 15% faster. " * 3


def seg(url, body=BODY):
    return {"url": url, "script": body}


def script(*segments, intro="Two stories today.", outro="That's it."):
    return {"intro": intro, "segments": list(segments), "outro": outro}


def test_valid_script_takes_title_and_topic_from_the_digest():
    space = "SpaceX caught the upper stage with the tower arms on the 7th flight, a first for the program. " * 2
    clean, errors = podcast.validate(
        script(seg("https://a.example/rust"), seg("https://a.example/space", space)), ITEMS, TOPICS, SOURCES
    )
    assert errors == []
    assert [(s["title"], s["topic"]) for s in clean["segments"]] == [("Rust 1.96", "Rust"), ("Starship catch", "Space")]
    text = podcast.text(clean, "2026-11-26")
    assert text.startswith("QuickRead deep dive for Thursday, November 26. Two stories today.") and text.endswith("That's it.")


@pytest.mark.parametrize(
    "bad,error",
    [
        (None, "must be an object"),
        (script(seg("https://a.example/rust")), "2-3 entries"),
        (
            script(*(seg(u) for u in ("https://a.example/rust", "https://a.example/space", "https://a.example/battery", "x"))),
            "2-3",
        ),
        (script(seg("https://a.example/rust"), seg("https://evil.example/")), "not one of today's stories"),
        (script(seg("https://a.example/rust"), seg("https://a.example/rust2")), "must cover 2 different topics"),
        (script(seg("https://a.example/rust"), seg("https://a.example/rust")), "already covers this story"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space", "Too short.")), "150-3000 characters"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space", BODY.replace("15%", "40%"))), "numbers ['40']"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space"), intro="Visit https://x.example now."), "links"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space"), intro="Also bitcoin."), "non-interest 'Crypto'"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space"), intro=""), "intro must be"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space"), outro="x" * 301), "outro must be"),
        (script(seg("https://a.example/rust"), seg("https://a.example/space"), intro="We have 3 stories."), "intro: numbers"),
    ],
)
def test_rejections(bad, error):
    sources = {**SOURCES, "https://a.example/space": SOURCES["https://a.example/space"] + " 15%"}
    clean, errors = podcast.validate(bad, ITEMS, TOPICS, sources)
    assert clean is None and any(error in e for e in errors), errors


def test_total_length_cap(monkeypatch):
    monkeypatch.setattr(podcast, "MAX_CHARS", 300)
    _, errors = podcast.validate(script(seg("https://a.example/rust"), seg("https://a.example/battery")), ITEMS, TOPICS)
    assert any("at most 300 characters" in e for e in errors)


def test_without_sources_numbers_are_not_checked():
    # The Lambda re-validates without the article texts; the runtime already checked the numbers.
    body = BODY.replace("15%", "40%")
    clean, errors = podcast.validate(
        script(seg("https://a.example/rust", body), seg("https://a.example/space", body)), ITEMS, TOPICS
    )
    assert errors == [] and clean


def test_a_topic_repeats_only_when_the_day_has_fewer_topics():
    one_topic = [ITEMS[0], ITEMS[1]]  # a single-topic day still gets 2 stories (live: all 10 items were one topic)
    clean, _ = podcast.validate(script(seg("https://a.example/rust"), seg("https://a.example/rust2")), one_topic, TOPICS)
    assert clean and len(clean["segments"]) == 2
    _, errors = podcast.validate(script(seg("https://a.example/rust")), one_topic, TOPICS)
    assert any("2-2 entries" in e for e in errors)
    two_topics = ITEMS[:3]  # 3 segments over 2 topics: fine once both topics are covered
    urls = ("https://a.example/rust", "https://a.example/rust2", "https://a.example/space")
    clean, _ = podcast.validate(script(*(seg(u) for u in urls)), two_topics, TOPICS)
    assert clean and len(clean["segments"]) == 3
    clean, _ = podcast.validate(script(seg(ITEMS[0]["url"])), ITEMS[:1], TOPICS)  # one story: one segment
    assert clean and len(clean["segments"]) == 1


def test_topic_error_names_the_clash_and_the_unused_topics():
    # docs/bugs/podcast-topic-repeat: "must cover 3 different topics" alone made Nova resubmit the same picks
    urls = ("https://a.example/rust", "https://a.example/rust2", "https://a.example/space")
    _, errors = podcast.validate(script(*(seg(u) for u in urls)), ITEMS, TOPICS)
    assert any(
        "segments 0 and 1 are all 'Rust'" in e and "unused topic: 'Energy' (https://a.example/battery)" in e for e in errors
    ), errors


def test_short_segment_retry_has_the_exact_shortfall_and_identifies_the_story():
    short = "The Hajnal rocket launched two satellites on Tuesday. Its engine will be reused after the test."
    _, errors = podcast.validate(script(seg(ITEMS[0]["url"]), seg(ITEMS[2]["url"], short)), ITEMS, TOPICS)
    [error] = errors
    assert "segment 1" in error and ITEMS[2]["url"] in error
    assert f"add at least {podcast.SEGMENT_CHARS[0] - len(short)} characters" in error
