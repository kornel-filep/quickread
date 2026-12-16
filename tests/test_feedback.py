import json

import pytest

from quickread import digest as dg, feedback as fb
from quickread.topics import table

KEY = "k" * 32
STORY = {"title": "Story", "url": "https://a.example/1", "source": "s", "summary": "ok", "reason": "r", "topic": "Rust"}


@pytest.fixture
def day(aws):
    dg.store("2026-11-26", {"intro": "i", "fallback": False, "items": [STORY, {**STORY, "url": "https://a.example/2"}]})
    return "2026-11-26"


def emf(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith('{"_aws"')]


def test_signature_binds_day_item_and_rating():
    s = fb.sig(KEY, "2026-11-26", 1, "up")
    assert len(s) == 32 and fb.valid(KEY, "2026-11-26", 1, "up", s)
    for args in [("2026-11-25", 1, "up"), ("2026-11-26", 2, "up"), ("2026-11-26", 1, "down")]:
        assert not fb.valid(KEY, *args, s)
    assert not fb.valid(KEY, "2026-11-26", 1, "up", s[:-1] + ("0" if s[-1] != "0" else "1"))
    assert not fb.valid("other" * 8, "2026-11-26", 1, "up", s)
    assert not fb.valid(KEY, "2026-11-26", 1, "up", None)


@pytest.mark.parametrize(
    "day_,item,rating,status",
    [
        ("2026-11-26", 2, "up", 404),  # only 2 stories
        ("2026-11-27", 0, "up", 404),  # no digest
        ("26-11-2026", 0, "up", 400),
        ("2026-11-26", True, "up", 400),
        ("2026-11-26", "0", "up", 400),
        ("2026-11-26", -1, "up", 400),
        ("2026-11-26", 0, "meh", 400),
    ],
)
def test_refusals(day, day_, item, rating, status):
    with pytest.raises(fb.FeedbackError) as e:
        fb.record(day_, item, rating, "web")
    assert e.value.status == status
    assert fb.for_day(day)["feedback"] == {}


def test_last_rating_wins_and_metric_deltas_match_stored(day, capsys):
    fb.record(day, 1, "up", "email")
    fb.record(day, 1, "up", "web")  # same rating: no metric line
    fb.record(day, 1, "down", "web")
    fb.record(day, 0, "down", "email")
    lines = emf(capsys)
    assert [(m["FeedbackUseful"], m["FeedbackNotUseful"]) for m in lines] == [(1, 0), (-1, 1), (0, 1)]
    assert sum(m["FeedbackUseful"] for m in lines) == 0 and sum(m["FeedbackNotUseful"] for m in lines) == 2
    assert lines[0]["channel"] == "email" and lines[0]["topic"] == "Rust" and lines[0]["day"] == day
    assert fb.for_day(day)["feedback"] == {"0": "down", "1": "down"}
    item = table().get_item(Key={"pk": "FEEDBACK", "sk": f"{day}#01"})["Item"]
    assert item["url"] == "https://a.example/2" and item["channel"] == "web" and item["fallback"] is False


def test_for_day_is_only_that_day(day):
    dg.store("2026-11-27", {"intro": "i", "fallback": True, "items": [STORY]})
    fb.record(day, 0, "up", "web")
    fb.record("2026-11-27", 0, "down", "web")
    assert fb.for_day(day)["feedback"] == {"0": "up"} and fb.for_day("2026-11-27")["feedback"] == {"0": "down"}


def test_rating_reason_belongs_to_one_digest_item_and_direction(day):
    fb.record(day, 1, "down", "web", reason="too_shallow")
    for reason in ("trustworthy_source", "unknown", ["too_shallow"]):
        with pytest.raises(fb.FeedbackError):
            fb.record(day, 1, "down", "web", reason=reason)
    (rated,) = fb.ratings()
    assert rated["url"] == "https://a.example/2" and rated["reason"] == "too_shallow"
    fb.record(day, 1, "up", "web")
    assert "reason" not in fb.ratings()[0]


def test_email_replay_keeps_reason_until_rating_changes(day):
    fb.record(day, 1, "up", "web", reason="practical")
    fb.record(day, 1, "up", "email")
    assert fb.ratings()[0]["reason"] == "practical"
    fb.record(day, 1, "down", "email")
    assert "reason" not in fb.ratings()[0]


def test_clear_removes_only_selected_rating_and_reverses_count_once(day, capsys, ledger_bucket):
    fb.record(day, 0, "up", "email")
    fb.record(day, 1, "down", "web", reason="poor_source")
    emf(capsys)
    fb.clear(day, 1)
    fb.clear(day, 1)
    assert fb.for_day(day)["feedback"] == {"0": "up"}
    assert [r["item"] for r in fb.ratings()] == [0]
    assert [(m["FeedbackUseful"], m["FeedbackNotUseful"]) for m in emf(capsys)] == [(0, -1)]
    assert len(ledger_bucket("feedback")) == 2


def test_ledger_keeps_each_rating_change(day, ledger_bucket):
    fb.record(day, 1, "up", "email")
    fb.record(day, 1, "up", "web")  # unchanged: nothing new
    fb.record(day, 1, "down", "web")
    # sorted: two writes in the same second have keys that differ only by a random suffix
    assert sorted((r["subject"], r["passed"], r["detail"]) for r in ledger_bucket("feedback")) == [
        ("https://a.example/2", False, "Rust"),
        ("https://a.example/2", True, "Rust"),
    ]
