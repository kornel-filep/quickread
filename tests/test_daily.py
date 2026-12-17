import json

import pytest
from conftest import sent_emails
from test_collect import fake_fetch

from quickread import accounts, collect, daily, digest as dg, topics as store

# What the runtime says each agent spent (main.py `usage`; cache counts since specs/022-prompt-caching).
DIGEST_USAGE = {"tokens": {"eu.amazon.nova-2-lite-v1:0": {"in": 1000, "out": 200, "cache_read": 3000, "cache_write": 500},
                           "eu.amazon.nova-pro-v1:0": {"in": 10, "out": 5}},  # an older runtime's shape: no cache counts
                "guardrail_units": {"contentPolicyUnits": 4}, "cost_usd": 0.01234}  # fmt: skip
PODCAST_USAGE = {"tokens": {"eu.amazon.nova-2-lite-v1:0": {"in": 7, "out": 3, "cache_read": 0, "cache_write": 0}},
                 "guardrail_units": {}, "cost_usd": 0.0001}  # fmt: skip
USAGE_KEYS = ("InputTokens", "CacheReadTokens", "CacheWriteTokens", "OutputTokens", "CostUsd")


def usage_of(metrics, agent):
    return [metrics[agent + k] for k in USAGE_KEYS]


@pytest.fixture
def daily_reader(aws, monkeypatch):
    account = accounts.new("a" * 32, "owner@example.com", "Owner", "en")
    account.update(podcast=True, ready=True, links="k" * 32)
    accounts.create(account)

    def articles(sources, covered):
        items, errors = collect.collect(["https://feeds.example/tech.xml", "https://feeds.example/space.xml"], covered=covered)
        return items, len(errors)

    monkeypatch.setattr(daily.jobs, "articles", articles)


@pytest.fixture
def setup(daily_reader, monkeypatch):
    monkeypatch.setattr(collect, "fetch", fake_fetch)
    monkeypatch.setattr(
        collect, "MAX_AGE", __import__("datetime").timedelta(days=36500)
    )  # fixtures are dated; age is tested elsewhere
    monkeypatch.setattr(daily, "today", lambda: "2026-11-26")
    store.add_topic("Rust", "Technology", "interest", ["rust"], 2)
    store.add_topic("Space", "Science", "interest", ["starship", "rocket"], 2)
    store.add_topic("Crypto", "Finance", "not_interested", ["crypto"], 2)
    calls = Calls()

    def agent(payload, session_id, timeout=900):
        calls.append((payload, session_id))
        if payload["agent"] == "podcast":
            return {"podcast": episode(payload["items"]), "usage": PODCAST_USAGE}
        c = payload["candidates"]
        return {
            "digest": {
                "intro": "Two things today.",
                "items": [
                    {"url": u["url"], "summary": "Summary.", "reason": "Matches your topics.", "topic": u["topics"][0]} for u in c
                ],
            },
            "usage": DIGEST_USAGE,
        }

    monkeypatch.setattr(daily.agents, "invoke_runtime", agent)
    spoken = []
    monkeypatch.setattr(daily.audio, "synthesize", lambda text, day: spoken.append(text) or f"audio/{day}/t1.mp3")
    monkeypatch.setattr(daily.audio, "verify_speech", lambda text: 0.0004)
    calls.spoken = spoken
    return calls


class Calls(list):
    spoken: list


def episode(items):
    """A valid podcast: one segment per topic, first story of each."""
    firsts = {}
    for it in items:
        firsts.setdefault(it["topic"], it)
    segs = [
        {"url": it["url"], "script": f"Deep dive on {it['title']}. " + "It is explained at length here. " * 6}
        for it in firsts.values()
    ]
    return {"intro": "Two stories today.", "segments": segs, "outro": "See you tomorrow."}


def test_happy_path(setup):
    out = daily.handler({"reader": "a" * 32})
    assert out == {"status": "sent", "day": "2026-11-26", "items": 3, "fallback": False}
    payload, session_id = setup[0]
    urls = [c["url"] for c in payload["candidates"]]
    assert "https://news.example/crypto-rust" not in urls and "https://news.example/chef" not in urls
    assert "https://news.example/de-rust" not in urls  # German item dropped
    assert len(session_id) >= 33
    [msg] = sent_emails()
    assert msg.subject == "QuickRead 2026-11-26: 3 picks" and "Rust 2.0 roadmap" in msg.body
    assert "Crypto exchange" not in msg.body


def test_second_run_same_day_sends_nothing_and_items_not_repeated(setup, monkeypatch):
    daily.handler({"reader": "a" * 32})
    assert daily.handler({"reader": "a" * 32})["status"] == "already sent"
    monkeypatch.setattr(daily, "today", lambda: "2026-11-27")
    out = daily.handler({"reader": "a" * 32})
    assert out["items"] == 0  # everything was already sent yesterday
    assert len(sent_emails()) == 2 and "Nothing new" in sent_emails()[1].body


def test_agent_error_falls_back(setup, monkeypatch):
    monkeypatch.setattr(daily.agents, "invoke_runtime", lambda p, s: {"digest": None, "error": "throttled"})
    out = daily.handler({"reader": "a" * 32})
    assert out["fallback"] is True
    assert "throttled" not in sent_emails()[0].body and "top matches" in sent_emails()[0].body


def test_agent_exception_and_invalid_digest_fall_back(setup, fake_memory, monkeypatch):
    def boom(p, s):
        raise TimeoutError("read timeout")

    monkeypatch.setattr(daily.agents, "invoke_runtime", boom)
    assert daily.handler({"reader": "a" * 32})["fallback"] is True
    monkeypatch.setattr(daily, "today", lambda: "2026-11-27")
    monkeypatch.setattr(collect, "fetch", lambda url, accept="": fake_fetch(url).replace(b"rust-2", b"rust-3"))
    fake_memory[1].items.clear()  # same text under a new link would be a repeat; this test is about validation
    monkeypatch.setattr(
        daily.agents,
        "invoke_runtime",
        lambda p, s: {
            "digest": {"intro": "", "items": [{"url": "https://evil.example/", "summary": "s", "reason": "r", "topic": ""}]}
        },
    )
    assert daily.handler({"reader": "a" * 32})["fallback"] is True


def test_empty_catalogue(daily_reader, monkeypatch):
    monkeypatch.setattr(daily, "today", lambda: "2026-11-26")
    assert daily.handler({"reader": "a" * 32})["status"] == "no topics"
    assert not sent_emails()


def test_failure_raises_without_sending_personal_errors(setup, monkeypatch):
    monkeypatch.setattr(daily.rank, "rank", lambda *a, **k: 1 / 0)
    with pytest.raises(RuntimeError, match="Daily run failed"):
        daily.handler({"reader": "a" * 32})
    assert not sent_emails()
    assert dg.get("2026-11-26") is None


def test_run_emits_one_metrics_line(setup, capsys):
    daily.handler({"reader": "a" * 32})
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    [m] = lines
    assert m["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "QuickRead"
    names = {x["Name"]: x["Unit"] for x in m["_aws"]["CloudWatchMetrics"][0]["Metrics"]}
    assert names == {"LearningSeconds":"Seconds","LearningCostUsd":"None","LearningMonthUsd":"None","LearningTokens":"Count",
                     "LearningErrors":"Count","LearningLeaks":"Count","OriginalDiversity":"Count","BaselineDiversity":"Count",
                     "PersonalizedDiversity":"Count","StoryTokens":"Count","StoryCostUsd":"None","StorySeconds":"Seconds","StoryErrors":"Count",
                     "Update":"Count","Correction":"Count","Conflicting reports":"Count","Collected": "Count", "AlreadySent": "Count", "Repeats": "Count", "Candidates": "Count",
                     "DigestItems": "Count", "FeedErrors": "Count", "DigestFallback": "Count", "MemoryErrors": "Count",
                     "AgentSeconds": "Seconds", "GuardrailBlocked": "Count", "GuardrailUngrounded": "Count",
                     "AudioFailed": "Count", "PodcastFallback": "Count", "ImagesStored": "Count",
                     **{a + k: "Count" for a in ("Digest", "Podcast") for k in USAGE_KEYS[:4]},
                     "DigestCostUsd": "None", "PodcastCostUsd": "None", "SpeechCheckCostUsd": "None"}  # fmt: skip
    assert (m["DigestItems"], m["DigestFallback"], m["Repeats"], m["MemoryErrors"], m["day"]) == (3, 0, 0, 0, "2026-11-26")
    assert all(isinstance(m[k], int | float) for k in names)


def test_same_story_under_a_new_link_is_skipped_next_day(setup, fake_memory, monkeypatch, capsys):
    _, vectors = fake_memory
    daily.handler({"reader": "a" * 32})
    assert len(vectors.items) == 3  # every sent story is remembered
    monkeypatch.setattr(daily, "today", lambda: "2026-11-27")
    # Another outlet republishes the refuelling story under a new link; the Rust story gets a genuinely new one.
    monkeypatch.setattr(
        collect,
        "fetch",
        lambda url, accept="": (
            fake_fetch(url)
            .replace(b"https://space.example/starship-refuel", b"https://other.example/starship-refuel")
            .replace(b"Rust 2.0 roadmap published by the core team", b"Rust 2.1 ships a faster borrow checker today")
            .replace(b"has published the roadmap for the next edition, with a focus on async and compile times", b"released 2.1")
            .replace(b"rust-2", b"rust-21")
        ),
    )
    capsys.readouterr()
    daily.handler({"reader": "a" * 32})
    payload = [p for p, _ in setup if p["agent"] == "digest"][-1]
    urls = [c["url"] for c in payload["candidates"]]
    assert "https://other.example/starship-refuel" not in urls
    assert "https://news.example/rust-21" in urls
    m = json.loads(next(line for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')))
    assert m["Repeats"] == 1 and m["MemoryErrors"] == 0


def test_memory_outage_still_sends_the_digest(setup, fake_memory, capsys):
    bedrock, vectors = fake_memory
    bedrock.fail = vectors.fail = True
    out = daily.handler({"reader": "a" * 32})
    assert out["status"] == "sent" and out["items"] == 3 and len(sent_emails()) == 1
    m = json.loads(next(line for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')))
    assert m["MemoryErrors"] == 4  # three failed checks (then the rest kept unchecked) and the failed write


def test_guardrail_counts_reach_the_email_and_metrics(setup, monkeypatch, capsys):
    agent = daily.agents.invoke_runtime

    def guarded(payload, session_id):
        return {**agent(payload, session_id), "blocked": ["https://x.example/1", "https://x.example/2"], "ungrounded": 1}

    monkeypatch.setattr(daily.agents, "invoke_runtime", guarded)
    daily.handler({"reader": "a" * 32})
    assert "2 article(s) were held back because they contained instructions aimed at AI" in sent_emails()[0].body
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert (m["GuardrailBlocked"], m["GuardrailUngrounded"]) == (2, 1)


def test_fallback_leaves_out_held_back_articles(setup, monkeypatch):
    def failed(payload, session_id):
        return {"digest": None, "error": "boom", "blocked": [payload["candidates"][0]["url"]], "ungrounded": 0}

    monkeypatch.setattr(daily.agents, "invoke_runtime", failed)
    out = daily.handler({"reader": "a" * 32})
    assert out["fallback"] and out["items"] == 2  # 3 candidates, 1 held back


def test_email_carries_signed_rating_links(setup, monkeypatch):
    import re

    from quickread import feedback

    monkeypatch.setattr(feedback, "web_url", lambda: "https://web.example/")
    daily.handler({"reader": "a" * 32})
    [msg] = sent_emails()
    links = re.findall(r"https://web\.example/rate/(\S+?)/(\d+)/(up|down)/([0-9a-f]{32})", msg.body)
    assert len(links) == 3 * 2  # 3 stories x 2 ratings (moto keeps the HTML part; the text part is tested in test_digest)
    assert all(feedback.valid("k" * 32, d, int(i), r, s) for d, i, r, s in links)


def test_email_goes_out_without_links_when_they_cannot_be_built(setup, monkeypatch):
    from quickread import feedback

    def boom():
        raise KeyError("WEB_URL")

    monkeypatch.setattr(feedback, "web_url", boom)
    assert daily.handler({"reader": "a" * 32})["status"] == "sent"
    [msg] = sent_emails()
    assert "/rate/" not in msg.body and "Rust 2.0 roadmap" in msg.body


def test_audio_is_stored_and_linked(setup, monkeypatch, capsys):
    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    daily.handler({"reader": "a" * 32})
    assert dg.get("2026-11-26")["audio"] == "audio/2026-11-26/t1.mp3"
    [msg] = sent_emails()
    assert "https://web.example/digest/2026-11-26" in msg.body
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert m["AudioFailed"] == 0


def test_pictures_are_attached_before_the_digest_is_stored(setup, monkeypatch, capsys):
    seen = {}

    def attach(items, candidates, day):
        seen["urls"] = {c["url"] for c in candidates}
        items[0]["image"] = f"images/{day}/0.jpg"
        return 1

    monkeypatch.setattr(daily.images, "attach", attach)
    daily.handler({"reader": "a" * 32})
    stored = dg.get("2026-11-26")["items"]
    assert stored[0]["image"] == "images/2026-11-26/0.jpg" and all(it["url"] in seen["urls"] for it in stored)
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert m["ImagesStored"] == 1


def test_audio_failure_still_sends_the_email(setup, monkeypatch, capsys):
    def boom(digest, day):
        raise TimeoutError("Polly task still inProgress")

    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    monkeypatch.setattr(daily.audio, "synthesize", boom)
    assert daily.handler({"reader": "a" * 32})["status"] == "sent"
    assert "audio" not in dg.get("2026-11-26")
    [msg] = sent_emails()
    assert "audio version is unavailable" in msg.body and "Listen" not in msg.body
    assert "Open QuickRead" in msg.body and "https://web.example/digest/2026-11-26" in msg.body
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert m["AudioFailed"] == 1


def test_no_audio_without_picks(setup, monkeypatch):
    daily.handler({"reader": "a" * 32})
    monkeypatch.setattr(daily, "today", lambda: "2026-11-27")
    monkeypatch.setattr(daily.audio, "synthesize", lambda d, day: pytest.fail("nothing to read"))
    assert daily.handler({"reader": "a" * 32})["items"] == 0
    assert "audio" not in dg.get("2026-11-27") and "Listen" not in sent_emails()[1].body


# ---- deep-dive podcast (specs/008-podcast-deep-dive)


def test_podcast_is_read_and_its_stories_listed(setup, monkeypatch, capsys):
    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    daily.handler({"reader": "a" * 32})
    payload, session_id = setup[1]
    assert payload["agent"] == "podcast" and session_id.startswith("podcast-2026-11-26-") and len(payload["items"]) == 3
    [text] = setup.spoken
    assert text.startswith("QuickRead deep dive for Thursday, November 26. Two stories today.") and "Deep dive on" in text
    stories = dg.get("2026-11-26")["audio_stories"]
    assert len(stories) == 2 and stories[0] in sent_emails()[0].body and "deep dive" in sent_emails()[0].body
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert m["PodcastFallback"] == 0


@pytest.mark.parametrize(
    "answer",
    [{"podcast": None, "error": "podcast failed validation"}, {"podcast": {"intro": "x", "segments": [], "outro": ""}}],
)
def test_bad_podcast_falls_back_to_the_digest_read_aloud(setup, monkeypatch, capsys, answer):
    agent = daily.agents.invoke_runtime
    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    monkeypatch.setattr(daily.agents, "invoke_runtime", lambda p, s, t=900: answer if p["agent"] == "podcast" else agent(p, s))
    assert daily.handler({"reader": "a" * 32})["status"] == "sent"
    [text] = setup.spoken
    assert text.startswith("This is QuickRead for Thursday, November 26.") and "audio_stories" not in dg.get("2026-11-26")
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert (m["PodcastFallback"], m["AudioFailed"]) == (1, 0)


def test_podcast_crash_falls_back(setup, monkeypatch):
    agent = daily.agents.invoke_runtime

    def boom(p, s, t=900):
        if p["agent"] == "podcast":
            raise TimeoutError("read timeout")
        return agent(p, s)

    monkeypatch.setattr(daily.agents, "invoke_runtime", boom)
    daily.handler({"reader": "a" * 32})
    assert setup.spoken[0].startswith("This is QuickRead")


def test_no_podcast_when_late_or_fallback(setup, monkeypatch, capsys):
    monkeypatch.setattr(daily, "PODCAST_START_SECONDS", -1)
    daily.handler({"reader": "a" * 32})
    assert [p["agent"] for p, _ in setup] == ["digest"] and setup.spoken[0].startswith("This is QuickRead")
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert usage_of(m, "Podcast") == [0, 0, 0, 0, 0] and usage_of(m, "Digest")[0] == 4510  # specs/022-prompt-caching
    text, titles, fell_back, answer = daily.episode("2026-11-27", {"fallback": True, "intro": "i", "items": []}, [], 0)
    assert (titles, fell_back, answer) == ([], True, {})


# ---- quality ledger (specs/010-quality-ledger)


def test_ledger_keeps_every_attempt_and_the_run(setup, ledger_bucket, monkeypatch):
    agent = daily.agents.invoke_runtime
    tries = [["the segments must cover 2 different topics: segments 0 and 1 are all 'Rust'; …"], []]

    def with_attempts(p, s, t=900):
        out = agent(p, s)
        return {**out, "attempts": tries if p["agent"] == "podcast" else [[]]}

    monkeypatch.setattr(daily.agents, "invoke_runtime", with_attempts)
    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    daily.handler({"reader": "a" * 32})
    pod = ledger_bucket("podcast_check")
    assert [(r["attempt"], r["passed"], r["codes"]) for r in pod] == [(1, False, ["topic_repeat"]), (2, True, [])]
    assert pod[0]["prompt_hash"] == daily.ledger.prompt_hash(daily.agents.PODCAST_SYSTEM) and pod[0]["git_sha"] == "abc1234"
    [dig] = ledger_bucket("digest_check")
    assert (dig["subject"], dig["attempt"], dig["passed"]) == ("digest", 1, True)
    [run] = ledger_bucket("run")
    assert run["passed"] and run["metrics"]["DigestItems"] == 3 and run["metrics"]["PodcastFallback"] == 0


def test_ledger_records_a_crashed_podcast_and_a_failed_run(setup, ledger_bucket, monkeypatch):
    agent = daily.agents.invoke_runtime

    def boom(p, s, t=900):
        if p["agent"] == "podcast":
            raise TimeoutError("read timeout")
        return agent(p, s)

    monkeypatch.setattr(daily.agents, "invoke_runtime", boom)
    daily.handler({"reader": "a" * 32})
    [pod] = ledger_bucket("podcast_check")
    assert (pod["attempt"], pod["codes"]) == (0, ["error"]) and "detail" not in pod
    monkeypatch.setattr(daily, "today", lambda: "2026-11-27")
    monkeypatch.setattr(daily.store, "list_topics", lambda: 1 / 0)
    with pytest.raises(RuntimeError, match="Daily run failed"):
        daily.handler({"reader": "a" * 32})
    failed = [r for r in ledger_bucket("run") if r["day"] == "2026-11-27"]
    assert [(r["passed"], r["codes"]) for r in failed] == [(False, ["error"])]


# ---- agent tokens and cost (specs/022-prompt-caching)


def test_agent_tokens_and_cost_reach_the_metrics_and_the_ledger(setup, ledger_bucket, monkeypatch, capsys):
    monkeypatch.setattr(daily.feedback, "web_url", lambda: "https://web.example/")
    daily.handler({"reader": "a" * 32})
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    # input = billed + cached read + cached written, summed over the answer's models; the cost is the runtime's estimate
    assert usage_of(m, "Digest") == [1000 + 3000 + 500 + 10, 3000, 500, 205, 0.0123]
    assert usage_of(m, "Podcast") == [7, 0, 0, 3, 0.0001]
    [run] = ledger_bucket("run")
    assert usage_of(run["metrics"], "Digest") == usage_of(m, "Digest")
    assert usage_of(run["metrics"], "Podcast") == usage_of(m, "Podcast")


def test_a_failed_agent_call_records_zero_usage_and_the_email_still_goes_out(setup, monkeypatch, capsys):
    def boom(p, s):
        raise TimeoutError("read timeout")

    monkeypatch.setattr(daily.agents, "invoke_runtime", boom)
    assert daily.handler({"reader": "a" * 32})["status"] == "sent" and len(sent_emails()) == 1
    [m] = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]
    assert usage_of(m, "Digest") == usage_of(m, "Podcast") == [0, 0, 0, 0, 0]  # the fallback digest has no podcast


@pytest.mark.parametrize(
    "answer",
    [
        None,
        {},
        {"usage": None},
        {"usage": "lots"},
        {"usage": {"tokens": [1, 2]}},
        {"usage": {"tokens": {"m": {"in": "many"}}}},
        {"usage": {"tokens": {}, "cost_usd": "free"}},
    ],
)
def test_an_odd_usage_block_counts_as_none(answer):
    assert daily.agent_usage("Digest", answer) == dict.fromkeys(("Digest" + k for k in USAGE_KEYS), 0)


def test_followed_revision_survives_cutoff_and_correction_links_back(setup, monkeypatch):
    from quickread import stories

    url = "https://eval.example/orbit"
    item = {"url": url, "title": "Rust flight", "excerpt": "Flight starts Monday.", "source": "Space", "published": None}
    monkeypatch.setattr(collect, "collect", lambda feeds, **kw: ([item], []))
    daily.run("2026-11-25")
    stories.action({"day": "2026-11-25", "item": 0, "action": "follow"}, "2026-11-25")
    store.remove_topic("rust")
    store.remove_topic("space")
    item.update(title="Flight date", excerpt="Correction: Flight starts Tuesday.")
    agent = daily.agents.invoke_runtime

    def runtime(payload, *args):
        if "comparisons" in payload:
            return {
                "results": [
                    {
                        "id": 0,
                        "prior": 0,
                        "kind": "correction",
                        "before": "Flight starts Monday.",
                        "now": "Correction: Flight starts Tuesday.",
                    }
                ]
            }
        return agent(payload, *args)

    monkeypatch.setattr(daily.agents, "invoke_runtime", runtime)
    daily.run("2026-11-26")
    [updated] = dg.get("2026-11-26")["items"]
    assert updated["story"] == "2026-11-25#0" and updated["kind"] == "correction"
    assert stories.reader(dg.get("2026-11-26"), "2026-11-26")["items"][0]["earlier"][0]["corrected"] == "2026-11-26"
    assert "Monday" in sent_emails()[-1].body and "Tuesday" in setup.spoken[-1]
    assert stories.reader(dg.get("2026-11-25"), "2026-11-26")["items"][0]["corrected"] == "2026-11-26"


def test_priority_overflow_and_exclusions(setup, monkeypatch):
    from quickread import stories

    prior = [
        {"title": f"Atlas mission {i}", "excerpt": "Launch planned.", "source": "Space", "url": f"https://eval.example/{i}"}
        for i in range(26)
    ]
    for day, items in [("2026-11-23", prior[:13]), ("2026-11-24", prior[13:])]:
        dg.store(day, {"items": items})
        for i in range(len(items)):
            stories.action({"day": day, "item": i, "action": "follow"}, day)
    updates = [{**it, "excerpt": "Launch complete.", "published": None} for it in prior]
    store.add_topic("Home battery", "Tech", "not_interested", ["home battery"], 1)
    updates.append({**updates[0], "title": "Atlas home", "excerpt": "battery launches.", "url": "https://eval.example/excluded"})
    updates.append({**updates[0], "title": "Crypto Atlas", "url": "https://eval.example/blocked"})
    monkeypatch.setattr(collect, "collect", lambda feeds, **kw: (updates, []))
    agent = daily.agents.invoke_runtime

    def runtime(payload, *args):
        if "comparisons" in payload:
            assert all("Atlas home" not in p["now"] and "Crypto" not in p["now"] for p in payload["comparisons"])
            return {
                "usage": None,
                "results": [
                    {"id": p["id"], "prior": 0, "kind": "development", "before": "Launch planned.", "now": "Launch complete."}
                    for p in payload["comparisons"]
                ],
            }
        if payload["agent"] == "digest":
            return {"digest": {"items": [{"url": prior[0]["url"], "summary": "Launched.", "reason": "Followed"}]}}
        return agent(payload, *args)

    monkeypatch.setattr(daily.agents, "invoke_runtime", runtime)
    assert daily.run("2026-11-25")["items"] == 25
    d = dg.get("2026-11-25")
    assert [i["url"] for i in d["items"]] == [i["url"] for i in prior[:25]]
    assert d["overflow"][0]["url"] == prior[-1]["url"]
    timeline = stories.history("2026-11-26", [])["2026-11-24#12"]
    assert len(timeline) == 1 and timeline[0]["overflow"][0]["url"] == prior[-1]["url"]


def test_failed_mail_preserves_publication_and_story_history(setup, monkeypatch):
    from quickread import stories

    def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(dg, "send", fail)
    with pytest.raises(RuntimeError):
        daily.run("2026-11-25")
    assert stories.history("2026-11-26", [])
    assert daily.run("2026-11-25")["status"] == "already sent"


def test_podcast_change_keeps_final_segment_within_limit(setup, monkeypatch):
    item = {
        "url": "https://eval.example/a",
        "title": "Rust",
        "source": "Rust",
        "summary": "Available.",
        "topic": "Rust",
        "change": "Update: Released.",
    }
    d = {"intro": "News.", "items": [item], "fallback": False}
    script = episode([item])
    script["segments"][0]["script"] = "x" * 3000
    monkeypatch.setattr(daily.agents, "invoke_runtime", lambda *a: {"podcast": script})
    spoken, _, fallback, _ = daily.episode("2026-11-26", d, [], daily.time.monotonic())
    assert fallback and "Update: Released." in spoken


def test_comparison_outage_keeps_updated_article(setup, monkeypatch, capsys, caplog):
    item = {"url": "https://eval.example/a", "title": "Rust", "excerpt": "Preview.", "source": "News", "published": "2026-11-23"}
    monkeypatch.setattr(collect, "collect", lambda feeds, **kw: ([item], []))
    daily.run("2026-11-23")
    agent = daily.agents.invoke_runtime

    def fail_compare(payload, *args):
        if "comparisons" in payload:
            raise TimeoutError
        return agent(payload, *args)

    monkeypatch.setattr(daily.agents, "invoke_runtime", fail_compare)
    item.update(published="2026-11-24")
    daily.run("2026-11-24")
    [result] = dg.get("2026-11-24")["items"]
    assert "story" not in result and result["url"] == item["url"]
    metrics = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')][-1]
    assert metrics["StoryErrors"] == 1 and metrics["MemoryErrors"] == 0
    assert "Story comparison 0 unavailable (TimeoutError)" in caplog.text


def test_shadow_run_keeps_delivery_and_reports_learning_cost(setup, ledger_bucket, monkeypatch):
    runtime = daily.agents.invoke_runtime
    monkeypatch.setenv("LEARNING_MODEL_ID", "gpt-6-luna")

    def invoke(payload, session, timeout=900):
        if payload["agent"] != "classify":
            return runtime(payload, session, timeout)
        assert payload["model"] == "gpt-6-luna"
        assert len(payload["texts"]) == 3
        return {"labels": json.dumps([["", "unknown"]] * 3), "usage": {"cost_usd": 0.02}}

    monkeypatch.setattr(daily.agents, "invoke_runtime", invoke)
    assert daily.handler({"reader": "a" * 32})["status"] == "sent"
    assert len(sent_emails()) == 1
    assert len(setup[0][0]["candidates"]) == 3
    assert ledger_bucket("run")[0]["metrics"]["LearningErrors"] == 0
    assert ledger_bucket("run")[0]["metrics"]["LearningMonthUsd"] == 0.02
    assert not ledger_bucket("feedback")


def test_story_comparisons_overlap_without_mixing_results(monkeypatch):
    from threading import Barrier

    from quickread import stories

    waiting = Barrier(3, timeout=2)

    def runtime(payload, session, timeout):
        [pair] = payload["comparisons"]
        waiting.wait()
        return {"results": [{"id": pair["id"], "kind": "unrelated"}], "usage": DIGEST_USAGE}

    monkeypatch.setattr(daily.agents, "invoke_runtime", runtime)
    pool = {u: {"url": u, "title": u, "score": 1} for u in "abcdef"}
    stats = dict.fromkeys(["StoryErrors", "StoryTokens", "StoryCostUsd"], 0)
    result = stories.classify("day", pool, {u: [it] for u, it in pool.items()}, {}, stats)
    assert result == list(pool.values())
    assert stats["StoryErrors"] == 0 and stats["StoryTokens"] == 6 * 4715


def test_story_deadline_skips_queued_calls_and_keeps_candidates(monkeypatch, caplog):
    from types import SimpleNamespace

    from quickread import stories

    times = iter([0, 120, 121])
    monkeypatch.setattr(stories, "time", SimpleNamespace(monotonic=lambda: next(times)))
    monkeypatch.setattr(daily.agents, "invoke_runtime", lambda *_: pytest.fail("Started after deadline"))
    pool = {u: {"url": u, "title": u, "score": 1} for u in "ab"}
    stats = dict.fromkeys(["StoryErrors", "StoryTokens", "StoryCostUsd"], 0)
    assert stories.classify("day", pool, {u: [it] for u, it in pool.items()}, {}, stats) == list(pool.values())
    assert stats["StoryErrors"] == 2 and "deadline reached, skipped 2" in caplog.text


def test_web_only_delivery_never_calls_podcast_or_sends_mail(setup):
    from quickread import accounts

    a = accounts.new("b" * 32, "another@example.com", "Second", "en")
    a.update(ready=True, mail=False)
    accounts.create(a)
    from quickread import readers

    with readers.scope(a["sk"]):
        store.add_topic("Rust", "Tech", "interest", ["rust"])
    assert daily.handler({"reader": a["sk"]})["status"] == "published"
    assert not sent_emails() and not setup.spoken and [p["agent"] for p, _ in setup] == ["digest"]
    assert not dg.recent_days()
    with readers.scope(a["sk"]):
        assert dg.get("2026-11-26")["items"]
        assert dg.already_sent([it["url"] for it in dg.get("2026-11-26")["items"]])
    assert daily.handler({"reader": a["sk"]})["status"] == "already sent"


@pytest.mark.parametrize(("mail", "podcast"), [(True, False), (False, False), (False, True), (True, True)])
def test_email_and_podcast_switches_are_independent(setup, mail, podcast):
    a = accounts.get("ACCOUNT", "a" * 32)
    accounts.save(a, mail=mail, podcast=podcast)
    daily.run("2026-11-26")
    d = dg.get("2026-11-26")
    assert len(d["items"]) == 3 and ("audio" in d) == podcast
    assert len(setup.spoken) == int(podcast)
    assert sum(p["agent"] == "podcast" for p, _ in setup) == int(podcast)
    assert len(sent_emails()) == int(mail)
    if mail and not podcast:
        assert "Listen" not in sent_emails()[0].body and "unavailable" not in sent_emails()[0].body


def test_hungarian_digest_keeps_english_audio_optional_and_independent(setup, monkeypatch):
    monkeypatch.setenv("WEB_URL", "https://web.example/")
    a = accounts.get("ACCOUNT", "a" * 32)
    accounts.save(a, language="hu", podcast=True, sources="both")
    agent = daily.agents.invoke_runtime

    def invoke(payload, *args):
        if payload["agent"] == "digest":
            assert payload["language"] == "hu"
            return {
                "digest": {
                    "intro": "Ma",
                    "items": [
                        {
                            "url": payload["candidates"][0]["url"],
                            "headline": "Új kiadás",
                            "summary": "Megjelent az új verzió.",
                            "reason": "Követed.",
                            "topic": "Rust",
                        }
                    ],
                }
            }
        return agent(payload, *args)

    monkeypatch.setattr(daily.agents, "invoke_runtime", invoke)
    daily.run("2026-11-26")
    d = dg.get("2026-11-26")
    assert d["language"] == "hu" and d["items"][0]["headline"] == "Új kiadás"
    assert "Új kiadás" in sent_emails()[0].body and "angol hanganyag" in sent_emails()[0].body
    assert "Deep dive" in setup.spoken[0] and "Megjelent" not in setup.spoken[0]


def test_one_follow_cannot_embed_the_entire_feed(setup, monkeypatch):
    from quickread import stories

    day = "2026-11-26"
    previous = {"url": "https://eval.example/orbit", "title": "Atlas mission", "excerpt": "Flight planned.", "source": "Space"}
    dg.store("2026-11-25", {"items": [previous]})
    stories.action({"day": "2026-11-25", "item": 0, "action": "follow"}, day)
    articles = [
        {"url": f"https://eval.example/{i}", "title": "Weather", "excerpt": "Forecast.", "source": "Weather"} for i in range(1000)
    ]
    articles.extend(
        [
            {**previous, "excerpt": "Flight starts Tuesday."},
            {**previous, "url": "https://eval.example/update", "title": "Atlas mission in orbit"},
            {**previous, "url": "https://eval.example/correction", "title": "Correction: Launch date"},
            {**previous, "url": "https://eval.example/rust", "title": "Rust"},
        ]
    )
    for it in articles:
        it["published"] = None
    checked = []
    monkeypatch.setattr(daily.memory, "related", lambda items: (checked.extend(it["url"] for it in items) or {}, {}, 0))
    monkeypatch.setattr(stories, "classify", lambda day, pool, prior, chosen, metrics: list(pool))
    topics = store.list_topics()
    result, _ = stories.prepare(articles, {previous["url"]}, day, topics, 40, {"MemoryErrors": 0}, stories.history(day, topics))
    assert len(checked) <= 80
    assert {it["url"] for it in articles[-4:]} <= set(result)


def test_late_story_work_leaves_time_to_publish_without_audio(setup, monkeypatch):
    from types import SimpleNamespace

    clock = SimpleNamespace(seconds=0)
    monkeypatch.setattr(daily, "time", SimpleNamespace(monotonic=lambda: clock.seconds))
    agent = daily.agents.invoke_runtime

    def slow(*args):
        clock.seconds = 600
        return agent(*args)

    monkeypatch.setattr(daily.agents, "invoke_runtime", slow)
    assert daily.run("2026-11-26")["status"] == "sent"
    assert not setup.spoken and len(sent_emails()) == 1
    assert dg.get("2026-11-26")["items"]


@pytest.mark.parametrize("fallback", [False, True])
def test_final_language_check_can_veto_speech_without_losing_publication(setup, monkeypatch, fallback):
    agent = daily.agents.invoke_runtime

    def mixed(payload, *args):
        reply = agent(payload, *args)
        if payload["agent"] == "podcast":
            if fallback:
                return {"error": "podcast unavailable"}
            reply["podcast"]["outro"] = "Viszontlatasra."
        elif fallback:
            reply["digest"]["intro"] = "Viszontlatasra."
        return reply

    checked = []

    def refuse(text):
        checked.append(text)
        raise ValueError("Unverified speech")

    monkeypatch.setattr(daily.agents, "invoke_runtime", mixed)
    monkeypatch.setattr(daily.audio, "verify_speech", refuse)
    assert daily.run("2026-11-26")["status"] == "sent"
    assert not setup.spoken and len(sent_emails()) == 1
    assert len(checked) == 1 and "Viszontlatasra." in checked[0]
    assert "audio" not in dg.get("2026-11-26")


def test_email_preference_is_checked_after_the_sandbox_wait(setup, monkeypatch):
    def opt_out():
        accounts.save(accounts.get("ACCOUNT", "a" * 32), mail=False)

    monkeypatch.setattr(daily.mail, "reserve", opt_out)
    assert daily.run("2026-11-26")["status"] == "published"
    assert dg.get("2026-11-26")["items"] and not sent_emails()
