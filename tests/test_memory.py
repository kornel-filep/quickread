import pytest

from quickread import memory


def cand(url, title, excerpt="", **kw):
    return {"url": url, "title": title, "excerpt": excerpt, "source": "https://feeds.example/x.xml", **kw}


def sent(url, title, summary):
    return {"url": url, "title": title, "source": "https://feeds.example/x.xml", "summary": summary}


def test_remember_then_repeat_is_dropped_and_new_story_kept(fake_memory):
    _, vectors = fake_memory
    first = cand("https://a.example/1", "Starship reaches orbit on ninth flight", "SpaceX Starship reached orbit")
    kept, repeats, vecs, errors = memory.drop_repeats([first])
    assert kept == [first] and repeats == [] and errors == 0  # empty memory: nothing is a repeat
    memory.remember([sent(first["url"], first["title"], "Starship made orbit.")], vecs, "2026-11-25")
    stored = next(iter(vectors.items.values()))
    assert stored["metadata"]["day"] == "2026-11-25" and stored["metadata"]["summary"] == "Starship made orbit."
    assert stored["data"]["float32"] == vecs[first["url"]]  # the candidate's vector is reused, not re-embedded

    reworded = cand("https://b.example/2", "Starship reaches orbit on its ninth flight", "SpaceX Starship reached orbit")
    other = cand("https://b.example/3", "Ariane 6 launches weather satellite", "Arianespace put a satellite in orbit")
    kept, repeats, _, errors = memory.drop_repeats([reworded, other])
    assert kept == [other] and errors == 0
    assert repeats == [{**reworded, "repeat_of": first["url"]}]


def test_story_older_than_the_window_is_not_a_repeat(fake_memory):
    _, vectors = fake_memory
    c = cand("https://a.example/1", "Rust 2.0 roadmap published", "The Rust team published a roadmap")
    _, _, vecs, _ = memory.drop_repeats([c])
    memory.remember([sent(c["url"], c["title"], "Roadmap out.")], vecs, "2026-10-01")
    vectors.age(memory.REPEAT_DAYS + 1)
    kept, repeats, _, _ = memory.drop_repeats([{**c, "url": "https://b.example/1"}])
    assert len(kept) == 1 and repeats == []


def test_errors_keep_candidates_and_stop_after_the_cap(fake_memory):
    bedrock, _ = fake_memory
    bedrock.fail = True
    cands = [cand(f"https://a.example/{i}", f"Story {i}") for i in range(10)]
    kept, repeats, vecs, errors = memory.drop_repeats(cands)
    assert kept == cands and repeats == [] and vecs == {}
    assert errors == memory.MAX_ERRORS and bedrock.calls == memory.MAX_ERRORS  # no 40 slow timeouts in an outage


def test_remember_embeds_items_without_a_candidate_vector(fake_memory):
    bedrock, vectors = fake_memory
    memory.remember([sent("https://a.example/1", "Title", "Summary.")], {}, "2026-11-26")
    assert bedrock.calls == 1 and len(vectors.items) == 1
    memory.remember([], {}, "2026-11-26")  # nothing sent: no call
    assert len(vectors.items) == 1


def test_search_returns_period_matches_nearest_first(fake_memory):
    _, vectors = fake_memory
    memory.remember([sent("https://a.example/old", "Starship static fire test", "An older Starship test.")], {}, "2026-11-01")
    vectors.age(20)
    memory.remember(
        [
            sent("https://a.example/1", "Starship reaches orbit", "Starship made orbit."),
            sent("https://a.example/2", "Rust 2.0 roadmap", "The roadmap is out."),
        ],
        {},
        "2026-11-25",
    )
    hits = memory.search("what happened with Starship", days=7)
    assert hits[0] == {
        "day": "2026-11-25",
        "title": "Starship reaches orbit",
        "url": "https://a.example/1",
        "source": "https://feeds.example/x.xml",
        "summary": "Starship made orbit.",
    }
    assert "https://a.example/old" not in [h["url"] for h in hits]
    assert "https://a.example/old" in [h["url"] for h in memory.search("Starship", days=30)]
    assert len(memory.search("Starship", days=500)) == 3  # clamped to MAX_DAYS, not an error


def test_search_raises_when_memory_is_down(fake_memory):
    _, vectors = fake_memory
    vectors.fail = True
    with pytest.raises(TimeoutError):
        memory.search("anything", 7)
