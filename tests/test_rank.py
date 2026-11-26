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


def test_non_interest_beats_interest():
    assert rank.rank([item("Crypto exchange rewrites engine in Rust")], TOPICS) == []
    assert rank.blocked("bitcoin price", TOPICS) == "Crypto"


def test_scoring_and_order():
    out = rank.rank([
        item("Cooking tips"),                                       # no match: dropped
        item("Notes", "a cargo update", url="excerpt-rust"),        # excerpt hit: 2
        item("Rust release", url="title-rust"),                     # title hit: 4
        item("Starship flies", url="space-old", published="2026-11-25T00:00:00+00:00"),  # 6
        item("Starship lands", url="space-new"),                    # 6, newer
        item("Rust in a rocket", url="both"),                       # 4 + 6 = 10
    ], TOPICS)
    assert [i["url"] for i in out] == ["both", "space-new", "space-old", "title-rust", "excerpt-rust"]
    assert out[0]["topics"] == ["Rust", "Space"]


def test_limit_and_missing_dates():
    items = [item(f"Rust {i}", published=None, url=str(i)) for i in range(50)]
    assert len(rank.rank(items, TOPICS, limit=40)) == 40
