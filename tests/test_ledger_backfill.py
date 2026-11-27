import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("ledger_backfill", Path(__file__).parent.parent / "scripts" / "ledger_backfill.py")
backfill = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backfill)


def test_metrics_become_daily_run_judge_and_golden_records():
    series = {"DigestItems": {"2026-11-27": 7.0}, "PodcastFallback": {"2026-11-27": 1.0}, "LiveFaithfulness": {"2026-11-26": 0.8}}
    out = backfill.metric_records(series, {"podcasts produced": {"2026-11-26": 0.95}})
    assert out[("run", "2026-11-27")] == [
        {"subject": "daily", "passed": True, "metrics": {"DigestItems": 7.0, "PodcastFallback": 1.0}}
    ]
    assert out[("live_judge", "2026-11-26")] == [{"subject": "daily", "score": 0.8, "metrics": {"LiveFaithfulness": 0.8}}]
    assert out[("golden_live", "2026-11-26")] == [{"subject": "podcasts produced", "score": 0.95}]


def test_log_lines_become_check_failures_on_the_budapest_day():
    podcast = {"message": "podcast failed; reading the digest instead",
               "errorMessage": "podcast failed validation: the segments must cover 3 different topics; repeat a topic only …"}  # fmt: skip
    digest = {"message": "falling back: ['TimeoutError: read timeout']"}
    rows = [
        {"@timestamp": "2026-11-27 06:02:18.000", "@message": json.dumps(podcast)},
        {"@timestamp": "2026-11-26 23:30:00.000", "@message": json.dumps(digest)},  # 00:30 in Budapest
        {"@timestamp": "2026-11-27 06:02:19.000", "@message": "not json"},
    ]
    out = backfill.log_records(rows)
    [p] = out[("podcast_check", "2026-11-27")]
    assert (p["attempt"], p["codes"], p["passed"]) == (3, ["topic_repeat"], False)
    [d] = out[("digest_check", "2026-11-27")]
    assert (d["attempt"], d["codes"]) == (0, ["error"])


def test_ratings():
    out = backfill.feedback_records([{"day": "2026-11-27", "url": "https://a.example/1", "rating": "down", "topic": "GTA"}])
    assert out[("feedback", "2026-11-27")] == [{"subject": "https://a.example/1", "passed": False, "detail": "GTA"}]


def test_a_day_with_live_records_is_not_backfilled(ledger_bucket):
    import boto3

    from quickread import ledger

    s3 = boto3.client("s3")
    assert not backfill.live_exists(s3, "ledger", "run", "2026-11-28")
    ledger.write("run", "2026-11-28", [{"subject": "daily"}], source="backfill", key="backfill.jsonl")
    assert not backfill.live_exists(s3, "ledger", "run", "2026-11-28")  # a re-run may overwrite its own file
    ledger.write("run", "2026-11-28", [{"subject": "daily"}])
    assert backfill.live_exists(s3, "ledger", "run", "2026-11-28")


def test_daily_buckets_start_at_midnight_utc():
    from datetime import datetime, timedelta, timezone

    seen = {}

    class CW:
        def get_paginator(self, name):
            return self

        def paginate(self, **kw):
            seen.update(kw)
            local = datetime(2026, 11, 27, 1, 0, tzinfo=timezone(timedelta(hours=1)))  # boto3 gives local time: 00:00 UTC
            return [{"MetricDataResults": [{"Label": "DigestItems", "Timestamps": [local], "Values": [7.0]}]}]

    series = backfill.daily_series(CW(), [{"MetricName": "DigestItems", "Dimensions": []}], lambda n: "Sum")
    assert seen["StartTime"].hour == seen["StartTime"].minute == 0 and seen["EndTime"].hour == 0
    assert seen["EndTime"] - seen["StartTime"] == timedelta(days=455)  # CloudWatch's retention: a day more shifts buckets
    assert series == {"DigestItems": {"2026-11-27": 7.0}}
