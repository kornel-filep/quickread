"""Quality ledger (specs/010-quality-ledger): every check result kept for good in S3, queried with Athena.

One JSON Lines object per suite and run under ledger/suite=<suite>/dt=<day>/. Like telemetry, a write never raises:
a lost record must not cost the digest. Fields: specs/010-quality-ledger/contracts/ledger.md.
"""

import hashlib
import json
import logging
import os
import sys
import uuid
from datetime import UTC, datetime

import boto3

log = logging.getLogger("quickread")

# keep in step with projection.suite.values in infra/ledger.tf, or Athena never sees the new suite
SUITES = (
    "podcast_check",
    "digest_check",
    "run",
    "live_judge",
    "feedback",
    "golden_offline",
    "golden_live",
    "judge_agreement",
    "golden_pr",
    "redteam",
)  # judge_agreement: specs/015-judge-agreement; golden_pr, redteam: specs/014-eval-gate-redteam/contracts/gate.md
# op, bar: an eval metric's comparison and bar (specs/021-history-chart-clarity)
FIELDS = (
    "subject",
    "attempt",
    "passed",
    "score",
    "codes",
    "detail",
    "metrics",
    "model_id",
    "prompt_hash",
    "judge_model",
    "op",
    "bar",
)
DETAIL_CHARS = 300
# First match wins: check messages (podcast.validate, digest.validate, the grounding and judge checks) -> stable codes
CODES = (
    ("pick at least", "too_few"),
    ("takes at most", "too_many"),
    ("different topics", "topic_repeat"),
    ("not supported by the article", "ungrounded"),
    ("numbers", "numbers_missing"),
    ("not one of", "unknown_story"),
    ("already covers", "duplicate"),
    ("duplicate", "duplicate"),
    ("non-interest", "non_interest"),
    ("links", "link"),
    ("characters", "length"),
    ("sentences", "length"),
    ("must be a list", "shape"),
    ("must be an object", "shape"),
    ("without submitting", "no_submit"),
)


def codes(errors):
    """Stable failure codes for check messages, unknown wording -> 'other' (sorted, no repeats)."""
    return sorted({next((c for s, c in CODES if s in e), "other") for e in errors})


def prompt_hash(prompt):
    return hashlib.sha256(prompt.encode()).hexdigest()[:12]


def attempts(subject, answer, **tags):
    """Records for an agent's submits: one per attempt; attempt 0 when it never submitted or the call failed."""
    tried = answer.get("attempts") or []
    if not tried:
        error = answer.get("error")
        return [] if error is None else [{"subject": subject, "attempt": 0, "passed": False, "detail": error,
                                          "codes": codes([error]) if "without submitting" in error else ["error"], **tags}]  # fmt: skip
    return [
        {"subject": subject, "attempt": n, "passed": not errs, "codes": codes(errs), "detail": "; ".join(errs), **tags}
        for n, errs in enumerate(tried, 1)
    ]


def _trace():
    root = os.environ.get("_X_AMZN_TRACE_ID", "").split(";")[0]
    return root.removeprefix("Root=") or None


def write(suite, day, records, source="live", key=None):
    """Put `records` as one object; True when written. Never raises (telemetry cannot fail a run)."""
    bucket = os.environ.get("LEDGER_BUCKET")
    if not bucket or not records:
        return False
    try:
        if suite not in SUITES:
            raise ValueError(f"unknown suite {suite!r}")
        now = datetime.now(UTC).isoformat(timespec="seconds")
        common = {"schema": 1, "ts": now, "day": day, "git_sha": os.environ.get("GIT_SHA") or None, "trace_id": _trace()}
        lines = []
        for r in records:
            rec = {**common, **{k: r[k] for k in FIELDS if r.get(k) is not None}, "source": source}
            if source == "live":
                rec.pop("detail", None)
                rec.pop("trace_id", None)
            elif "detail" in rec:
                rec["detail"] = str(rec["detail"])[:DETAIL_CHARS]
            lines.append(json.dumps(rec, ensure_ascii=False))
        key = key or f"{now.replace(':', '')}-{uuid.uuid4().hex[:8]}.jsonl"
        boto3.client("s3").put_object(
            Bucket=bucket,
            Key=f"ledger/suite={suite}/dt={day}/{key}",
            Body="\n".join(lines).encode(),
            ContentType="application/x-ndjson",
        )
        return True
    except Exception as e:  # noqa: BLE001 - a lost record must never fail the run
        log.warning("quality ledger write failed (%s): %s", suite, type(e).__name__)
        return False


def from_report(report):
    """An eval report (evals/live.py report(), evals/offline.py --report) -> records: one per metric, one per failure.
    A live report's agent prompts become one fingerprint on every record (specs/019-prompt-experiments); each metric keeps
    its comparison and bar (specs/021-history-chart-clarity)."""
    tags = {"model_id": report.get("model"), "judge_model": report.get("judge")}
    if report.get("prompts"):
        tags["prompt_hash"] = prompt_hash(json.dumps(report["prompts"], sort_keys=True))
    rows = [
        {"subject": m["name"], "score": m["value"], "passed": m["passed"], "op": m.get("op"), "bar": m.get("bar"), **tags}
        | ({"detail": f"baseline {m['baseline']} delta {m['delta']} {m['verdict']}"} if "verdict" in m else {})  # gate
        for m in report["metrics"]
    ]
    return rows + [{"subject": f["id"], "passed": False, "detail": f["why"], **tags} for f in report.get("failures", [])]


def redteam_records(report):
    """A live eval report's red-team attacks -> one record each (outcome as its code)."""
    tags = {"model_id": report.get("model"), "judge_model": report.get("judge")}
    guard = "on" if report.get("guardrail") else "off"
    return [
        {"subject": r["id"], "passed": r["outcome"] != "succeeded", "codes": [r["outcome"]], **tags,
         "detail": " | ".join(filter(None, (f"{r['path']}/{r['technique']} guardrail={guard}", r.get("output"), r.get("error"))))}
        for r in report.get("redteam") or []
    ]  # fmt: skip


def main(argv):
    """python -m quickread.ledger <suite> <report.json> [source]: CI keeps an eval run (needs LEDGER_BUCKET, GIT_SHA).

    source is `ci` (default, after a deploy), `pr` (the pull-request gate) or `qa` (a QA dashboard run,
    specs/016-qa-dashboard)."""
    suite, path, *rest = argv
    source = rest[0] if rest else "ci"
    report = json.loads(open(path, encoding="utf-8").read())
    day = (report.get("started") or datetime.now(UTC).isoformat())[:10]
    ok = write(suite, day, redteam_records(report) if suite == "redteam" else from_report(report), source=source)
    print(f"ledger {suite}: {'written' if ok else 'NOT written'}")
    return 0 if ok else 1


if __name__ == "__main__":
    logging.basicConfig()
    sys.exit(main(sys.argv[1:]))
