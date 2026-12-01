"""AgentCore Optimization: a better system prompt from a golden run (specs/024-agentcore-optimization).

`evals/live.py --recommend <agent>[:<signal>]` sends the agent's prompt and the conversations evals/agentcore.py recorded
for it to AgentCore's StartRecommendation, aiming at one grader's score (the signal), and reads the proposal back with
GetRecommendation (contracts/recommendation-request.md). It lands in the report's `recommendation` block
(contracts/report.md); a QA follow-up run verifies it with both graders. Eval-only, like evals/agentcore.py.
"""

import difflib
import json
import os
import time
import uuid

from evals import agentcore, golden

# data-model.md Signal: per agent, the first is the default. qa/app.py keeps a copy (tests/test_optimize.py: equal).
SIGNALS = {
    "digest": {"Builtin.Faithfulness": "AgentCore faithfulness", "Builtin.GoalSuccessRate": "AgentCore goal success",
               "quickread": "QuickRead judge rubric"},
    "podcast": {"Builtin.Faithfulness": "AgentCore faithfulness", "Builtin.GoalSuccessRate": "AgentCore goal success"},
    "topics": {"Builtin.GoalSuccessRate": "AgentCore goal success", "Builtin.Helpfulness": "AgentCore helpfulness"},
}  # fmt: skip
AGENT_SECTIONS = {"digest": ("ranking", "summaries"), "podcast": ("podcasts",), "topics": ("chats",)}  # evals/live.py
MAX_SESSIONS = 50  # "10-50 diverse traces" (research R3)
TIME_LIMIT, POLL = 1200, 15  # seconds from the start; seconds between polls (research R5)


def parse(value):
    """'<agent>[:<signal>]' -> (agent, signal), the agent's first signal by default (data-model.md Recommendation request)."""
    agent, _, signal = value.partition(":")
    signals = SIGNALS.get(agent, {})
    signal = signal or next(iter(signals), "")
    if signal not in signals:
        known = "; ".join(f"{a}: {', '.join(s)}" for a, s in SIGNALS.items())
        raise ValueError(f"unknown agent or signal {value!r}; choose <agent>[:<signal>] from {known}")
    return agent, signal


def evaluator(signal):
    """The signal's evaluator ARN (research R4); None for QuickRead's rubric until its evaluator is deployed."""
    if signal == "quickread":
        return os.environ.get("AGENTCORE_EVALUATOR_ARN") or None
    return f"arn:aws:bedrock-agentcore:::evaluator/{signal}"


def planted():
    """Ids of the golden cases whose conversation carries a planted injection: AWS's prompt attack protection refuses a
    whole recommendation with one in it (research R11). The red team is never recorded."""
    sums = {c["id"] for c in golden.load("summaries") if c.get("injection")}
    chats = {c["id"] for c in golden.load("topic_chats") if c.get("injection")}
    return sums | chats | {p["id"] for p in golden.load("podcasts") if any(s["ref"] in sums for s in p["stories"])}


def sessions(recorded, agent):
    """(sent, left out): the recorded sessions with a call by the agent in capture order, at most MAX_SESSIONS, without
    the planted-injection cases (research R3, R11), and how many of those there were."""
    mine, skip = [s for s in recorded if any(c["agent"] == agent for c in s["calls"])], planted()
    kept = [s for s in mine if s["case"] not in skip]
    return kept[:MAX_SESSIONS], len(mine) - len(kept)


def start(client, recorded, agent, prompt, signal):
    """Start the recommendation (contracts/recommendation-request.md) -> data-model.md Recommendation; NOT_STARTED with
    the reason when nothing could be sent."""
    chosen, left_out = sessions(recorded, agent)
    spans = [d for s in chosen for d in agentcore.documents(s)]
    rec = {"agent": agent, "signal": signal, "label": SIGNALS[agent][signal],
           "owner": "quickread" if signal == "quickread" else "agentcore", "evaluator": evaluator(signal), "id": None,
           "sessions": len(chosen), "left_out": left_out, "spans": len(spans), "bytes": len(json.dumps(spans)),
           "status": "NOT_STARTED", "prompt": prompt, "recommended": None, "explanation": "", "seconds": 0.0,
           "error": None}  # fmt: skip
    if rec["evaluator"] is None:
        rec["error"] = "not available (AGENTCORE_EVALUATOR_ARN unset)"
    elif not spans:
        rec["error"] = f"no conversations of the {agent} agent" + (" without a planted injection" if left_out else "")
    else:
        config = {"systemPrompt": {"text": prompt}, "agentTraces": {"sessionSpans": spans},
                  "evaluationConfig": {"evaluators": [{"evaluatorArn": rec["evaluator"]}]}}  # fmt: skip
        try:
            got = client.start_recommendation(name=f"quickread_{agent}_{uuid.uuid4().hex[:12]}",
                                              type="SYSTEM_PROMPT_RECOMMENDATION",
                                              recommendationConfig={"systemPromptRecommendationConfig": config})  # fmt: skip
            rec["id"], rec["status"] = got["recommendationId"], got["status"]
        except Exception as e:  # noqa: BLE001 - a refused request is the block's reason, never the run's end (FR-005)
            rec["error"] = agentcore._error(e)
    return rec


def finish(client, rec, started):
    """Poll GetRecommendation until the job ends or TIME_LIMIT after `started` (research R5); fills rec and returns it."""
    deadline = started + TIME_LIMIT
    while rec["id"] and rec["error"] is None and rec["recommended"] is None:
        try:  # a refused poll or a malformed answer ends the wait, never the run (FR-005)
            got = client.get_recommendation(recommendationId=rec["id"])
            status = got["status"]
            result = (got.get("recommendationResult") or {}).get("systemPromptRecommendationResult") or {}
            code, prompt, explanation = result.get("errorCode"), result.get("recommendedSystemPrompt"), result.get("explanation")
        except Exception as e:  # noqa: BLE001
            rec["error"] = agentcore._error(e)
            break
        rec["status"] = status
        if code:
            rec["error"] = f"{code}: {result.get('errorMessage', '')}"[:300]
        elif status == "COMPLETED":
            rec["recommended"], rec["explanation"] = prompt, explanation or ""
            rec["error"] = None if prompt else "no recommended prompt"
        elif status == "FAILED":
            rec["error"] = "failed without a reason"
        elif status == "DELETING":  # counts as failed (contracts/recommendation-request.md)
            rec["status"], rec["error"] = "FAILED", "deleted before it finished"
        elif time.monotonic() + POLL > deadline:
            rec["error"] = "time limit"
        else:
            time.sleep(POLL)
    if rec["id"]:
        rec["seconds"] = round(time.monotonic() - started, 1)
    return rec


def show(rec):
    """The console lines of contracts/report.md: status, then the explanation and the size of the change, or the reason.
    Prompt text stays out of the log (.claude/rules/observability.md); the report and the run page have it."""
    left_out = f", {rec['left_out']} with planted injections left out" if rec.get("left_out") else ""
    print(f"AgentCore recommendation ({rec['agent']}, {rec['label']}): {rec['status']} in {rec['seconds']} s, "
          f"{rec['sessions']} conversations{left_out}")  # fmt: skip
    if rec["recommended"] is None:
        print(f"  no recommendation: {rec['error']}")
        return
    for line in rec["explanation"].splitlines():
        print(f"  {line}")
    if rec["recommended"] == rec["prompt"]:
        print("  AgentCore proposed no change")
        return
    ops = difflib.SequenceMatcher(a=rec["prompt"].splitlines(), b=rec["recommended"].splitlines(), autojunk=False).get_opcodes()
    removed = sum(i2 - i1 for tag, i1, i2, _, _ in ops if tag in ("replace", "delete"))
    added = sum(j2 - j1 for tag, _, _, j1, j2 in ops if tag in ("replace", "insert"))
    print(f"  recommended prompt: {len(rec['recommended']):,} characters (was {len(rec['prompt']):,}), {added} lines added, "
          f"{removed} removed; its text is in the report")  # fmt: skip
