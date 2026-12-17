"""QuickRead QA dashboard (specs/016-qa-dashboard/contracts/qa-api.md): a separate app at quickread-qa.<domain>.

History from the quality ledger (Athena), on-demand eval runs (CodeBuild builds of the deployed commit). Only QA uses
this password and cookie key. The reader and QA share JSON responses and the static file server.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import UTC, datetime, timedelta

import boto3
from botocore.exceptions import ClientError

from quickread import agents, web

SUITES = {  # evals/live.py --only sections, plus the offline evals (data-model.md Suites)
    "chats": "Topic chats",
    "ranking": "Ranking",
    "summaries": "Summaries",
    "podcasts": "Podcasts",
    "dedup": "Dedup",
    "recall": "Recall",
    "guardrail": "Guardrail scores",
    "redteam": "Red team (prompt injection)",
    "offline": "Offline evals",
}
# specs/024-agentcore-optimization data-model.md Signal, per agent, the first is the default: a copy of evals/optimize.py's,
# because this package ships without evals/ (tests/test_optimize.py keeps the two equal).
SIGNALS = {
    "digest": {"Builtin.Faithfulness": "AgentCore faithfulness", "Builtin.GoalSuccessRate": "AgentCore goal success",
               "quickread": "QuickRead judge rubric"},
    "podcast": {"Builtin.Faithfulness": "AgentCore faithfulness", "Builtin.GoalSuccessRate": "AgentCore goal success"},
    "topics": {"Builtin.GoalSuccessRate": "AgentCore goal success", "Builtin.Helpfulness": "AgentCore helpfulness"},
}  # fmt: skip
AGENT_SECTIONS = {"digest": ("ranking", "summaries"), "podcast": ("podcasts",), "topics": ("chats",)}
RUN_ID = re.compile(r"[0-9a-f-]{36}")
MAX_PROMPT, MAX_LABEL = 20_000, 80  # specs/019-prompt-experiments data-model.md Validation
RECENT = 20
QUERY_SECONDS = 25
MAX_DAYS, DEFAULT_DAYS = 730, 30  # specs/020-history-time-ranges/contracts/qa-api.md
# research.md R4: one value per day and production measure
MEASURES = {
    "live_judge": "Live judge faithfulness",
    "judge_agreement": "Judge agreement (kappa)",
    "digest_check": "Digest first-try pass",
    "podcast_check": "Podcast first-try pass",
    "Update": "Story developments",
    "Correction": "Story corrections",
    "Conflicting reports": "Conflicting reports",
    "Repeats": "Story repeats",
    "StoryErrors": "Story comparison failures",
    "StoryCostUsd": "Story model cost (USD)",
    "StoryTokens": "Story model tokens",
    "StorySeconds": "Story processing seconds",
    "run": "Digest agent cost (USD)",  # specs/022-prompt-caching
}
# the live-quality alarm in infra/observability.tf; other measures have no bar (specs/021-history-chart-clarity)
BARS = {"live_judge": {"op": ">=", "bar": 0.8}}
NO_BAR = {"op": None, "bar": None}
EVALS_SQL = """
SELECT suite, subject AS metric, ts AS at, score AS value, passed, git_sha, model_id AS model, judge_model AS judge, source, op, bar
FROM checks
WHERE suite IN ('golden_live', 'golden_offline') AND score IS NOT NULL AND dt BETWEEN ? AND ?
      AND from_iso8601_timestamp(ts) BETWEEN from_iso8601_timestamp(?) AND from_iso8601_timestamp(?)
ORDER BY ts
"""
PRODUCTION_SQL = """
SELECT day, measure AS suite,
       avg(CASE WHEN suite IN ('live_judge', 'judge_agreement') THEN score
                WHEN measure <> suite THEN element_at(metrics, measure)
                WHEN suite = 'run' THEN element_at(metrics, 'DigestCostUsd')
                WHEN passed THEN 1.0 WHEN NOT passed THEN 0.0 END) AS value,
       count(*) AS n
FROM checks
CROSS JOIN UNNEST(IF(suite = 'run',
    ARRAY['run','Update','Correction','Conflicting reports','Repeats','StoryErrors','StoryCostUsd','StoryTokens','StorySeconds'],
    ARRAY[suite])) AS m(measure)
WHERE dt BETWEEN ? AND ? AND ((suite = 'live_judge' AND subject = 'daily') OR (suite = 'judge_agreement' AND subject = 'agreement')
      OR (suite IN ('digest_check', 'podcast_check') AND attempt <= 1)
      OR (suite = 'run' AND element_at(metrics, 'DigestCostUsd') IS NOT NULL))
GROUP BY 1, 2
ORDER BY 1
"""  # element_at: null for a run recorded before specs/022, where a map subscript would fail the query


SESSION_SECONDS = 7 * 86400
_secret = None


def secret():
    global _secret
    if _secret is None:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=os.environ["WEB_SECRET_ID"])["SecretString"]
        _secret = json.loads(raw)
    return _secret


def _sign(value):
    return hmac.new(secret()["cookie_key"].encode(), value.encode(), hashlib.sha256).hexdigest()


def new_session(now=None):
    value = f"{int(now or time.time()) + SESSION_SECONDS}.{secrets.token_hex(16)}"
    return f"{value}.{_sign(value)}"


def session_id(cookie, now=None):
    """The session id if the cookie is valid and unexpired, else None."""
    m = re.fullmatch(r"(\d+)\.([0-9a-f]{32})\.([0-9a-f]{64})", cookie or "")
    if not m or not hmac.compare_digest(_sign(f"{m[1]}.{m[2]}"), m[3]) or int(m[1]) < (now or time.time()):
        return None
    return m[2]


def login(data):
    password = data.get("password")
    if isinstance(password, str) and hmac.compare_digest(password.encode(), secret()["password"].encode()):
        return web.respond(204, cookies=[f"session={new_session()}; Max-Age={SESSION_SECONDS}; {web.COOKIE}"])
    return web.respond(401, {"error": "Wrong password."})


def allowed(name):
    return json.loads(os.environ.get(name) or "[]")


# ---------------------------------------------------------------- history (Athena)


def _value(v, kind):
    if v is None:
        return None
    if kind in ("double", "float", "decimal"):
        return float(v)
    if kind in ("integer", "bigint", "int", "smallint", "tinyint"):
        return int(v)
    if kind == "boolean":
        return v == "true"
    return v


def athena(queries):
    """Run fixed queries together -> one list of row dicts per query. Raises RuntimeError when one fails or is slow."""
    client = boto3.client("athena")
    ids = [
        client.start_query_execution(
            QueryString=sql,
            WorkGroup=os.environ.get("ATHENA_WORKGROUP", "quickread"),
            QueryExecutionContext={"Database": os.environ.get("ATHENA_DATABASE", "quickread_quality")},
            ExecutionParameters=params,
        )["QueryExecutionId"]
        for sql, params in queries
    ]
    deadline = time.monotonic() + QUERY_SECONDS
    for qid in ids:
        while True:
            status = client.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
            if status["State"] == "SUCCEEDED":
                break
            if status["State"] in ("FAILED", "CANCELLED"):
                raise RuntimeError(f"history query {status['State'].lower()}: {status.get('StateChangeReason', '')[:200]}")
            if time.monotonic() > deadline:
                raise RuntimeError("history query took too long")
            time.sleep(0.5)
    results = []
    for qid in ids:  # shortcut: reads every result page (1000 rows each); aggregate in SQL if a year of history gets slow
        rows, cols = [], None
        for page in client.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
            if cols is None:
                cols = [(c["Name"], c["Type"]) for c in page["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]]
                page_rows = page["ResultSet"]["Rows"][1:]  # the first row of the first page is the header
            else:
                page_rows = page["ResultSet"]["Rows"]
            for r in page_rows:
                vals = [d.get("VarCharValue") for d in r["Data"]]
                rows.append({n: _value(v, t) for (n, t), v in zip(cols, vals, strict=True)})
        results.append(rows)
    return results


def period(query):
    """(start, end) in UTC from ?from=&to= (ISO 8601 with an offset); the last 30 days when both are absent.
    Raises ValueError with the reason a range is refused."""
    if "from" not in query and "to" not in query:
        end = datetime.now(UTC)
        return end - timedelta(days=DEFAULT_DAYS), end
    try:
        start, end = (datetime.fromisoformat(query.get(k, "")) for k in ("from", "to"))
    except ValueError:
        raise ValueError("from and to must both be ISO 8601 times.") from None
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("from and to need a time zone offset, such as Z or +01:00.")
    try:
        start, end = start.astimezone(UTC), end.astimezone(UTC)
    except OverflowError:  # a calendar-edge date such as year 1 at +14:00 has no UTC equivalent
        raise ValueError("from and to must be between the years 1 and 9999.") from None
    if not timedelta(0) < end - start <= timedelta(days=MAX_DAYS):
        raise ValueError(f"from must be before to, at most {MAX_DAYS} days apart.")
    return start, end


def history(start, end):
    # research.md R2: production is per day (dt), eval points by their exact time; Athena execution parameters the app
    # formatted from parsed datetimes, never user text
    days = [f"'{d.date().isoformat()}'" for d in (start, end)]
    times = [f"'{d.isoformat(timespec='seconds')}'" for d in (start, end)]
    evals, production = athena([(EVALS_SQL, days + times), (PRODUCTION_SQL, days)])
    production = [
        {"day": r["day"], "measure": MEASURES[r["suite"]], "value": r["value"], "n": r["n"], **BARS.get(r["suite"], NO_BAR)}
        for r in production
    ]
    return {
        "from": start.isoformat(timespec="seconds"),
        "to": end.isoformat(timespec="seconds"),
        "evals": evals,
        "production": [p for p in production if p["value"] is not None],
    }


# ---------------------------------------------------------------- runs (CodeBuild)

STATUS = {"SUCCEEDED": "passed", "FAILED": "failed", "FAULT": "errored", "TIMED_OUT": "errored", "STOPPED": "errored"}


def run_view(build):
    """A CodeBuild build -> data-model.md Run."""
    env = {e["name"]: e["value"] for e in build.get("environment", {}).get("environmentVariables", [])}
    agent, _, signal = env.get("RECOMMEND", "").partition(":")  # <agent>:<signal>; "": off; absent: before specs/024
    status = STATUS.get(build["buildStatus"]) or (
        "queued" if build.get("currentPhase") in ("SUBMITTED", "QUEUED", "PROVISIONING") else "running"
    )
    when = {k: build[k].astimezone(UTC).isoformat(timespec="seconds") if build.get(k) else None for k in ("startTime", "endTime")}
    return {
        "id": build["id"].split(":", 1)[1],
        "status": status,
        "suites": [s for s in env.get("SUITES", "").split(",") if s],
        "model": env.get("MODEL_ID"),
        "judge": env.get("JUDGE_MODEL_ID"),
        "guardrail": env.get("GUARDRAIL") == "on",
        "prompt_cache": {"on": True, "off": False}.get(env.get("PROMPT_CACHE")),  # None: started before specs/022
        "agentcore": {"on": True, "off": False}.get(env.get("AGENTCORE")),  # None: started before specs/023
        "recommend": {"agent": agent, "signal": signal} if agent else False if "RECOMMEND" in env else None,
        "git_sha": env.get("GIT_SHA") or None,
        "label": env.get("LABEL") or None,
        "edited_prompts": [a for a in env.get("PROMPT_AGENTS", "").split(",") if a],
        "started": when["startTime"],
        "ended": when["endTime"],
        "log_url": build.get("logs", {}).get("deepLink"),
    }


def recent_builds(n=RECENT):
    cb, project = boto3.client("codebuild"), os.environ["PROJECT"]
    ids = cb.list_builds_for_project(projectName=project, sortOrder="DESCENDING").get("ids", [])[:n]
    builds = cb.batch_get_builds(ids=ids)["builds"] if ids else []
    return sorted(builds, key=lambda b: ids.index(b["id"]))  # newest first; BatchGetBuilds keeps no order


def check_run(data):
    """None when data is a valid run request, else the reason it is refused."""
    suites, model, judge, guardrail = data.get("suites"), data.get("model"), data.get("judge"), data.get("guardrail")
    if not isinstance(suites, list) or not suites or not all(isinstance(s, str) and s in SUITES for s in suites):
        return f"Pick one or more suites from: {', '.join(SUITES)}."
    if model not in allowed("QA_MODELS"):
        return "That model is not on the allowed list."
    if judge not in allowed("QA_JUDGES"):
        return "That judge is not on the allowed list."
    if not isinstance(guardrail, bool):
        return "guardrail must be true or false."
    if not isinstance(data.get("prompt_cache", True), bool):
        return "prompt_cache must be true or false."
    if not isinstance(data.get("agentcore", False), bool):
        return "agentcore must be true or false."
    prompts, label = data.get("prompts", {}), data.get("label", "")
    if not isinstance(prompts, dict) or not all(
        a in agents.PROMPT_AGENTS and isinstance(t, str) and t.strip() and len(t) <= MAX_PROMPT for a, t in prompts.items()
    ):
        return f"prompts must map {', '.join(agents.PROMPT_AGENTS)} to a prompt of 1 to {MAX_PROMPT:,} characters."
    if edited(prompts) and set(suites) == {"offline"}:
        return "Edited prompts need a live eval: the offline evals call no agent."
    if data.get("agentcore") and not set(suites) & {"summaries", "podcasts", "chats", "ranking"}:
        return "AgentCore Evaluations score the summaries, podcasts, topic chats or ranking: pick one of them."
    rec = data.get("recommend")  # specs/024-agentcore-optimization data-model.md Recommendation request
    if rec is not None and not (
        isinstance(rec, dict) and set(rec) == {"agent", "signal"} and isinstance(rec["agent"], str)
        and isinstance(rec["signal"], str) and rec["signal"] in SIGNALS.get(rec["agent"], {})
    ):  # fmt: skip
        known = "; ".join(f"{a}: {', '.join(s)}" for a, s in SIGNALS.items())
        return f'recommend must be {{"agent", "signal"}} with a signal of that agent: {known}'
    if rec and not set(suites) & set(AGENT_SECTIONS[rec["agent"]]):
        return f"A {rec['agent']} prompt recommendation needs one of these evals: {', '.join(SUITES[s] for s in AGENT_SECTIONS[rec['agent']])}."
    if not isinstance(label, str) or len(label) > MAX_LABEL or not label.isprintable():
        return f"label must be text of at most {MAX_LABEL} characters."
    return None


def edited(prompts):
    """The overrides that differ from the production prompts of the deployed commit."""
    production = agents.prompts()
    return {a: t for a, t in prompts.items() if t != production[a]}


def start_run(data):
    if reason := check_run(data):
        return web.respond(400, {"error": reason})
    if any(b["buildStatus"] == "IN_PROGRESS" for b in recent_builds(5)):
        return web.respond(409, {"error": "A run is already queued or running. Start the next one when it finishes."})
    suites = ",".join(s for s in SUITES if s in data["suites"])  # known names only, fixed order, no repeats
    overrides = {
        "SUITES": suites,
        "MODEL_ID": data["model"],
        "JUDGE_MODEL_ID": data["judge"],
        "GUARDRAIL": "on" if data["guardrail"] or "guardrail" in data["suites"] else "off",
        "PROMPT_CACHE": "on" if data.get("prompt_cache", True) else "off",  # evals/live.py inherits it (specs/022)
        "AGENTCORE": "on" if data.get("agentcore", False) else "off",  # qa_run.sh: --agentcore (specs/023)
        "RECOMMEND": f"{rec['agent']}:{rec['signal']}" if (rec := data.get("recommend")) else "",  # --recommend (specs/024)
    }
    if label := data.get("label", "").strip():
        overrides["LABEL"] = label
    if prompts := edited(data.get("prompts", {})):  # the build reads them from the bucket (specs/019 research R1)
        text = json.dumps(prompts, sort_keys=True)
        key = f"prompts/{hashlib.sha256(text.encode()).hexdigest()}.json"
        boto3.client("s3").put_object(
            Bucket=os.environ["RUNS_BUCKET"], Key=key, Body=text.encode(), ContentType="application/json"
        )
        overrides |= {"PROMPTS_KEY": key, "PROMPT_AGENTS": ",".join(a for a in agents.PROMPT_AGENTS if a in prompts)}
    build = boto3.client("codebuild").start_build(
        projectName=os.environ["PROJECT"],
        environmentVariablesOverride=[{"name": k, "value": v, "type": "PLAINTEXT"} for k, v in overrides.items()],
    )["build"]
    return web.respond(201, {"run": run_view(build)})


def reports(run_id):
    s3, found = boto3.client("s3"), {}
    for kind in ("live", "offline"):
        try:
            obj = s3.get_object(Bucket=os.environ["RUNS_BUCKET"], Key=f"runs/{run_id}/{kind}.json")
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":  # not written (yet); the role may list runs/ so this is not a 403
                continue
            raise
        found[kind] = json.loads(obj["Body"].read())
    return found


def get_run(run_id):
    builds = boto3.client("codebuild").batch_get_builds(ids=[f"{os.environ['PROJECT']}:{run_id}"])["builds"]
    if not builds:
        return web.respond(404, {"error": "No such run."})
    return web.respond(200, {"run": run_view(builds[0]), "reports": reports(run_id)})


# ---------------------------------------------------------------- HTTP


def api(method, path, data, query):
    if path == "/api/logout" and method == "POST":
        return web.respond(204, cookies=[f"session=; Max-Age=0; {web.COOKIE}"])
    if path == "/api/learning" and method == "GET":
        try:
            obj = boto3.client("s3").get_object(Bucket=os.environ["QUALITY_BUCKET"], Key="ledger/learning/aggregate.json")
            return web.respond(200, json.loads(obj["Body"].read()))
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "NoSuchKey":
                return web.respond(200, {})
            return web.respond(502, {"error": "Cannot read the latest ranking report."})
    if path == "/api/config" and method == "GET":
        suites = [{"id": k, "label": v, "live": k != "offline"} for k, v in SUITES.items()]
        signals = {a: [{"id": s, "label": label, "owner": "quickread" if s == "quickread" else "agentcore"} for s, label in sig.items()]
                   for a, sig in SIGNALS.items()}  # fmt: skip
        return web.respond(200, {"suites": suites, "models": allowed("QA_MODELS"), "judges": allowed("QA_JUDGES"),
                                 "prompts": agents.prompts(), "signals": signals, "agent_sections": AGENT_SECTIONS})  # fmt: skip
    if path == "/api/history" and method == "GET":
        try:
            start, end = period(query)
        except ValueError as e:
            return web.respond(400, {"error": str(e)})
        try:
            return web.respond(200, history(start, end))
        except (RuntimeError, ClientError) as e:
            return web.respond(502, {"error": f"The quality ledger could not be read: {e}"[:300]})
    if path == "/api/runs" and method == "GET":
        return web.respond(200, {"runs": [run_view(b) for b in recent_builds()]})
    if path == "/api/runs" and method == "POST":
        return start_run(data)
    m = re.fullmatch(r"/api/runs/([^/]+)", path)
    if m and method == "GET":
        return get_run(m[1]) if RUN_ID.fullmatch(m[1]) else web.respond(404, {"error": "No such run."})
    return web.respond(404, {"error": "Not found."})


def handler(event, context=None):
    method = event["requestContext"]["http"]["method"]
    path = event.get("rawPath", "/")
    if not path.startswith("/api/"):
        return web.static(path) if method == "GET" else web.respond(405, {"error": "Method not allowed."})
    data, error = web.json_body(event) if method == "POST" else ({}, None)
    if error:
        return error
    if path == "/api/login" and method == "POST":
        return login(data)
    cookies = dict(c.split("=", 1) for c in event.get("cookies", []) if "=" in c)
    if not session_id(cookies.get("session")):
        return web.respond(401, {"error": "sign in"})
    return api(method, path, data, event.get("queryStringParameters") or {})
