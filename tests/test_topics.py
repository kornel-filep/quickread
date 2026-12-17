import pytest

from quickread import topics as t
from quickread.readers import partition


def catalogue():
    return [{k: v for k, v in x.items() if k not in ("version", "updated_at")} for x in t.list_topics()]


def test_add_list_and_validation(aws):
    t.add_topic("Rust", "Technology", "interest", ["Rust", "rustlang", "rust"], 3)
    [rust] = t.list_topics()
    assert rust["id"] == "rust" and rust["keywords"] == ["rust", "rustlang"] and rust["weight"] == 3
    with pytest.raises(t.TopicError, match="already exists"):
        t.add_topic("rust", "Technology", "interest", ["rust"])
    for bad in [
        dict(kind="maybe"),
        dict(keywords=[]),
        dict(keywords=["x"]),
        dict(weight=5),
        dict(weight=True),
        dict(name="!!!"),
        dict(category=""),
    ]:
        args = {"name": "Go", "category": "Tech", "kind": "interest", "keywords": ["golang"], "weight": 2, **bad}
        with pytest.raises(t.TopicError):
            t.add_topic(**args)
    assert len(t.list_topics()) == 1


def test_update_remove_and_history(aws):
    t.add_topic("Crypto", "Finance", "interest", ["crypto"])
    t.update_topic("crypto", kind="not_interested")
    assert t.get_topic("crypto")["kind"] == "not_interested"
    with pytest.raises(t.TopicError, match="cannot change"):
        t.update_topic("crypto", id="x")
    t.remove_topic("crypto")
    assert t.get_topic("crypto") is None
    assert [h["action"] for h in t.history()] == ["remove", "update", "add"]


def test_stale_version_is_refused(aws, monkeypatch):
    t.add_topic("Rust", "Technology", "interest", ["rust"])
    stale = t.get_topic("rust")
    t.update_topic("rust", weight=3)
    with monkeypatch.context() as m:
        m.setattr(t, "get_topic", lambda tid: stale)  # simulate a concurrent writer
        with pytest.raises(t.TopicError, match="changed meanwhile"):
            t.update_topic("rust", weight=1)
    assert t.get_topic("rust")["weight"] == 3


def test_undo_restores_exactly(aws):
    t.add_topic("Rust", "Technology", "interest", ["rust"])
    t.add_topic("Space", "Science", "interest", ["rocket"])
    before = catalogue()
    t.update_topic("rust", weight=3, keywords=["rust", "cargo"])
    t.undo_last_change()
    assert catalogue() == before
    t.remove_topic("space")
    t.undo_last_change()
    assert catalogue() == before
    t.add_topic("Crypto", "Finance", "not_interested", ["crypto"])
    t.undo_last_change()
    assert catalogue() == before
    # repeated undo walks further back, skipping undos and undone entries
    t.undo_last_change()  # undoes the add of Space
    assert [x["id"] for x in t.list_topics()] == ["rust"]


def test_undo_refuses_when_topic_changed_since(aws, monkeypatch):
    t.add_topic("Rust", "Technology", "interest", ["rust"])
    # a change made outside the history (e.g. a concurrent write) blocks undo
    t.table().update_item(
        Key={"pk": partition("TOPIC"), "sk": "rust"}, UpdateExpression="SET version = :v", ExpressionAttributeValues={":v": 9}
    )
    with pytest.raises(t.TopicError, match="changed after"):
        t.undo_last_change()


def test_nothing_to_undo(aws):
    with pytest.raises(t.TopicError, match="nothing to undo"):
        t.undo_last_change()
