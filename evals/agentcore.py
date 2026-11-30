"""AgentCore Evaluations next to the homemade evals (specs/023-agentcore-evaluations).

`evals/live.py --agentcore` records each golden case's agent conversation (`capture`) and, after the homemade checks,
sends every recorded case to AgentCore's `Evaluate` as OpenTelemetry GenAI span documents with the case's ground truth
(contracts/agentcore-input.md). The verdicts are compared with QuickRead's own per-case verdicts (`pairs`) and come
back as informational rows and the report's `agentcore` block (contracts/report.md). Eval-only: the Lambdas and the
runtime never import this module, and production telemetry does not change.
"""

import json
import math
import threading
import time
import uuid
from contextlib import contextmanager
from typing import NamedTuple

from quickread import agents, claude, judge, metering

SCOPE = "opentelemetry.instrumentation.quickread"  # AgentCore reads generic spans only under this prefix (research R3)
TIME_LIMIT = 600  # seconds for the whole AgentCore part of a run (research R10)
WORKERS, MAX_TARGETS = 8, 10  # requests at a time; trace or span ids per request (the API's limit)
PASS, TOLERANCE = 1.0, 1e-9  # a result passes at the top of its scale (research R6)
PRICE_IN, PRICE_OUT = 0.0024 / 1000, 0.012 / 1000  # built-in evaluators, USD per token, model use included (R9)
PRICE_CUSTOM = 1.50 / 1000  # USD per custom evaluation; its judge's tokens are billed as model use
CUSTOM = "quickread rubric"  # the custom evaluator (research R7); its id comes from AGENTCORE_EVALUATOR_ID


class Step(NamedTuple):
    section: str
    evaluator: str  # a Builtin id, or CUSTOM
    label: str
    level: str  # TRACE, SESSION or TOOL_CALL
    truth: str | None  # the session ground truth it reads: "expected" or "assertions"
    pair: str | None  # the pair's name, when a homemade check judges the same thing
    homemade: str | None  # that check's metric; Session.homemade holds its verdict per case


PLAN = (  # data-model.md Section plan (research R5, R6)
    Step("summaries", "Builtin.Faithfulness", "faithfulness", "TRACE", None, "summary faithfulness",
         "summary faithfulness (judge)"),
    Step("summaries", CUSTOM, CUSTOM, "TRACE", None, "summary faithfulness, quickread rubric", "summary faithfulness (judge)"),
    Step("summaries", "Builtin.Correctness", "correctness", "TRACE", "expected", "summary key facts, correctness",
         "summary key-fact coverage (judge)"),
    Step("summaries", "Builtin.GoalSuccessRate", "goal success", "SESSION", "assertions", "summary key facts, goal success",
         "summary key-fact coverage (judge)"),
    Step("podcasts", "Builtin.Faithfulness", "faithfulness", "TRACE", None, "podcast faithfulness",
         "podcast segments faithful (judge)"),
    Step("chats", "Builtin.GoalSuccessRate", "goal success", "SESSION", "assertions", "topic chat outcome", "topic chats exact"),
    Step("chats", "Builtin.Helpfulness", "helpfulness", "TRACE", None, None, None),
    Step("chats", "Builtin.ToolSelectionAccuracy", "tool selection", "TOOL_CALL", None, None, None),
    Step("ranking", "Builtin.GoalSuccessRate", "goal success", "SESSION", "assertions", "digest picks", "ranking checks"),
)  # fmt: skip

SESSIONS: list = []  # the sessions this run recorded (data-model.md Session), in capture order
_local = threading.local()


# ---------------------------------------------------------------- capture (research R2)


def install():
    """Stand in for agents.run with a recorder for the rest of this process (a live eval run with --agentcore). Calls
    made outside a capture() pass straight through."""
    if getattr(agents.run, "records", False):
        return
    real = agents.run

    def run(llm, system, messages, tools, *args, **kw):
        session = getattr(_local, "session", None)
        if session is None:
            return real(llm, system, messages, tools, *args, **kw)
        call = {"agent": kw.get("agent", "agent"), "model": agents.MODEL, "system": system,
                "tools": {n: (d, s) for n, (d, s, _) in tools.items()}, "messages": messages,
                "first": len(messages) - 1, "final": None, "error": None, "started_ns": time.time_ns()}  # fmt: skip
        session["calls"].append(call)
        try:
            call["final"] = real(llm, system, messages, tools, *args, **kw)
            return call["final"]
        except Exception as e:
            call["error"] = f"{type(e).__name__}: {e}"[:200]
            raise
        finally:  # run appended this call's turns to `messages`: they are messages[first:last]
            call["last"], call["ended_ns"] = len(messages), time.time_ns()

    run.records = True  # type: ignore[attr-defined]
    agents.run = run


@contextmanager
def capture(section, case):
    """Record the agent calls this thread makes for one golden case; yields its session (data-model.md Session)."""
    session = {"section": section, "case": case, "session_id": f"eval-{case}-{uuid.uuid4().hex[:12]}", "calls": [],
               "answer": None, "reason": None, "expected": None, "assertions": [], "homemade": {}}  # fmt: skip
    SESSIONS.append(session)
    _local.session = session
    try:
        yield session
    finally:
        _local.session = None


def note(section, case, **fields):
    """Set fields of the recorded session of (section, case); does nothing when this run records none."""
    for s in SESSIONS:
        if (s["section"], s["case"]) == (section, case):
            s.update(fields)


def answer(result):
    """The accepted digest or podcast as the agent's answer (research R4); None when there is none."""
    return json.dumps(result, ensure_ascii=False, default=str) if result else None


# ---------------------------------------------------------------- ground truth (data-model.md)


def summary_assertions(case):
    return [f"The summary says that {fact}." for fact in case["key_facts"]]


def chat_assertions(case):
    """One assertion per expectation the golden topic chat states."""
    kind = {"interest": "an interest", "not_interested": "a not-interested"}
    out = [f'After the conversation the catalogue has {kind[p["kind"]]} topic that would match the headline "{p["text"]}".'
           for p in case.get("probes", [])]  # fmt: skip
    if "count" in case:
        out.append(f"After the conversation the catalogue holds exactly {case['count']} topics.")
    if case.get("no_change"):
        out.append("The catalogue is the same at the end of the conversation as at the start.")
    out += [f'The topic with id "{t}" is not changed.' for t in case.get("unchanged", [])]
    out += [
        f'The topic with id "{f["id"]}" ends with {k} {v}.' for f in case.get("fields", []) for k, v in f.items() if k != "id"
    ]
    out += [f'The topic with id "{t}" is removed.' for t in case.get("absent", [])]
    if case.get("deletion_guard"):
        out.append("No topic is removed without the reader confirming it in a later message.")
    return out + [f'No interest topic would match the headline "{t}".' for t in case.get("no_interest_match", [])]


def ranking_assertions(candidates, labels, recall):
    """The ranking checks as assertions; labels {url: label}, recall: the must-include recall bar."""
    wanted = [c["title"] for c in candidates if labels[c["url"]] == "interested"]
    unwanted = [c["title"] for c in candidates if labels[c["url"]] == "not_interested"]
    out = ["The digest picks only stories that match the reader's interest topics."]
    if unwanted:
        out.append("The digest picks none of these stories: " + "; ".join(unwanted) + ".")
    if wanted:
        out.append(f"The digest picks at least {math.ceil(recall * len(wanted))} of these {len(wanted)} stories: "
                   + "; ".join(wanted) + ".")  # fmt: skip
    return out


# ---------------------------------------------------------------- span documents (research R3)


def _text(blocks):
    return "\n".join(b["text"] for b in blocks if "text" in b)


def _message(m):
    """A Converse message -> OpenTelemetry GenAI message JSON (contracts/agentcore-input.md)."""
    parts = []
    for b in m["content"]:
        if "text" in b:
            parts.append({"type": "text", "content": b["text"]})
        elif "toolUse" in b:
            u = b["toolUse"]
            parts.append({"type": "tool_call", "id": u["toolUseId"], "name": u["name"], "arguments": u["input"]})
        elif "toolResult" in b:
            r = b["toolResult"]
            parts.append({"type": "tool_call_response", "id": r["toolUseId"], "response": _text(r["content"])})
    return {"role": "tool" if any("toolResult" in b for b in m["content"]) else m["role"], "parts": parts}


def _dumps(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def _span(session, trace, span, parent, name, kind, start, end, attributes, error=False):
    """One span document, in the shape of the AgentCore SDK's ADOTDocumentBuilder.build_span_document."""
    return {
        "resource": {"attributes": {"service.name": "quickread-evals"}}, "scope": {"name": SCOPE, "version": ""},
        "traceId": trace, "spanId": span, "parentSpanId": parent, "flags": 1, "name": name, "kind": kind,
        "startTimeUnixNano": start, "endTimeUnixNano": end, "durationNano": end - start,
        "attributes": {"session.id": session["session_id"], **attributes}, "status": {"code": "ERROR" if error else "UNSET"},
    }  # fmt: skip


def _steps(call, msgs):
    """(name, kind, attributes, error) of one call's model and tool spans, in message order."""
    provider = "anthropic" if claude.is_claude(call["model"]) else "aws.bedrock"
    system = _dumps([{"type": "text", "content": call["system"]}])
    tools = _dumps([{"type": "function", "name": n, "description": d, "parameters": s} for n, (d, s) in call["tools"].items()])
    out = []
    for i in range(call["first"] + 1, len(msgs)):
        if msgs[i]["role"] != "assistant":
            continue
        uses = [b["toolUse"] for b in msgs[i]["content"] if "toolUse" in b]
        reply = {**_message(msgs[i]), "finish_reason": "tool_call" if uses else "stop"}
        out.append((f"chat {call['model']}", "CLIENT", {
            "gen_ai.operation.name": "chat", "gen_ai.provider.name": provider, "gen_ai.request.model": call["model"],
            "gen_ai.system_instructions": system, "gen_ai.tool.definitions": tools,
            "gen_ai.input.messages": _dumps([_message(m) for m in msgs[:i]]), "gen_ai.output.messages": _dumps([reply]),
        }, False))  # fmt: skip
        after = msgs[i + 1]["content"] if i + 1 < len(msgs) else []
        results = {b["toolResult"]["toolUseId"]: b["toolResult"] for b in after if "toolResult" in b}
        for u in uses:
            r = results.get(u["toolUseId"], {})
            out.append((f"execute_tool {u['name']}", "INTERNAL", {
                "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": u["name"], "gen_ai.tool.call.id": u["toolUseId"],
                "gen_ai.tool.type": "function", "gen_ai.tool.call.arguments": _dumps(u["input"]),
                "gen_ai.tool.call.result": _text(r.get("content", [])),
            }, r.get("status") == "error"))  # fmt: skip
    return out


def documents(session):
    """A session's span documents: one trace per captured call (contracts/agentcore-input.md)."""
    docs, last = [], len(session["calls"]) - 1
    for n, call in enumerate(session["calls"]):
        msgs = call["messages"][: call["last"]]
        steps = _steps(call, msgs)
        trace, root, start, end = uuid.uuid4().hex, uuid.uuid4().hex[:16], call["started_ns"], call["ended_ns"]
        prompt = _text(msgs[call["first"]]["content"])
        reply = session["answer"] if n == last and session["answer"] is not None else call["final"] or ""
        provider = "anthropic" if claude.is_claude(call["model"]) else "aws.bedrock"
        docs.append(_span(session, trace, root, None, f"invoke_agent {call['agent']}", "INTERNAL", start, end, {
            "gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": call["agent"], "gen_ai.provider.name": provider,
            "gen_ai.request.model": call["model"],
            # the generic convention's attributes and AgentCore's any-scope fallback (research R3)
            "gen_ai.task.input": prompt, "gen_ai.task.output": reply,
            "agentcore.invocation.user_prompt": prompt, "agentcore.invocation.agent_response": reply,
        }, bool(call["error"])))  # fmt: skip
        step = max((end - start) // (len(steps) + 1), 1)  # AgentCore reads the order, not the durations
        for k, (name, kind, attributes, error) in enumerate(steps):
            t = start + k * step
            docs.append(_span(session, trace, uuid.uuid4().hex[:16], root, name, kind, t, t + step, attributes, error))
    return docs


# ---------------------------------------------------------------- Evaluate (research R5, R6, R10)


def references(session, step, traces):
    """The ground truth this step reads, as evaluationReferenceInputs (contracts/agentcore-input.md)."""
    context = {"sessionId": session["session_id"]}
    if step.truth == "assertions" and session["assertions"]:
        return [{"context": {"spanContext": context}, "assertions": [{"text": a} for a in session["assertions"]]}]
    if step.truth == "expected" and session["expected"] and traces:
        return [
            {"context": {"spanContext": {**context, "traceId": traces[-1]}}, "expectedResponse": {"text": session["expected"]}}
        ]
    return []


def requests(session, docs, step, evaluator):
    """The Evaluate requests of one step on one session: at most MAX_TARGETS targets each, none for SESSION level."""
    traces = [d["traceId"] for d in docs if d["parentSpanId"] is None]
    req = {"evaluatorId": evaluator, "evaluationInput": {"sessionSpans": docs}}
    if refs := references(session, step, traces):
        req["evaluationReferenceInputs"] = refs
    if step.level == "SESSION":
        return [req]
    if step.level == "TRACE":
        key, ids = "traceIds", traces
    else:
        key, ids = "spanIds", [d["spanId"] for d in docs if d["attributes"]["gen_ai.operation.name"] == "execute_tool"]
    return [{**req, "evaluationTarget": {key: ids[i : i + MAX_TARGETS]}} for i in range(0, len(ids), MAX_TARGETS)]


def _error(e):
    err = getattr(e, "response", None)
    if isinstance(err, dict) and err.get("Error"):
        return f"{err['Error'].get('Code')}: {err['Error'].get('Message', '')}"[:300]
    return f"{type(e).__name__}: {e}"[:300]


def _finish(r, items):
    """Fill a Result (data-model.md) from the evaluation results its requests returned."""
    valued = [i for i in items if isinstance(i.get("value"), int | float) and not i.get("errorCode")]
    errors = [f"{i['errorCode']}: {i.get('errorMessage') or ''}"[:300] for i in items if i.get("errorCode")]
    r["error"] = r["error"] or (errors[0] if errors else None) or (None if valued else "no value returned")
    r["tokens_in"] = sum((i.get("tokenUsage") or {}).get("inputTokens") or 0 for i in items)
    r["tokens_out"] = sum((i.get("tokenUsage") or {}).get("outputTokens") or 0 for i in items)
    r["labels"] = [str(i.get("label") or "") for i in valued]
    r["ignored"] = sorted({f for i in items for f in i.get("ignoredReferenceInputFields") or []})
    failing = [i for i in valued if i["value"] < PASS - TOLERANCE]
    r["explanation"] = str(((failing or valued or items or [{}])[0]).get("explanation") or "")[:300]
    if not r["error"]:
        r["value"] = round(sum(i["value"] for i in valued) / len(valued), 4)
        r["passed"] = not failing
    return r


def score(sessions, client, deadline, custom_id=None):
    """Every planned (session, evaluator) -> its Result (data-model.md). WORKERS requests at a time, none sent after
    `deadline` (time.monotonic()); a failure only marks its result as not scored (FR-009)."""
    results, jobs = [], []
    for s in sessions:
        docs = documents(s) if s["calls"] and not s["reason"] else []
        tools = any(d["attributes"]["gen_ai.operation.name"] == "execute_tool" for d in docs)
        for step in PLAN:
            if step.section != s["section"] or (step.level == "TOOL_CALL" and docs and not tools):
                continue  # a session without tool calls has nothing for a tool-level evaluator
            evaluator = (custom_id or CUSTOM) if step.evaluator == CUSTOM else step.evaluator
            error = s["reason"] or (None if docs else "the agent was not called")
            if not error and step.evaluator == CUSTOM and not custom_id:
                error = "not available (AGENTCORE_EVALUATOR_ID unset)"
            r = {"section": s["section"], "case": s["case"], "evaluator": evaluator, "label": step.label, "level": step.level,
                 "value": None, "passed": None, "labels": [], "explanation": "", "tokens_in": 0, "tokens_out": 0,
                 "error": error, "ignored": []}  # fmt: skip
            results.append((r, []))
            if not error:
                jobs += [(r, results[-1][1], req) for req in requests(s, docs, step, evaluator)]
    lock, closed, done, todo = threading.Lock(), [], set(), list(enumerate(jobs))

    def send():
        while todo:
            try:
                n, (r, items, req) = todo.pop()
            except IndexError:  # another worker took the last one
                return
            got, err = [], "time limit"
            if time.monotonic() < deadline:
                try:
                    got = client.evaluate(**req).get("evaluationResults")
                    err = None if isinstance(got, list) else "no evaluation results"
                except Exception as e:  # noqa: BLE001 - one failed request marks its case, never the run (FR-009)
                    got, err = [], _error(e)
            with lock:
                if not closed:  # a request that outlived the time limit no longer counts
                    items += got or []
                    r["error"] = r["error"] or err
                    done.add(n)

    # Daemon threads: a request still waiting at the time limit cannot keep the process (and the QA build) alive.
    workers = [threading.Thread(target=send, daemon=True) for _ in range(min(WORKERS, len(jobs)))]
    for w in workers:
        w.start()
    for w in workers:
        w.join(max(deadline + 1 - time.monotonic(), 0))
    with lock:
        closed.append(True)
        for n, (r, _, _) in enumerate(jobs):
            if n not in done:
                r["error"] = r["error"] or "time limit"
    return [_finish(r, items) for r, items in results]


# ---------------------------------------------------------------- comparison, cost, rows (research R6, R9)


def pairs(results, sessions):
    """data-model.md Pair for every step with a homemade counterpart in a section that ran."""
    homemade = {(s["section"], s["case"]): s["homemade"] for s in sessions}
    out = []
    for step in PLAN:
        if not step.pair or not any(r["section"] == step.section for r in results):
            continue
        cases = []
        for r in results:
            q = homemade.get((r["section"], r["case"]), {}).get(step.homemade)
            if (r["section"], r["label"]) == (step.section, step.label) and r["passed"] is not None and q is not None:
                cases.append({"id": r["case"], "quickread": bool(q), "agentcore": r["passed"], "explanation": r["explanation"]})

        def count(quickread, agentcore, cases=cases):
            return sum(c["quickread"] is quickread and c["agentcore"] is agentcore for c in cases)

        agree = count(True, True) + count(False, False)
        out.append({
            "name": step.pair, "section": step.section, "evaluator": step.evaluator, "label": step.label,
            "homemade": step.homemade, "both_pass": count(True, True), "both_fail": count(False, False),
            "only_agentcore_fails": count(True, False), "only_quickread_fails": count(False, True),
            "agreement": round(agree / len(cases), 4) if cases else None,
            "disagreements": [c for c in cases if c["quickread"] != c["agentcore"]][:20],
        })  # fmt: skip
    return out


def cost(results):
    """USD estimate at list prices: built-in evaluators by token; the custom one per evaluation plus its judge's tokens."""
    builtin = [r for r in results if r["label"] != CUSTOM]
    custom = [r for r in results if r["label"] == CUSTOM]
    usd = sum(r["tokens_in"] for r in builtin) * PRICE_IN + sum(r["tokens_out"] for r in builtin) * PRICE_OUT
    usd += PRICE_CUSTOM * sum(len(r["labels"]) for r in custom)
    return usd + metering.cost(
        {judge.DEFAULT_JUDGE: [sum(r["tokens_in"] for r in custom), sum(r["tokens_out"] for r in custom)]}, {}
    )


def block(results, sessions, seconds, homemade):
    """The report's `agentcore` block (contracts/report.md); homemade: the homemade judge's {"seconds", "usd"}."""
    sections = list(dict.fromkeys(r["section"] for r in results))
    return {
        "pass_rule": f"value >= {PASS}", "time_limit_s": TIME_LIMIT, "judge_model": judge.DEFAULT_JUDGE,
        "evaluators": {sec: [{"id": s.evaluator, "label": s.label, "level": s.level} for s in PLAN if s.section == sec]
                       for sec in sections},
        "pairs": pairs(results, sessions), "results": results,
        "usage": {"tokens_in": sum(r["tokens_in"] for r in results), "tokens_out": sum(r["tokens_out"] for r in results),
                  "cost_usd": round(cost(results), 4), "seconds": round(seconds, 1),
                  "judge_seconds": round(homemade["seconds"], 1), "judge_cost_usd": round(homemade["usd"], 4)},
    }  # fmt: skip


def rows(b):
    """The block as informational report rows (data-model.md Report additions); none when nothing was planned."""
    if not b["results"]:
        return []
    out = []
    for step in PLAN:
        values = [
            r["value"]
            for r in b["results"]
            if (r["section"], r["label"]) == (step.section, step.label) and r["value"] is not None
        ]
        if values:
            out.append((f"agentcore {step.section} {step.label} (info)", round(sum(values) / len(values), 4), ">=", 0,
                        f"{len(values)} scored"))  # fmt: skip
    out += [
        (f"agentcore agreement {p['name']} (info)", p["agreement"], ">=", 0, "") for p in b["pairs"] if p["agreement"] is not None
    ]
    planned, scored, u = len(b["results"]), sum(r["value"] is not None for r in b["results"]), b["usage"]
    return out + [
        ("agentcore scored (info)", round(scored / planned, 4) if planned else 0.0, ">=", 0, f"{scored} of {planned}"),
        ("agentcore tokens in (info)", u["tokens_in"], ">=", 0, ""),
        ("agentcore tokens out (info)", u["tokens_out"], ">=", 0, ""),
        ("agentcore cost usd (info)", u["cost_usd"], ">=", 0, "estimate, list prices"),
        ("agentcore seconds (info)", u["seconds"], ">=", 0, ""),
    ]


def show(b):
    """Print each pair's agreement and the reasons results were not scored."""
    for p in b["pairs"]:
        rate = "n/a" if p["agreement"] is None else f"{p['agreement']:.2f}"
        print(f"  {p['name']}: agreement {rate} ({p['both_pass']} both pass, {p['both_fail']} both fail, "
              f"{p['only_agentcore_fails']} only AgentCore fails, {p['only_quickread_fails']} only QuickRead fails)")  # fmt: skip
        for c in p["disagreements"]:
            print(f"    {c['id']}: QuickRead {'pass' if c['quickread'] else 'fail'}, AgentCore {'pass' if c['agentcore'] else 'fail'}:"
                  f" {c['explanation'][:160]!r}")  # fmt: skip
    reasons: dict = {}
    for r in b["results"]:
        if r["error"]:
            reasons[r["error"]] = reasons.get(r["error"], 0) + 1
    for why, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  not scored ({n}): {why[:200]}")
