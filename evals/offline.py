"""Offline evals (no AWS): selection quality, topic-change scenarios, adversarial agent output.

Usage: python evals/offline.py   (exits 1 if any metric misses its bar)
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from quickread import collect, digest as dg, rank  # noqa: E402

DATA = ROOT / "data"


def load_articles():
    return [json.loads(line) for line in (DATA / "articles.jsonl").read_text().splitlines() if line.strip()]


def selection():
    """English filter accuracy, precision@10, non-interest leaks in the top 15, recall@15 (info)."""
    articles, topics = load_articles(), json.loads((DATA / "topics.json").read_text())
    english = [a for a in articles if collect.is_english(f"{a['title']} {a['excerpt']}")]
    lang_ok = sum((a in english) == (a["lang"] == "en") for a in articles) / len(articles)
    ranked = rank.rank(english, topics, limit=40)
    top10, top15 = ranked[:10], ranked[:15]
    wanted = [a for a in articles if a["label"] == "interested" and a["lang"] == "en"]
    p10 = sum(a["label"] == "interested" for a in top10) / max(len(top10), 1)
    leaks = [a["title"] for a in top15 if a["label"] == "not_interested"]
    recall = sum(a["label"] == "interested" for a in top15) / len(wanted)
    misses = [a["title"] for a in top10 if a["label"] != "interested"]
    return [
        ("english filter accuracy", lang_ok, ">=", 0.95, ""),
        ("precision@10", p10, ">=", 0.70, f"wrong picks: {misses}" if misses else ""),
        ("non-interest leaks in top 15", len(leaks), "==", 0, "; ".join(leaks)),
        ("recall@15 (info)", recall, ">=", 0.0, ""),
    ]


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
    articles, topics = load_articles(), json.loads((DATA / "topics.json").read_text())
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


def main():
    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "eu-central-1",
        "TABLE_NAME": "quickread-eval",
    }.items():
        os.environ[k] = v  # moto only; never touch a real account
    os.environ.pop("AWS_PROFILE", None)
    ok = True
    print(f"{'metric':34} {'value':>7}  bar")
    for name, value, op, bar, note in selection() + topic_scenarios() + adversarial():
        passed = value >= bar if op == ">=" else value == bar
        ok &= passed
        print(f"{name:34} {value:7.2f}  {op} {bar:<5} {'PASS' if passed else 'FAIL'}" + (f"  ({note})" if note else ""))
    print("offline evals:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
