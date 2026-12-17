"""Calibration through public web requests. Real topic history, no article or LLM calls."""

import pytest
from conftest import ALICE
from test_accounts import body, cookie, login, request

from quickread import accounts, comparisons, digest, jobs, learning, readers, topics


@pytest.fixture
def onboarding(pool, monkeypatch):
    account = accounts.get("ACCOUNT", ALICE)
    accounts.save(account, ready=False)
    signed = cookie(login())
    queue = []
    monkeypatch.setattr(jobs, "enqueue", lambda uid, day: queue.append((uid, day)))
    sources = [
        {
            "title": f"{'Rust' if n % 2 == 0 else 'Travel'} news {n}",
            "source": "paper",
            "url": f"https://eval.example/{n}",
            "excerpt": "News today",
            "published": None,
        }
        for n in range(13)
    ]
    monkeypatch.setattr(jobs, "articles", lambda sources_: (sources, 0))
    with readers.scope(ALICE):
        yield signed, queue, sources


def post(signed, action, version=None, **data):
    res = request("calibration", {"action": action, "version": version, **data}, signed)
    assert res["statusCode"] == 200, res
    return body(res)


def preview(signed, version=None):
    return post(
        signed,
        "preview",
        version,
        topics=[
            {"name": "Rust", "kind": "interest"},
            {"name": "Travel", "kind": "interest"},
            {"name": "Gossip", "kind": "not_interested"},
        ],
        language="hu",
        sources="both",
    )


def test_preview_reacts_adaptively_and_confirm_commits_everything_once(onboarding):
    signed, queue, sources = onboarding
    assert request("chat", {"message": "add rust"}, signed)["statusCode"] == 403
    assert request("calibration", {"action": "preview", "topics": []}, signed)["statusCode"] == 400
    p = preview(signed)
    assert p["count"] == 13 and not topics.history()
    state = post(signed, "begin", p["version"])
    assert state["card"]["title"] == "Rust news 0"
    seen = set()
    for i in range(5):
        seen.add(state["card"]["url"])
        state = post(signed, "react", state["version"], vote="more" if i == 0 else "skip")
        if i == 0:
            assert state["card"]["title"] == "Rust news 2"
            assert body(request("calibration", session=signed)) == state
    assert state["phase"] == "more" and len(seen) == 5
    state = post(signed, "more", state["version"])
    for _ in range(5):
        seen.add(state["card"]["url"])
        state = post(signed, "react", state["version"], vote="less")
    assert len(seen) == 10 and state["phase"] == "review" and not topics.history()
    assert [t["name"] for t in state["topics"] if t["kind"] == "not_interested"] == ["Gossip"]
    result = post(signed, "confirm", state["version"], weights={"rust": 3}, mail=False, podcast=True, consent=True)
    assert result["ready"] and not result["mail"] and result["podcast"] and result["consent"] and result["language"] == "hu"
    assert topics.get_topic("rust")["weight"] == 3 and len(topics.history()) == 3
    assert learning.load("settings")["mode"] == "personalized" and comparisons.queue(digest.today()) == []
    assert queue == [(ALICE, digest.today())]
    assert request("calibration", {"action": "confirm", "version": state["version"]}, signed)["statusCode"] == 409
    digest.store(digest.today(), {"intro": "Ready", "items": []})
    state = preview(signed)
    summary = post(signed, "review", state["version"])
    post(signed, "confirm", summary["version"], weights={}, mail=True, podcast=False, consent=False)
    assert len(queue) == 1 and len(topics.history()) == 3
    assert not list(accounts.rows(readers.partition("CALIBRATION")))


def test_empty_coverage_needs_no_guesses_and_account_can_retry_submission(onboarding, monkeypatch):
    signed, queue, sources = onboarding
    p = post(signed, "preview", topics=[{"name": "Unmatched interest", "kind": "interest"}], language="en", sources="en")
    assert p["count"] == 0 and p["alternatives"]
    r = post(signed, "review", p["version"])
    enqueue = jobs.enqueue
    monkeypatch.setattr(jobs, "enqueue", lambda *a: (_ for _ in ()).throw(TimeoutError("private")))
    result = post(signed, "confirm", r["version"], weights={}, mail=True, podcast=False, consent=False)
    assert result["ready"] and result["retry"] and not queue
    assert [t["name"] for t in topics.list_topics()] == ["Unmatched interest"]
    assert not list(accounts.rows(readers.partition("CALIBRATION")))
    monkeypatch.setattr(jobs, "enqueue", enqueue)
    post(signed, "retry")
    assert queue == [(ALICE, digest.today())]


def test_short_calibration_stop_and_conflict_protect_existing_catalogue(onboarding):
    signed, _, sources = onboarding
    del sources[1:]
    p = preview(signed)
    s = post(signed, "begin", p["version"])
    assert s["limit"] == 1
    r = post(signed, "review", s["version"])
    topics.add_topic("Rust", "Tools", "interest", ["rustlang"])
    assert (
        request(
            "calibration",
            {"action": "confirm", "version": r["version"], "mail": True, "podcast": False, "consent": False, "weights": {}},
            signed,
        )["statusCode"]
        == 409
    )
    assert len(topics.list_topics()) == 1 and topics.get_topic("rust")["keywords"] == ["rustlang"]
    assert not accounts.get("ACCOUNT", ALICE)["ready"]


def test_structured_survey_has_no_text_and_disappears_on_withdrawal(onboarding):
    signed, _, _ = onboarding
    state = preview(signed)
    state = post(signed, "begin", state["version"])
    state = post(signed, "react", state["version"], vote="more")
    state = post(signed, "review", state["version"])
    post(signed, "confirm", state["version"], mail=True, podcast=False, consent=True)
    assert accounts.get("ACCOUNT", ALICE)["survey"] == {"more": 1}
    assert comparisons.aggregate(digest.today()) == {}
    for uid in ("c" * 32, "d" * 32):
        a = accounts.new(uid, uid + "@example.com", "Test", "en")
        accounts.create(a)
        accounts.save(a, consent=True, survey={"skip": 2})
    assert comparisons.aggregate(digest.today())["calibration"] == {"more": 1, "less": 0, "skip": 4}
    request("settings", {"consent": False}, signed)
    assert "survey" not in accounts.get("ACCOUNT", ALICE)
    assert comparisons.aggregate(digest.today()) == {}


@pytest.mark.parametrize("reason", ["expired", "withdrawn"])
def test_stale_review_cannot_apply_weights_or_reenable_consent(onboarding, reason):
    signed, queue, _ = onboarding
    accounts.save(accounts.get("ACCOUNT", ALICE), consent=True)
    state = post(signed, "review", preview(signed)["version"])
    if reason == "withdrawn":
        accounts.save(accounts.get("ACCOUNT", ALICE), consent=False)
    else:
        key = {"pk": readers.partition("CALIBRATION"), "sk": "draft"}
        accounts.table().put_item(Item={**accounts.get(**key), "ttl": accounts.now() - 1})
    expired = request(
        "calibration", {"action": "confirm", "version": state["version"], "consent": True, "mail": True, "podcast": True}, signed
    )
    assert expired["statusCode"] == 409
    assert not queue and not topics.history()
    assert accounts.get("ACCOUNT", ALICE)["consent"] is (reason != "withdrawn")
    assert body(request("calibration", session=signed))["phase"] == "topics"
    assert preview(signed)["version"] != state["version"]
