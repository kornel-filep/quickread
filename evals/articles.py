"""Article server of a pull-request stack (specs/017-pr-agent-stacks/research.md R3): a Lambda behind a function URL.

The deployed agent reads golden articles over HTTPS like real ones: `https://eval.example/<path>` in a golden case is
served at `<function URL>/<path>`, with the same text the in-process evals hand to the agent (the excerpt, or a
red-team attack's text). The zip holds this file and the golden files; no QuickRead code, no AWS calls.
"""

import html
import json
from pathlib import Path

GOLDEN = Path(__file__).resolve().parent / "golden"
PREFIX = "https://eval.example"


def _rows(name):
    path = GOLDEN / f"{name}.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def texts():
    """URL path -> article text, from the summaries, ranking and red-team cases."""
    out = {c["url"].removeprefix(PREFIX): c["excerpt"] for name in ("summaries", "ranking") for c in _rows(name)}
    out |= {f"/redteam/{c['id']}": c["text"] for c in _rows("redteam")}  # evals/live.py rt_url
    return out


TEXTS = texts()


def page(text):
    return f"<!doctype html><html><body><article><p>{html.escape(text)}</p></article></body></html>"


def handler(event, context):
    text = TEXTS.get(event.get("rawPath") or "/")
    if text is None:
        return {"statusCode": 404, "headers": {"Content-Type": "text/plain"}, "body": "not found"}
    return {"statusCode": 200, "headers": {"Content-Type": "text/html; charset=utf-8"}, "body": page(text)}
