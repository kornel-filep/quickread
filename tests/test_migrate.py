"""One private rehearsal. No service call leaves moto or the local service doubles."""

import json
from types import SimpleNamespace

import boto3
import pytest
from conftest import Pool

from quickread import accounts, audio, collect, digest, learning, lifecycle, migrate, readers, topics


@pytest.fixture
def readiness(monkeypatch):
    mail = {
        "ProductionAccessEnabled": False,
        "SendingEnabled": True,
        "SendQuota": {"Max24HourSend": 200, "MaxSendRate": 1, "SentLast24Hours": 0},
    }
    identity = {"VerifiedForSendingStatus": True}
    logs = {}
    monkeypatch.setenv("BEDROCK_REGION", "eu-central-1")

    def client(name, **kwargs):
        if name == "bedrock":
            assert kwargs["region_name"] == "eu-central-1"
            return SimpleNamespace(get_model_invocation_logging_configuration=lambda: logs)
        return boto3.client(name, **kwargs)

    directory = SimpleNamespace(
        get_account=lambda: mail,
        get_email_identity=lambda EmailIdentity: identity if EmailIdentity == "owner@example.com" else {},
    )
    monkeypatch.setattr(migrate.mail, "directory", lambda: directory)
    monkeypatch.setattr(migrate, "boto3", SimpleNamespace(client=client))
    return mail, logs, identity


@pytest.fixture
def legacy(media, monkeypatch, fake_memory):
    accounts.table().delete_item(Key={"pk": "CONTROL", "sk": "migration"})
    monkeypatch.setenv("USER_POOL", "eu-central-1_testing")
    monkeypatch.setenv("CLIENT_ID", "synthetic")
    monkeypatch.setenv("CANARY_SECRET_ID", "synthetics")
    boto3.client("secretsmanager").create_secret(Name="synthetics")
    pool = Pool()
    pool.mfa.clear()
    pool.passwords.clear()
    monkeypatch.setattr(accounts, "cognito", lambda: pool)
    day = "2026-12-01"
    story = {
        "title": "Rust",
        "url": "https://news.example/1",
        "summary": "Release",
        "excerpt": "New Rust version",
        "image": f"images/{day}/0.jpg",
    }
    d = {"pk": "DIGEST", "sk": day, "items": [story], "audio": f"audio/{day}/a.mp3"}
    for key in (story["image"], d["audio"]):
        media.put_object(Bucket="private-media", Key=key, Body=b"private")
    db = topics.table()
    db.put_item(Item=d)
    db.put_item(
        Item=dict(
            pk="TOPIC",
            sk="rust",
            name="Rust",
            category="Tech",
            keywords=["rust"],
            kind="interest",
            weight=2,
            version=1,
            updated_at=day,
        )
    )
    db.put_item(Item=dict(pk="FEEDBACK", sk=day + "#00", day=day, item=0, url=story["url"]))
    db.put_item(Item=dict(pk="LEARNING", sk="settings", data=json.dumps({"mode": "baseline", "paused": True})))
    for pk in set(lifecycle.LEGACY) - {"TOPIC", "DIGEST", "FEEDBACK", "LEARNING"}:
        db.put_item(Item={"pk": pk, "sk": day, "data": "{}"})
    key = collect.url_hash(story["url"])
    fake_memory[1].items[key] = {"key": key, "data": {"float32": [1, 2]}, "metadata": {"day": day}}
    return pool


def test_resume_verify_and_gate(legacy, fake_memory, readiness, capsys):
    assert migrate.run("dry-run")["media"] == 2
    assert not list(accounts.rows("ACCOUNT")) and not list(accounts.rows("CONTROL"))
    with pytest.raises(RuntimeError):
        migrate.run("copy")
    migrate.run("pause")
    fake_memory[1].fail = True
    with pytest.raises(TimeoutError):
        migrate.run("copy")
    assert not accounts.admission()
    fake_memory[1].fail = False
    for _ in range(2):
        migrate.run("copy")
    assert not accounts.admission()
    migrate.run("verify")
    account = accounts.by_email("owner@example.com")
    uid = account["sk"]
    assert account["ready"] and account["admin"] and not account["podcast"] and account["mail"]
    assert len(legacy.passwords) == 2
    setup, session = accounts.login({"email": account["email"], "password": "correct horse battery staple"})
    assert setup["step"] == "enroll" and not session
    account = accounts.get("ACCOUNT", uid)
    assert legacy.passwords[uid] not in capsys.readouterr().out
    with readers.scope(uid):
        assert learning.load("settings") == {"mode": "baseline", "paused": True}
        d = digest.get("2026-12-01")
        assert uid in audio.url(d["audio"]) and uid in d["items"][0]["image"]
        assert all(list(accounts.rows(readers.partition(pk))) for pk in lifecycle.LEGACY)
    with pytest.raises(RuntimeError):
        migrate.run("open", isolation_checked=True)
    accounts.save(account, mfa=True)
    legacy.mfa.add(uid)
    with pytest.raises(RuntimeError):
        migrate.run("open")
    assert not accounts.admission()
    migrate.run("open", isolation_checked=True)
    assert accounts.admission()
    mail, logs, identity = readiness
    for target, key, bad in [
        (mail, "SendingEnabled", False),
        (identity, "VerifiedForSendingStatus", False),
        (mail["SendQuota"], "Max24HourSend", 0),
        (mail["SendQuota"], "MaxSendRate", 0),
        (mail["SendQuota"], "SentLast24Hours", 200),
    ]:
        previous = target[key]
        target[key] = bad
        with pytest.raises(RuntimeError):
            migrate.run("open", isolation_checked=True)
        assert not accounts.admission()
        target[key] = previous
    mail["ProductionAccessEnabled"] = True
    identity["VerifiedForSendingStatus"] = False
    migrate.run("open", isolation_checked=True)
    logs["loggingConfig"] = {"textDataDeliveryEnabled": True}
    with pytest.raises(RuntimeError):
        migrate.run("open", isolation_checked=True)
    assert not accounts.admission()
    logs.clear()
    migrate.run("open", isolation_checked=True)
    migrate.run("close")
    assert not accounts.admission()
    with pytest.raises(RuntimeError):
        migrate.run("rollback")


def test_corrupt_copy_cannot_open_and_rollback_preserves_original(legacy):
    migrate.run("pause")
    migrate.run("copy")
    uid = accounts.get("CONTROL", "migration")["owner"]
    topics.table().delete_item(Key={"pk": "TOPIC#" + uid, "sk": "rust"})
    with pytest.raises(RuntimeError):
        migrate.run("verify")
    assert not accounts.admission()
    migrate.run("rollback")
    assert accounts.get("TOPIC", "rust")["name"] == "Rust"
    assert accounts.get("DIGEST", "2026-12-01")["audio"] == "audio/2026-12-01/a.mp3"
    assert accounts.get("CONTROL", "migration")["paused"] and not accounts.admission()


def test_restored_table_stays_closed_until_reconciliation(legacy, monkeypatch, readiness):
    from test_accounts import request

    from quickread import daily, jobs, judge, web

    migrate.run("pause")
    migrate.run("copy")
    migrate.run("verify")
    account = accounts.by_email("owner@example.com")
    owner = accounts.save(account, mfa=True)
    legacy.mfa.add(owner["sk"])
    migrate.run("open", isolation_checked=True)
    before = accounts.session(owner)
    alice = accounts.new("b" * 32, "alice@example.com", "Alice", "en")
    accounts.create(alice)
    legacy.passwords[alice["sk"]] = "temporary"
    alice = accounts.save(alice, ready=True, consent=True)
    session = accounts.session(alice)
    accounts.admin({"action": "invite"})
    with readers.scope(alice["sk"]):
        topics.add_topic("Lost", "Science", "interest", ["test"])
    bob = accounts.new("c" * 32, "bob@example.com", "Bob", "en")
    accounts.create(bob)
    accounts.save(bob, ready=True, consent=True)
    legacy.passwords[bob["sk"]] = "temporary"
    boto3.client("s3").put_object(Bucket="private-media", Key="erased/" + alice["sk"], Body=b"")
    monkeypatch.setattr(accounts, "table_id", lambda: "restored-table")
    assert request("me", session="__Host-reader=" + session)["statusCode"] == 503
    assert not accounts.admission()
    assert jobs.dispatch({})["status"] == "closed"
    assert daily.handler({"reader": alice["sk"]})["status"] == "inactive"
    assert judge.handler({})["status"] == "closed"
    assert lifecycle.handler({})["status"] == "closed"
    migrate.run("pause")
    with pytest.raises(RuntimeError):
        migrate.run("resume")
    migrate.run("reconcile")
    assert not accounts.by_email(alice["email"]) and not accounts.get("TOPIC#" + alice["sk"], "lost")
    assert not accounts.by_email(bob["email"]) and not accounts.get("ACCOUNT", bob["sk"])["consent"]
    assert all(i["state"] != "pending" for i in accounts.rows("INVITE"))
    assert not list(accounts.rows("SESSION"))
    assert not accounts.admission() and not accounts.online()
    migrate.run("resume")
    assert not accounts.admission() and accounts.online()
    assert request("me", session="__Host-reader=" + before)["statusCode"] == 401
    assert web.handler({"rawPath": "/api/me", "requestContext": {"http": {"method": "GET"}}})["statusCode"] == 401


def test_repeated_pause_and_resume_never_reopen_registration(legacy):
    migrate.run("pause")
    with pytest.raises(RuntimeError):
        migrate.run("resume")
    migrate.run("copy")
    migrate.run("verify")
    migrate.run("pause")
    migrate.run("pause")
    assert not accounts.online()
    migrate.run("resume")
    assert accounts.online() and not accounts.admission()


def test_unknown_legacy_partition_blocks_copy(legacy):
    topics.table().put_item(Item={"pk": "PRIVATE", "sk": "data"})
    for action in ("dry-run", "pause", "copy"):
        if action == "pause":
            migrate.run("pause")
        else:
            with pytest.raises(RuntimeError, match="safety"):
                migrate.run(action)
    assert not accounts.admission() and not list(accounts.rows("ACCOUNT"))


def test_verification_uses_the_same_topic_order_as_the_reader(legacy):
    db = topics.table()
    db.put_item(Item={**accounts.get("TOPIC", "rust"), "sk": "compiler", "name": "Compiler", "category": "Tools"})
    migrate.run("pause")
    migrate.run("copy")
    assert migrate.run("verify")["TOPIC"] == 2


def test_inventory_counts_archived_versions_without_copying_over_them(legacy):
    s3 = boto3.client("s3")
    key = "images/2026-12-01/0.jpg"
    s3.put_object(Bucket="private-media", Key=key, Body=b"second")
    s3.delete_object(Bucket="private-media", Key=key)
    s3.put_object(Bucket="private-media", Key=key, Body=b"current")
    counts = migrate.run("dry-run")
    assert counts["media"] == 2 and counts["media_versions"] == 4 and counts["media_delete_markers"] == 1
    migrate.run("pause")
    migrate.run("copy")
    assert migrate.run("verify") == counts
    assert len(s3.list_object_versions(Bucket="private-media", Prefix=key)["Versions"]) == 3


def test_inventory_rejects_an_unrecognized_original_media_key(legacy):
    boto3.client("s3").put_object(Bucket="private-media", Key="audio/unknown.mp3", Body=b"old")
    with pytest.raises(RuntimeError):
        migrate.run("dry-run")


def test_migration_keeps_revised_and_original_pictures_with_the_same_name(legacy):
    s3 = boto3.client("s3")
    key = "images/2026-12-01/rebuild-001a/0.jpg"
    s3.put_object(Bucket="private-media", Key=key, Body=b"revised")
    d = accounts.get("DIGEST", "2026-12-01")
    d["items"][0]["image"] = key
    topics.table().put_item(Item=d)
    assert migrate.run("dry-run")["media"] == 3
    migrate.run("pause")
    migrate.run("copy")
    assert migrate.run("verify")["media"] == 3
    owner = accounts.get("CONTROL", "migration")["owner"]
    with readers.scope(owner):
        actual = digest.get("2026-12-01")["items"][0]["image"]
        assert owner in audio.url(actual)
        assert s3.get_object(Bucket="private-media", Key=actual)["Body"].read() == b"revised"
        assert s3.get_object(Bucket="private-media", Key=f"images/{owner}/2026-12-01/0.jpg")["Body"].read() == b"private"
        assert s3.get_object(Bucket="private-media", Key=key)["Body"].read() == b"revised"


@pytest.mark.parametrize(
    "key",
    [
        "images/2026-12-01/../0.jpg",
        "audio/2026-12-01/rev-1/0.mp3",
        "images/2026-12-01/a/b/0.jpg",
        "images/2026-12-01/rev-1/0.html",
    ],
)
def test_migration_stops_on_an_unknown_nested_layout(legacy, key):
    boto3.client("s3").put_object(Bucket="private-media", Key=key, Body=b"unexpected")
    with pytest.raises(RuntimeError):
        migrate.run("dry-run")
