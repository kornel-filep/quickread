from quickread import rank

TOPICS = [
    {"name": "Rust", "kind": "interest", "keywords": ["rust", "cargo"], "weight": 2},
    {"name": "Space", "kind": "interest", "keywords": ["rocket", "starship"], "weight": 3},
    {"name": "Crypto", "kind": "not_interested", "keywords": ["crypto", "bitcoin"], "weight": 2},
]


def item(title, excerpt="", published="2026-11-26T00:00:00+00:00", url=None):
    return {"url": url or title, "title": title, "excerpt": excerpt, "published": published}


def test_word_boundaries():
    assert rank.hits(["rust"], "Rust 2.0 is out")
    assert not rank.hits(["rust"], "Trust and frustration")
    assert rank.hits(["c++"], "New C++ standard")  # keywords are literal, not regex


def test_singular_and_plural_match_each_other():
    assert rank.hits(["kardashians"], "Kardashian launches a skincare brand")
    assert rank.hits(["kardashian"], "The Kardashians sign a deal")
    assert rank.hits(["home battery"], "Home batteries get cheaper")
    assert rank.hits(["home solar batteries"], "home solar battery prices")
    assert rank.hits(["tax"], "New taxes on imports")
    assert rank.hits(["movies"], "A movie about rockets")
    assert not rank.hits(["news"], "A new phone")  # short words stay exact
    assert not rank.hits(["rust"], "Rusty hinges")


def test_non_interest_beats_interest():
    assert rank.rank([item("Crypto exchange rewrites engine in Rust")], TOPICS) == []
    assert rank.blocked("bitcoin price", TOPICS) == "Crypto"


def test_scoring_and_order():
    out = rank.rank(
        [
            item("Cooking tips"),  # no match: dropped
            item("Notes", "a cargo update", url="excerpt-rust"),  # excerpt hit: 2
            item("Rust release", url="title-rust"),  # title hit: 4
            item("Starship flies", url="space-old", published="2026-11-25T00:00:00+00:00"),  # 6
            item("Starship lands", url="space-new"),  # 6, newer
            item("Rust in a rocket", url="both"),  # 4 + 6 = 10
        ],
        TOPICS,
    )
    assert [i["url"] for i in out] == ["both", "space-new", "space-old", "title-rust", "excerpt-rust"]
    assert out[0]["topics"] == ["Rust", "Space"]


def test_limit_and_missing_dates():
    items = [item(f"Rust {i}", published=None, url=str(i)) for i in range(50)]
    assert len(rank.rank(items, TOPICS, limit=40)) == 40


def test_one_topic_cannot_take_every_slot():
    items = [item(f"Starship {i}", url=f"s{i}") for i in range(20)] + [item(f"Rust {i}", url=f"r{i}") for i in range(3)]
    out = rank.rank(items, TOPICS, limit=8)
    assert [i["url"] for i in out] == ["s0", "s1", "r0", "r1", "s2", "s3", "s4", "s5"]  # 2 per topic first, then by score
