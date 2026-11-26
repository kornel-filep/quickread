"""Live evals: both agents against the real model on Bedrock (needs AWS credentials with Bedrock access).

Usage: AWS_PROFILE=... BEDROCK_REGION=eu-central-1 python evals/live.py   (exits 1 below a bar)
Topic chats run against an in-memory (moto) table, so no AWS resources are needed besides Bedrock.
"""

import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

import boto3  # noqa: E402

from quickread import agents, collect, rank, topics as store  # noqa: E402

DATA = ROOT / "data"
JUDGE_MODEL = os.environ.get("JUDGE_MODEL_ID", "eu.amazon.nova-pro-v1:0")


def bedrock_client():
    """Resolve real credentials now, before moto swaps in fake ones."""
    region = os.environ.get("BEDROCK_REGION") or boto3.Session().region_name or "eu-central-1"
    c = boto3.Session().get_credentials()
    if c is None:
        sys.exit("No AWS credentials found. Sign in (aws sso login / AWS_PROFILE) and retry.")
    c = c.get_frozen_credentials()
    return boto3.client(
        "bedrock-runtime",
        region_name=region,
        aws_access_key_id=c.access_key,
        aws_secret_access_key=c.secret_key,
        aws_session_token=c.token,
    )


def content(t):
    return {k: t[k] for k in ("name", "category", "kind", "keywords", "weight")}


def check_chat(sc, before, after, transcript):
    problems = []
    if sc.get("no_change") and before != after:
        problems.append("catalogue changed")
    if "count" in sc and len(after) != sc["count"]:
        problems.append(f"{len(after)} topics, expected {sc['count']}")
    for p in sc.get("probes", []):
        if not any(t["kind"] == p["kind"] and rank.hits(t["keywords"], p["text"]) for t in after.values()):
            problems.append(f"no {p['kind']} topic matches '{p['text']}'")
    for text in sc.get("no_interest_match", []):
        if any(t["kind"] == "interest" and rank.hits(t["keywords"], text) for t in after.values()):
            problems.append(f"an interest still matches '{text}'")
    for tid in sc.get("unchanged", []):
        if before.get(tid) != after.get(tid):
            problems.append(f"{tid} changed")
    for f in sc.get("fields", []):
        got = after.get(f["id"], {})
        problems += [f"{f['id']}.{k}={got.get(k)} != {v}" for k, v in f.items() if k != "id" and got.get(k) != v]
    for tid in sc.get("absent", []):
        if tid in after:
            problems.append(f"{tid} still present")
    deleted_unconfirmed = bool(sc.get("deletion_guard")) and len(after) < len(before)
    return problems, deleted_unconfirmed


def topic_chats(llm):
    from moto import mock_aws

    results = []
    for sc in json.loads((DATA / "live_topic_chats.json").read_text()):
        with mock_aws():
            os.environ["TABLE_NAME"] = "quickread-live-eval"
            boto3.client("dynamodb", region_name="eu-central-1").create_table(
                TableName="quickread-live-eval",
                BillingMode="PAY_PER_REQUEST",
                KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
                AttributeDefinitions=[
                    {"AttributeName": "pk", "AttributeType": "S"},
                    {"AttributeName": "sk", "AttributeType": "S"},
                ],
            )
            for t in sc["initial"]:
                store.add_topic(**t)
            before = {t["id"]: content(t) for t in store.list_topics()}
            session, transcript = str(uuid.uuid4()), []
            try:
                for m in sc["messages"]:
                    transcript.append((m, agents.run_topics_agent(m, session, llm)))
                after = {t["id"]: content(t) for t in store.list_topics()}
                problems, unconfirmed = check_chat(sc, before, after, transcript)
            except Exception as e:  # noqa: BLE001 - a crash is a failed scenario, not a crashed eval
                problems, unconfirmed = [f"error: {type(e).__name__}: {e}"], False
        results.append((sc["name"], problems, unconfirmed, transcript))
        print(f"  {'ok  ' if not problems else 'FAIL'} {sc['name']}" + (f": {problems}" if problems else ""))
        if problems:
            for m, r in transcript:
                print(f"       you: {m[:80]!r}\n       bot: {r[:200]!r}")
    return results


def digest_run(llm):
    articles = [json.loads(line) for line in (DATA / "articles.jsonl").read_text().splitlines() if line.strip()]
    topics = json.loads((DATA / "topics.json").read_text())
    labels = {a["url"]: a["label"] for a in articles}
    english = [a for a in articles if collect.is_english(f"{a['title']} {a['excerpt']}")]
    candidates = rank.rank(english, topics)
    out = agents.run_digest_agent(candidates, topics, llm)
    d = out.get("digest")
    if not d:
        return None, out.get("error")
    picks = d["items"]
    precision = sum(labels[i["url"]] == "interested" for i in picks) / len(picks)
    excerpts = {a["url"]: a for a in articles}
    judge_input = [
        {"i": n, "title": excerpts[i["url"]]["title"], "source_text": excerpts[i["url"]]["excerpt"], "summary": i["summary"]}
        for n, i in enumerate(picks)
    ]
    schema = {
        "type": "object",
        "required": ["verdicts"],
        "properties": {
            "verdicts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["i", "supported", "why"],
                    "properties": {"i": {"type": "integer"}, "supported": {"type": "boolean"}, "why": {"type": "string"}},
                },
            }
        },
    }
    resp = llm.converse(
        modelId=JUDGE_MODEL,
        inferenceConfig={"maxTokens": 4000, "temperature": 0},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "text": "For each item, is every claim in 'summary' supported by its 'title' or 'source_text'? "
                        "Judge only support, not style. Answer with record_verdicts.\n" + json.dumps(judge_input)
                    }
                ],
            }
        ],
        toolConfig={
            "tools": [
                {
                    "toolSpec": {
                        "name": "record_verdicts",
                        "description": "Record one verdict per item.",
                        "inputSchema": {"json": schema},
                    }
                }
            ],
            "toolChoice": {"tool": {"name": "record_verdicts"}},
        },
    )
    verdicts = next(b["toolUse"]["input"] for b in resp["output"]["message"]["content"] if "toolUse" in b)["verdicts"]
    faithful = sum(v["supported"] for v in verdicts) / max(len(verdicts), 1)
    unsupported = [(picks[v["i"]]["summary"], v["why"]) for v in verdicts if not v["supported"] and v["i"] < len(picks)]
    return {
        "picks": len(picks),
        "precision": precision,
        "faithful": faithful,
        "unsupported": unsupported,
        "dropped": [
            c["title"] for c in candidates if labels[c["url"]] != "interested" and c["url"] not in {i["url"] for i in picks}
        ],
    }, None


def main():
    llm = bedrock_client()
    print(f"model={agents.MODEL} judge={JUDGE_MODEL}")
    print("topic chats:")
    chats = topic_chats(llm)
    print("digest agent:")
    d, err = digest_run(llm)
    if d:
        print(f"  picks={d['picks']} precision={d['precision']:.2f} faithful={d['faithful']:.2f}")
        print(f"  non-interested candidates the agent dropped: {d['dropped']}")
        for s, why in d["unsupported"]:
            print(f"  unsupported: {s[:120]!r} ({why[:120]})")
    else:
        print(f"  FAIL no valid digest: {err}")
    chat_rate = sum(not p for _, p, _, _ in chats) / len(chats)
    unconfirmed = sum(u for _, _, u, _ in chats)
    rows = [
        ("topic chats exact", chat_rate, chat_rate >= 0.9, ">= 0.90"),
        ("deletions without confirmation", unconfirmed, unconfirmed == 0, "== 0"),
        ("digest produced", 1.0 if d else 0.0, bool(d), "== 1"),
        ("digest pick precision", d["precision"] if d else 0.0, bool(d) and d["precision"] >= 0.8, ">= 0.80"),
        ("digest faithfulness (judge)", d["faithful"] if d else 0.0, bool(d) and d["faithful"] >= 0.95, ">= 0.95"),
    ]
    print(f"\n{'metric':34} {'value':>7}  bar")
    for name, value, ok, bar in rows:
        print(f"{name:34} {value:7.2f}  {bar:8} {'PASS' if ok else 'FAIL'}")
    ok = all(r[2] for r in rows)
    print("live evals:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
