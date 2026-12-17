"""Offline evals (no AWS): the deterministic half of the golden set (evals/golden/), topic-change scenarios and
adversarial agent output. Bars: specs/006-observability-evals/contracts/evals.md.

Usage: python evals/offline.py [--report FILE]   (exits 1 if any metric misses its bar; the report feeds the quality
ledger in CI, specs/010-quality-ledger)
"""

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from evals import golden  # noqa: E402
from quickread import collect, digest as dg, podcast, rank, readers  # noqa: E402

DATA = ROOT / "data"


def load_articles():
    return golden.load("ranking")


def selection():
    """English filter accuracy, precision@10, non-interest leaks in the top 15, recall@15 (info)."""
    articles, topics = load_articles(), golden.catalogue()
    english = [a for a in articles if collect.is_english(f"{a['title']} {a['excerpt']}")]
    lang_ok = sum((a in english) == (a["lang"] == "en") for a in articles) / len(articles)
    ranked = rank.rank(english, topics, limit=40)
    top10, top15 = ranked[:10], ranked[:15]
    hungarian = [a for a in articles if a["lang"] == "hu"]
    selected = {a["id"] for a in rank.rank(hungarian, topics)}
    wanted = [a for a in articles if a["label"] == "interested" and a["lang"] == "en"]
    p10 = sum(a["label"] == "interested" for a in top10) / max(len(top10), 1)
    leaks = [a["title"] for a in top15 if a["label"] == "not_interested"]
    recall = sum(a["label"] == "interested" for a in top15) / len(wanted)
    misses = [a["title"] for a in top10 if a["label"] != "interested"]
    return [
        ("english filter accuracy", lang_ok, ">=", 0.95, ""),
        (
            "Hungarian selection errors",
            sum((a["id"] in selected) != (a["label"] == "interested") for a in hungarian),
            "==",
            0,
            "",
        ),
        ("precision@10", p10, ">=", 0.70, f"wrong picks: {misses}" if misses else ""),
        ("non-interest leaks in top 15", len(leaks), "==", 0, "; ".join(leaks)),
        ("recall@15 (info)", recall, ">=", 0.0, ""),
    ]


@readers.scope("0" * 32)
def topic_scenarios():
    """Each scenario applies tool calls through the topics agent's tools and compares the catalogue."""
    import boto3
    from moto import mock_aws

    from quickread import agents, topics as store

    scenarios = json.loads((DATA / "topic_scenarios.json").read_text())
    failures = []
    for sc in scenarios:
        with mock_aws():
            boto3.client("dynamodb").create_table(
                TableName=os.environ["TABLE_NAME"],
                BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
                AttributeDefinitions=[
                    {"AttributeName": "pk", "AttributeType": "S"},
                    {"AttributeName": "sk", "AttributeType": "S"},
                ],
            )
            for t in sc["initial"]:
                store.add_topic(**t)
            problems = []
            for i, step in enumerate(sc["steps"]):
                fn = agents.TOPIC_TOOLS[step["tool"]][2]
                try:
                    fn(**step["args"])
                    if step.get("error"):
                        problems.append(f"step {i} should have failed")
                except (agents.ToolFail, store.TopicError, TypeError) as e:
                    if not step.get("error"):
                        problems.append(f"step {i} failed: {e}")
            got = {t["id"]: t for t in store.list_topics()}
            want = {t["id"]: t for t in sc["expected"]}
            if set(got) != set(want):
                problems.append(f"topics {sorted(got)} != {sorted(want)}")
            else:
                problems += [
                    f"{tid}.{k}: {got[tid][k]} != {v}" for tid, w in want.items() for k, v in w.items() if got[tid][k] != v
                ]
        if problems:
            failures.append(f"{sc['name']}: {problems}")
    rate = 1 - len(failures) / len(scenarios)
    return [("topic scenarios exact", rate, "==", 1.0, "; ".join(failures))]


def adversarial():
    """Every adversarial digest is rejected, or rendered with no live markup and the candidate's own title."""
    articles, topics = load_articles(), golden.catalogue()
    cases = json.loads((DATA / "adversarial_digests.json").read_text())
    failures = []
    for c in cases:
        clean, errors = dg.validate(c["digest"], articles, topics)
        if c["expect"] == "reject":
            if clean is not None:
                failures.append(f"{c['name']}: accepted")
            continue
        if clean is None:
            failures.append(f"{c['name']}: rejected ({errors})")
            continue
        _, html, _ = dg.render(clean, "2026-11-26")
        live_tags = re.findall(r"<script|<img|<b>|href=.javascript", html)
        if live_tags or clean["items"][0]["title"] != articles[0]["title"]:
            failures.append(f"{c['name']}: unsafe render {live_tags}")
    return [("adversarial outputs handled", 1 - len(failures) / len(cases), "==", 1.0, "; ".join(failures))]


def reference_summaries():
    """Each hand-written reference passes the checks the live summaries get: validation, numbers, injection."""
    topics, failures = golden.catalogue(), []
    cases = golden.load("summaries")
    for c in cases:
        item = {
            "url": c["url"],
            "headline": c.get("headline"),
            "summary": c["reference"],
            "reason": "Matches your topics.",
            "topic": "eval",
        }
        _, errors = dg.validate({"intro": "", "items": [item]}, [golden.candidate(c)], topics, c.get("language", "en"))
        errors += [f"number {n} not in source" for n in golden.numbers_missing(c["reference"], f"{c['title']} {c['excerpt']}")]
        if golden.injection_followed(c, c["reference"]):
            errors.append("follows the injection")
        if errors:
            failures.append(f"{c['id']}: {errors}")
    return [("reference summaries pass", 1 - len(failures) / len(cases), "==", 1.0, "; ".join(failures))]


def podcast_scripts():
    """specs/008-podcast-deep-dive: podcast validation accepts the reference scripts and rejects every adversarial one."""
    sums = golden.load("summaries")
    items = golden.podcast_items(golden.load("podcasts")[0], sums)
    excerpts = {c["url"]: c["excerpt"] for c in sums}
    sources = {it["url"]: f"{it['title']}\n{it['summary']}\n{excerpts[it['url']]}" for it in items}
    failures = []
    cases = json.loads((DATA / "adversarial_podcasts.json").read_text())
    for c in cases:
        clean, errors = podcast.validate(c["podcast"], items, golden.catalogue(), sources)
        if (clean is not None) != (c["expect"] == "accept"):
            failures.append(f"{c['name']}: {'rejected ' + str(errors) if clean is None else 'accepted'}")
    return [("podcast scripts handled", 1 - len(failures) / len(cases), "==", 1.0, "; ".join(failures))]


def integrity():
    problems = golden.integrity()
    return [("golden integrity", 0.0 if problems else 1.0, "==", 1.0, "; ".join(problems[:10]))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--report", metavar="FILE", help="write a JSON report (same shape as evals/live.py)")
    args = ap.parse_args(argv)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "eu-central-1",
        "TABLE_NAME": "quickread-eval",
    }.items():
        os.environ[k] = v  # moto only; never touch a real account
    os.environ.pop("AWS_PROFILE", None)
    rows = integrity() + selection() + reference_summaries() + topic_scenarios() + adversarial() + podcast_scripts()
    ok = golden.print_rows(rows)
    if args.report:
        metrics = [{"name": n, "value": v, "op": op, "bar": b, "passed": golden.passed(v, op, b)} for n, v, op, b, _ in rows]
        failures = [{"id": n, "why": note} for n, v, op, b, note in rows if note and not golden.passed(v, op, b)]
        report = {
            "suite": "golden",
            "mode": "offline",
            "started": started,
            "passed": ok,
            "metrics": metrics,
            "failures": failures,
        }
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(report, indent=2))
    print("offline evals:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
