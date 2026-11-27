"""One-off backfill of the quality ledger (specs/010-quality-ledger, FR-007): CloudWatch metric history, the last 30
days of podcast and digest check failures from the daily Lambda's log, and the stored ratings. Each suite and day
goes to one fixed key (backfill.jsonl), so running it again overwrites instead of duplicating.

Usage: uv run python scripts/ledger_backfill.py   (AWS credentials for the QuickRead account; LEDGER_BUCKET optional)
"""

import json
import os
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import boto3
from boto3.dynamodb.conditions import Key

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from quickread import ledger  # noqa: E402

NAMESPACE, LOG_GROUP, TZ = "QuickRead", "/aws/lambda/quickread-daily", ZoneInfo("Europe/Budapest")
RUN = ("Collected", "AlreadySent", "Repeats", "Candidates", "DigestItems", "FeedErrors", "DigestFallback", "MemoryErrors",
       "AgentSeconds", "GuardrailBlocked", "GuardrailUngrounded", "AudioFailed", "PodcastFallback")  # fmt: skip
JUDGE = ("LiveJudged", "LiveUnsupported", "LiveFaithfulness", "LiveNumbersInSource")


def metric_records(series, golden):
    """series: {metric name: {day: value}} -> {(suite, day): records}. Daily-run and judge numbers become one record a
    day (as the live writers do); golden metrics one record per metric and day."""
    out = defaultdict(list)
    days = sorted({d for values in series.values() for d in values})
    for day in days:
        run = {m: series[m][day] for m in RUN if day in series.get(m, {})}
        if run:
            out[("run", day)].append({"subject": "daily", "passed": run.get("DigestFallback", 0) == 0, "metrics": run})
        judge = {m: series[m][day] for m in JUDGE if day in series.get(m, {})}
        if judge:
            out[("live_judge", day)].append({"subject": "daily", "score": judge.get("LiveFaithfulness"), "metrics": judge})
    for name, values in golden.items():
        for day, v in values.items():
            out[("golden_live", day)].append({"subject": name, "score": v})
    return out


def log_records(rows):
    """Logs Insights rows ({'@timestamp', '@message'}) of the daily Lambda -> {(suite, day): records}."""
    out = defaultdict(list)
    for row in rows:
        try:
            msg = json.loads(row["@message"])
        except ValueError:
            continue
        day = datetime.fromisoformat(row["@timestamp"].replace(" ", "T")).replace(tzinfo=UTC).astimezone(TZ).date().isoformat()
        if msg.get("message", "").startswith("podcast failed"):
            suite, subject, text = "podcast_check", "podcast", msg.get("errorMessage") or ""
        elif msg.get("message", "").startswith("falling back"):
            suite, subject, text = "digest_check", "digest", msg["message"].removeprefix("falling back: ")
        else:
            continue
        attempt = 3 if "failed validation" in text else 0  # MAX_SUBMITS spent, or never submitted / call failed
        out[(suite, day)].append(
            {
                "subject": subject,
                "attempt": attempt,
                "passed": False,
                "codes": ledger.codes([text]) if attempt else ["error"],
                "detail": text,
            }
        )
    return out


def feedback_records(items):
    out = defaultdict(list)
    for it in items:
        out[("feedback", it["day"])].append(
            {"subject": it["url"], "passed": it["rating"] == "up", "detail": it.get("topic") or None}
        )
    return out


def daily_series(cw, metrics, stat):
    """{name: {day: value}} for metrics (dicts with MetricName, Dimensions) over CloudWatch's 455 days."""
    # buckets start at midnight UTC, so the 06:00 UTC run lands on its own day. Stay within the 455 days CloudWatch keeps:
    # a start beyond that shifts every bucket a day back. boto3 returns local-time timestamps, hence astimezone(UTC).
    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    queries = [{"Id": f"m{i}", "Label": m["MetricName"], "MetricStat": {"Metric": {"Namespace": NAMESPACE, **m}, "Period": 86400,
                "Stat": stat(m["MetricName"])}} for i, m in enumerate(metrics)]  # fmt: skip
    series = {}
    for page in cw.get_paginator("get_metric_data").paginate(
        MetricDataQueries=queries, StartTime=end - timedelta(days=455), EndTime=end
    ):
        for r in page["MetricDataResults"]:
            series.setdefault(r["Label"], {}).update(
                {t.astimezone(UTC).date().isoformat(): v for t, v in zip(r["Timestamps"], r["Values"], strict=True)}
            )
    return series


def insights(logs, query, days=30):
    end = int(time.time())
    qid = logs.start_query(logGroupName=LOG_GROUP, startTime=end - days * 86400, endTime=end, queryString=query, limit=10000)[
        "queryId"
    ]
    while (res := logs.get_query_results(queryId=qid))["status"] in ("Scheduled", "Running"):
        time.sleep(1)
    return [{f["field"]: f["value"] for f in row} for row in res["results"]]


def live_exists(s3, bucket, suite, day):
    """True when the day already has records from the live writers (anything but backfill.jsonl)."""
    found = s3.list_objects_v2(Bucket=bucket, Prefix=f"ledger/suite={suite}/dt={day}/").get("Contents", [])
    return any(not o["Key"].endswith("/backfill.jsonl") for o in found)


def main():
    account = boto3.client("sts").get_caller_identity()["Account"]
    os.environ.setdefault("LEDGER_BUCKET", f"quickread-quality-{account}")
    cw = boto3.client("cloudwatch")
    listed = [m for page in cw.get_paginator("list_metrics").paginate(Namespace=NAMESPACE) for m in page["Metrics"]]
    plain = [m for m in listed if not m["Dimensions"] and m["MetricName"] in RUN + JUDGE]
    golden = [m for m in listed if m["Dimensions"] == [{"Name": "Suite", "Value": "golden"}]]
    gauge = {"AgentSeconds", "LiveFaithfulness", "LiveNumbersInSource"}  # averages; the rest are daily counts
    found = metric_records(
        daily_series(cw, plain, lambda n: "Average" if n in gauge else "Sum") if plain else {},
        daily_series(cw, golden, lambda n: "Average") if golden else {},
    )
    rows = insights(boto3.client("logs"), "fields @timestamp, @message | filter @message like /podcast failed|falling back/")
    for k, v in log_records(rows).items():
        found[k] += v
    table = boto3.resource("dynamodb").Table(os.environ.get("TABLE_NAME", "quickread"))
    for k, v in feedback_records(table.query(KeyConditionExpression=Key("pk").eq("FEEDBACK"))["Items"]).items():
        found[k] += v
    counts, s3, bucket = defaultdict(int), boto3.client("s3"), os.environ["LEDGER_BUCKET"]
    for (suite, day), records in sorted(found.items()):
        if live_exists(s3, bucket, suite, day):
            print(f"skipped {suite} {day}: live records exist")  # the backfill must never double-count a day
            continue
        if ledger.write(suite, day, records, source="backfill", key="backfill.jsonl"):
            counts[suite] += len(records)
        else:
            print(f"NOT written: {suite} {day}")
    print("backfilled:", dict(counts) or "nothing")


if __name__ == "__main__":
    main()
