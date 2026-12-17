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

from quickread import accounts, feedback, rank, readers, stories, topics
from quickread.readers import partition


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
        Item={"pk": partition("RANKING"), "sk": run["day"], "data": json.dumps(run), "ttl": int(time.time()) + 90 * 86400}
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
            Item={
                "pk": partition("BLIND"),
                "sk": pair["id"],
                "urls": [it["url"] for it in pair["items"]],
                "answer": answer,
                "sharing": feedback.sharing(),
            },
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


def win_interval(wins, decisive):
    """Wilson interval for the proportion of decisive pairs won."""
    if not decisive:
        return None
    p, z = wins / decisive, 1.96
    width = z * (p * (1 - p) / decisive + z * z / (4 * decisive**2)) ** 0.5
    return [max(0, min(1, (p + z * z / (2 * decisive) + sign * width) / (1 + z * z / decisive))) for sign in (-1, 1)]


def report(day, *, shared=False):
    runs, answers = recent(day)
    if shared:
        period = feedback.sharing()
        if not period or not runs:
            return None
        answers = {k: v for k, v in answers.items() if v.get("sharing") == period}
    historical = {(v["day"], v["url"]): int(v["rating"] == "up") for v in (feedback.shared() if shared else feedback.ratings())}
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
    if shared:
        included = {d for d, _ in historical} | {d for d, _ in independent}
        runs = [r for r in runs if r["day"] in included]
        if not runs:
            return None
    latest = runs[-1]
    moves = []
    for url, item in [] if shared else latest["items"].items():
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
    return {
        "interval": win_interval(wins, decisive),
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


def aggregate(day):
    """Report only group statistics. Do not retain individual rankings in the QA bucket."""
    reports = []
    surveys = []
    for a in accounts.rows("ACCOUNT"):
        if not a["consent"] or a["status"] != "active":
            continue
        with readers.scope(a["sk"]):
            result = report(day, shared=True)
            if feedback.sharing() != a["sharing"]:
                continue
            if a.get("survey"):
                surveys.append(a["survey"])
            if result:
                reports.append(result)
    calibration = (
        {"calibration": {k: sum(int(r.get(k, 0)) for r in surveys) for k in ("more", "less", "skip")}}
        if len(surveys) >= 3
        else {}
    )
    if len(reports) < 3:
        return (
            {
                "day": day,
                "history": [],
                "moves": [],
                "scores": {},
                "month": 0,
                "shadow": 0,
                "wins": 0,
                "decisive": 0,
                "judgments": 0,
                **calibration,
            }
            if calibration
            else {}
        )
    history = []
    for date_ in sorted({h["day"] for r in reports for h in r["history"]}):
        rows = [h for r in reports for h in r["history"] if h["day"] == date_]
        if len(rows) < 3:
            continue
        voted = [h for h in rows if h["votes"]]
        votes = sum(h["votes"] for h in voted) if len(voted) >= 3 else 0
        history.append(
            {
                "day": date_,
                "mode": "combined",
                "votes": votes,
                "approval": sum(h["approval"] * h["votes"] for h in voted) / votes if votes else None,
                "diversity": {k: round(mean(h["diversity"][k] for h in rows), 1) for k in rows[0]["diversity"]},
                **{k: round(sum(h[k] for h in rows), 4) for k in ("cost", "tokens", "seconds", "leaks", "errors")},
            }
        )
    scores = {}
    for kind, rankings in reports[0]["scores"].items():
        scores[kind] = {}
        for name in rankings:
            entries = [r["scores"][kind][name] for r in reports if r["scores"][kind][name]["days"]]
            if len(entries) < 3:
                continue
            scores[kind][name] = {
                "days": sum(e["days"] for e in entries),
                "precision": mean(e["precision"] for e in entries),
                "ndcg": mean(values) if len(values := [e["ndcg"] for e in entries if e["ndcg"] is not None]) >= 3 else None,
            }
    blind = [r for r in reports if r["judgments"]]
    decisive = [r for r in blind if r["decisive"]]
    wins = sum(r["wins"] for r in decisive) if len(decisive) >= 3 else 0
    pairs = sum(r["decisive"] for r in decisive) if len(decisive) >= 3 else 0
    return {
        "day": day,
        "history": history,
        **calibration,
        "scores": scores,
        "moves": [],
        "month": sum(r["month"] for r in reports),
        "shadow": sum(r["shadow"] for r in reports),
        "judgments": sum(r["judgments"] for r in blind) if len(blind) >= 3 else 0,
        "decisive": pairs,
        "wins": wins,
        "interval": win_interval(wins, pairs),
    }


def publish(day):
    if not os.getenv("LEDGER_BUCKET"):
        return
    try:
        boto3.client("s3").put_object(
            Bucket=os.environ["LEDGER_BUCKET"],
            Key="ledger/learning/aggregate.json",
            Body=json.dumps(aggregate(day)).encode(),
            ContentType="application/json",
        )
    except Exception as exc:
        logging.warning("Learning report unavailable (%s)", type(exc).__name__)
