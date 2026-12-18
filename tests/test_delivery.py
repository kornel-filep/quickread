"""Exercise dispatch and delivery without live AWS or model calls."""

import json
from datetime import UTC, datetime

import boto3
import pytest
from conftest import sent_emails

from quickread import accounts, collect, daily, digest, jobs, readers, topics
from quickread.mail import reserve


@pytest.fixture
def news(aws, monkeypatch):
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="qr-feeds", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    monkeypatch.setenv("AUDIO_BUCKET", "qr-feeds")
    monkeypatch.setenv("WEB_URL", "https://web.example/")
    monkeypatch.setenv("DAILY_FUNCTION", "daily")
    feeds = []

    def fetch(url, accept):
        if not url.startswith("https://feeds.example/"):
            raise TimeoutError
        feeds.append(url)
        return b'<rss version="2.0"><channel><title>News</title><item><title>The moon probe has landed on the surface</title><link>https://eval.example/moon</link></item></channel></rss>'

    monkeypatch.setattr(collect, "fetch", fetch)
    return feeds


def test_fifty_readers_one_collection_independent_jobs_and_one_failed_delivery(news, monkeypatch):
    queued = []

    class Lambda:
        def invoke(self, FunctionName, InvocationType, Payload):
            assert (FunctionName, InvocationType) == ("daily", "Event")
            queued.append(json.loads(Payload))
            return {"StatusCode": 202}

    class Ses:
        def send_email(self, **params):
            if params["Destination"]["ToAddresses"] == ["user0@example.com"]:
                raise TimeoutError("private marker")
            return client("ses").send_email(**params)

    client = boto3.client
    monkeypatch.setattr(daily.mail, "sender", Ses)
    monkeypatch.setattr(
        boto3,
        "client",
        lambda service, **kw: Lambda() if service == "lambda" else client(service, **kw),
    )
    for n in range(50):
        uid = f"{n:032x}"
        a = accounts.new(uid, f"user{n}@example.com", "Test", "en")
        a.update(ready=True, mail=n % 2 == 0)
        accounts.create(a)
        with readers.scope(uid):
            topics.add_topic("Cooking", "Food", "interest", ["cooking"])
    assert jobs.dispatch({})["queued"] == 50 and len(news) == 2
    assert len(queued) == 50
    for i, job in enumerate(queued):
        if i == 0:
            with pytest.raises(RuntimeError, match="Daily run failed"):
                daily.handler(job)
        else:
            assert daily.handler(job)["items"] == 0
        with readers.scope(job["reader"]):
            assert digest.get(job["day"])["items"] == []
    assert daily.handler(queued[0])["status"] == "already sent"
    assert daily.handler(queued[-1])["status"] == "already sent"
    assert len(news) == 2
    messages = sent_emails()
    assert len(messages) == 24 and all("unsubscribe/" in m.body for m in messages)
    assert {m.destinations["ToAddresses"][0] for m in messages} == {f"user{i}@example.com" for i in range(2, 50, 2)}
    totals = accounts.admin({})["usage"]
    assert totals["published"] == 50 and totals["sent"] == 24 and totals["failed"] == 1


def test_suspension_and_a_racing_onboarding_job_cannot_publish(news, monkeypatch):
    uid = "c" * 32
    account = accounts.new(uid, "user@example.com", "Test", "en")
    account.update(ready=True)
    accounts.create(account)
    jobs.dispatch({"refresh": True})
    with readers.scope(uid):
        topics.add_topic("Moon", "Space", "interest", ["moon"])

    def invoke(payload, session):
        assert daily.handler({"reader": uid})["status"] == "running"
        accounts.save(account, status="disabled", revoke=True)
        return {"error": "unavailable"}

    monkeypatch.setattr(daily.agents, "invoke_runtime", invoke)
    assert daily.handler({"reader": uid})["status"] == "inactive"
    assert not sent_emails()
    with readers.scope(uid):
        assert not digest.recent_days()
    assert daily.handler({"reader": uid, "day": "2020-12-01"})["status"] == "expired"
    with pytest.raises(PermissionError):
        daily.handler({})


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(datetime(2026, 3, 28, 23, 30, tzinfo=UTC), "2026-03-29"), (datetime(2026, 10, 24, 22, 30, tzinfo=UTC), "2026-10-25")],
)
def test_local_day_at_budapest_dst_changes(hour, expected, monkeypatch):
    class Fixed:
        @staticmethod
        def now(tz):
            return hour.astimezone(tz)

    monkeypatch.setattr(digest, "datetime", Fixed)
    assert digest.today() == expected


@pytest.mark.parametrize("stop", ["suspend", "pause"])
def test_account_or_operator_pause_at_the_write_boundary_cancels_publication(news, monkeypatch, stop):
    uid = "d" * 32
    a = accounts.new(uid, "paused@example.com", "Example", "en")
    a.update(ready=True)
    accounts.create(a)
    jobs.dispatch({"refresh": True})
    original = digest.store

    def stop_writes(*args, **kwargs):
        if stop == "suspend":
            accounts.save(a, revoke=True, status="disabled")
        else:
            accounts.table().update_item(
                Key={"pk": "CONTROL", "sk": "migration"},
                UpdateExpression="SET paused=:yes",
                ExpressionAttributeValues={":yes": True},
            )
        return original(*args, **kwargs)

    monkeypatch.setattr(digest, "store", stop_writes)
    monkeypatch.setattr(daily.agents, "invoke_runtime", lambda *args: {"error": "unavailable"})
    with readers.scope(uid):
        topics.add_topic("Moon", "Space", "interest", ["moon"])
        assert daily.run(digest.today())["status"] == "inactive"
        assert not digest.recent_days()
        assert not sent_emails()
        assert not list(accounts.rows(readers.partition("SEEN")))


@pytest.mark.parametrize("delay", [0.0, 0.12, 0.6])
def test_sandbox_paces_concurrent_senders_and_stops_at_quota(aws, monkeypatch, delay):
    from types import SimpleNamespace

    from quickread import mail

    clock = [100.0]
    quota = {"Max24HourSend": 200, "MaxSendRate": 1, "SentLast24Hours": 0}
    account = {"ProductionAccessEnabled": False, "SendingEnabled": True, "SendQuota": quota}

    def get_account():
        if clock[0] == 100.0:
            clock[0] += delay
        return account

    ses = SimpleNamespace(get_account=get_account)
    monkeypatch.setattr(mail, "directory", lambda: ses)
    monkeypatch.setattr(
        mail, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    )
    assert reserve() is ses
    first = clock[0]
    assert reserve() is ses
    assert 1 <= clock[0] - first < 3
    quota["SentLast24Hours"] = 200
    with pytest.raises(mail.Unavailable):
        reserve()
    quota["SentLast24Hours"] = 0
    account["ProductionAccessEnabled"] = True
    assert reserve() is None
    account["SendingEnabled"] = False
    with pytest.raises(mail.Unavailable):
        reserve()


def test_five_workers_and_a_security_code_claim_separate_slots_before_waiting(aws, monkeypatch):
    from types import SimpleNamespace

    from quickread import mail

    # Hold the clock still until all the callers have reserved their place.
    waits = []
    monkeypatch.setattr(mail, "time", SimpleNamespace(time=lambda: 100.0, sleep=waits.append))
    quota = {"Max24HourSend": 200, "MaxSendRate": 1, "SentLast24Hours": 0}
    ses = SimpleNamespace(get_account=lambda: {"SendingEnabled": True, "SendQuota": quota})
    monkeypatch.setattr(mail, "directory", lambda: ses)
    for _ in range(6):
        assert reserve() is ses
    assert waits == pytest.approx([1.5, 3, 4.5, 6, 7.5])

    accounts.table().put_item(Item={"pk": "LIMIT", "sk": "ses", "until_ms": 150_000})
    with pytest.raises(mail.Unavailable):
        reserve()
    assert len(waits) == 5
