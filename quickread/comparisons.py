"""Private 90-day ranking snapshots. Comparison judgments never enter feedback."""

import json
import logging
import os
import secrets
import time
from datetime import date, timedelta
from math import log2
from statistics import mean

import boto3

from quickread import feedback, rank, stories, topics


def snapshot(run):
    orders = run["orders"]
    base = orders["baseline"][:10]
    personal = orders["personalized"][:10]
    pairs = []
    while base and personal and run["mode"] != "baseline":
        a, b = base[0], personal[0]
        if a != b:
            pairs.append([a, b] if secrets.randbits(1) else [b, a])
        base = [url for url in base if url not in (a, b)]
        personal = [url for url in personal if url not in (a, b)]
    run["pairs"] = pairs
    topics.table().put_item(
        Item={"pk": "RANKING", "sk": run["day"], "data": json.dumps(run), "ttl": int(time.time()) + 90 * 86400}
    )


def recent(day):
    cutoff = (date.fromisoformat(day) - timedelta(days=89)).isoformat()
    runs = [json.loads(row["data"]) for row in stories.rows("RANKING", cutoff) if row["sk"] <= day]
    answers = {row["sk"]: row for row in stories.rows("BLIND", cutoff)}
    return runs, answers


def queue(day):
    runs, answers = recent(day)
    catalogue = topics.list_topics()
    result = []
    for run in reversed(runs):
        for i, pair in enumerate(run["pairs"]):
            key = f"{run['day']}#{i}"
            if key in answers or any(rank.blocked(stories.text(run["items"][url], " "), catalogue) for url in pair):
                continue
            result.append({"id": key, "items": [{"url": url, "title": run["items"][url]["title"]} for url in pair]})
            if len(result) == 5:
                return result
    return result


def judge(data, day):
    answer = data.get("answer")
    pair = next((p for p in queue(day) if p["id"] == data.get("id")), None)
    if not pair or answer not in ("0", "1", "both", "neither", "skip"):
        raise ValueError("Invalid or expired comparison.")
    db = topics.table()
    try:
        db.put_item(
            Item={"pk": "BLIND", "sk": pair["id"], "urls": [it["url"] for it in pair["items"]], "answer": answer},
            ConditionExpression="attribute_not_exists(pk)",
        )
    except db.meta.client.exceptions.ConditionalCheckFailedException as exc:
        raise ValueError("Comparison already answered.") from exc


def scores(runs, labels):
    names = ("original", "baseline", "personalized")
    precision = {k: [] for k in names}
    ndcg = {k: [] for k in names}
    for run in runs:
        union = {u for order in run["orders"].values() for u in order[:10]}
        if not union or not all((run["day"], u) in labels for u in union):
            continue
        relevant = sum(labels[run["day"], u] for u in union)
        for name in names:
            values = [labels[run["day"], url] for url in run["orders"][name][:10]]
            precision[name].append(mean(values))
            ideal = sum(1 / log2(i + 2) for i in range(min(len(values), relevant)))
            if ideal:
                ndcg[name].append(sum(v / log2(i + 2) for i, v in enumerate(values)) / ideal)
    return {
        name: {
            "days": len(precision[name]),
            "precision": mean(precision[name]) if precision[name] else None,
            "ndcg": mean(ndcg[name]) if ndcg[name] else None,
        }
        for name in names
    }


def report(day):
    runs, answers = recent(day)
    historical = {(v["day"], v["url"]): int(v["rating"] == "up") for v in feedback.ratings()}
    independent = {}
    wins = decisive = 0
    for run in runs:
        for i, pair in enumerate(run["pairs"]):
            row = answers.get(f"{run['day']}#{i}")
            if not row or row["answer"] == "skip" or row["urls"] != pair:
                continue
            answer = row["answer"]
            for j, url in enumerate(pair):
                independent[run["day"], url] = int(answer in ("both", str(j)))
            if answer in ("0", "1"):
                decisive += 1
                winner = next(u for u in run["orders"]["personalized"] if u in pair)
                wins += pair[int(answer)] == winner
    latest = runs[-1]
    moves = []
    for url, item in latest["items"].items():
        positions = {name: urls.index(url) + 1 if url in urls else None for name, urls in latest["orders"].items()}
        if len(set(positions.values())) > 1:
            moves.append({k: item[k] for k in ("title", "rules", "percent")} | {"positions": positions})
    history = []
    for run in runs:
        votes = [v for (d, _), v in historical.items() if d == run["day"]]
        history.append(
            {k: run[k] for k in ("day", "mode", "diversity", "leaks", "cost", "seconds")}
            | {
                "votes": len(votes),
                "approval": mean(votes) if votes else None,
                "tokens": run.get("tokens", 0),
                "errors": run.get("errors", 0),
            }
        )
    interval = None
    if decisive:
        # Wilson interval for the proportion of decisive pairs won.
        p = wins / decisive
        z = 1.96
        width = z * (p * (1 - p) / decisive + z * z / (4 * decisive**2)) ** 0.5
        interval = [max(0, min(1, (p + z * z / (2 * decisive) + sign * width) / (1 + z * z / decisive))) for sign in (-1, 1)]
    return {
        "interval": interval,
        "day": day,
        "history": history,
        "moves": moves,
        "wins": wins,
        "decisive": decisive,
        "judgments": len(independent) // 2,
        "shadow": sum(r["mode"] == "shadow" for r in runs),
        "month": sum(r["cost"] for r in runs if r["day"][:7] == day[:7]),
        "scores": {"independent": scores(runs, independent), "historical": scores(runs, historical)},
    }


def publish(day, metrics):
    try:
        data = report(day)
        metrics.update(LearningMonthUsd=data["month"], BlindWins=data["wins"], BlindDecisions=data["decisive"])
        if os.getenv("LEDGER_BUCKET"):
            boto3.client("s3").put_object(
                Bucket=os.environ["LEDGER_BUCKET"],
                Key="ledger/learning/latest.json",
                Body=json.dumps(data).encode(),
                ContentType="application/json",
            )
    except Exception as exc:  # noqa: BLE001 - analytics cannot interrupt delivery
        logging.warning("Learning report unavailable (%s)", type(exc).__name__)
        metrics["LearningErrors"] += 1
