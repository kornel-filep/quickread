"""Erasure uses versioned media and the real data APIs. All services are local doubles."""

import pytest
from conftest import ALICE, OWNER, PASSWORD

from quickread import accounts, jobs, lifecycle, memory, readers, topics


def test_revoke_immediately_then_erase_replay_and_protect_restore(pool, media, fake_memory, monkeypatch):
    account = accounts.get("ACCOUNT", ALICE)
    before = accounts.session(account)
    for uid in (OWNER, ALICE):
        with readers.scope(uid):
            topics.add_topic("Rust", "Tech", "interest", ["rust"])
            memory.remember([{"url": "https://news.example/1", "title": "Rust", "summary": "Release"}], {}, "2026-12-01")
            for version in (b"secret", b"latest"):
                media.put_object(Bucket="private-media", Key=f"images/{uid}/1.jpg", Body=version)
    media.delete_object(Bucket="private-media", Key=f"images/{ALICE}/1.jpg")
    accounts.security(account, {"action": "delete", "password": PASSWORD})
    with pytest.raises(accounts.Refused):
        accounts.authenticate(before)
    assert not jobs.eligible(accounts.get("ACCOUNT", ALICE))
    assert lifecycle.handler({})["removed"] == 0
    now = accounts.now()
    monkeypatch.setattr(accounts, "now", lambda: now + 3601)
    fake_memory[1].fail = True
    with pytest.raises(RuntimeError, match="cleanup"):
        lifecycle.handler({})
    assert accounts.get("ACCOUNT", ALICE)["status"] == "deleting"
    fake_memory[1].fail = False
    assert lifecycle.handler({})["removed"] == 1
    assert lifecycle.handler({})["removed"] == 0
    assert not accounts.get("ACCOUNT", ALICE) and ALICE not in pool.passwords and OWNER in pool.passwords
    assert not list(accounts.rows("SESSION"))
    assert not accounts.get("EMAIL", accounts.hashed(account["email"]))
    assert all(k.startswith(OWNER + "/") for k in fake_memory[1].items) and len(fake_memory[1].items) == 1
    versions = media.list_object_versions(Bucket="private-media", Prefix="images/")
    assert len(versions["Versions"]) == 2 and "DeleteMarkers" not in versions
    with readers.scope(OWNER):
        assert topics.list_topics()
    with readers.scope(ALICE):
        assert not topics.list_topics()
    # Restoring the database cannot restore an identity independently erased in Cognito and S3.
    accounts.create(account)
    assert lifecycle.handler({})["removed"] == 1
    assert not accounts.by_email(account["email"])


def test_abandoned_provision_cannot_delete_a_registered_reader(pool, media):
    orphan = "c" * 32
    for uid in (orphan, ALICE):
        topics.table().put_item(Item={"pk": "PROVISION", "sk": uid, "created": accounts.now() - 7200})
    pool.passwords[orphan] = None
    lifecycle.handler({})
    assert orphan not in pool.passwords and ALICE in pool.passwords
    assert not list(accounts.rows("PROVISION"))
