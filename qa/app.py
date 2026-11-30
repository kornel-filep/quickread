"""QuickRead QA dashboard (specs/016-qa-dashboard/contracts/qa-api.md): a separate app at quickread-qa.<domain>.

History from the quality ledger (Athena), on-demand eval runs (CodeBuild builds of the deployed commit). Sign-in,
sessions, JSON responses and static files are the web view's own (quickread/web.py), with this app's secret.
"""

import hashlib
import json
import os
import re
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
RUN_ID = re.compile(r"[0-9a-f-]{36}")
MAX_PROMPT, MAX_LABEL = 20_000, 80  # specs/019-prompt-experiments data-model.md Validation
RECENT = 20
QUERY_SECONDS = 25
# research.md R4: one value per day and production measure
MEASURES = {
    "live_judge": "Live judge faithfulness",
    "judge_agreement": "Judge agreement (kappa)",
    "feedback": "Owner approval",
    "digest_check": "Digest first-try pass",
    "podcast_check": "Podcast first-try pass",
}
EVALS_SQL = """
SELECT suite, subject AS metric, ts AS at, score AS value, passed, git_sha, model_id AS model, judge_model AS judge, source
FROM checks
WHERE suite IN ('golden_live', 'golden_offline') AND score IS NOT NULL AND dt >= ?
ORDER BY ts
"""
PRODUCTION_SQL = """
SELECT day, suite,
       avg(CASE WHEN suite IN ('live_judge', 'judge_agreement') THEN score
                WHEN passed THEN 1.0 WHEN NOT passed THEN 0.0 END) AS value,
       count(*) AS n
FROM checks
WHERE dt >= ? AND ((suite = 'live_judge' AND subject = 'daily') OR (suite = 'judge_agreement' AND subject = 'agreement')
      OR suite = 'feedback' OR (suite IN ('digest_check', 'podcast_check') AND attempt <= 1))
GROUP BY 1, 2
ORDER BY 1
"""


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


def history(days):
    since = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
    params = [f"'{since}'"]  # a date the app computed, passed as an Athena execution parameter, never user text
    evals, production = athena([(EVALS_SQL, params), (PRODUCTION_SQL, params)])
    production = [{"day": r["day"], "measure": MEASURES[r["suite"]], "value": r["value"], "n": r["n"]} for r in production]
    return {"days": days, "evals": evals, "production": [p for p in production if p["value"] is not None]}


# ---------------------------------------------------------------- runs (CodeBuild)

STATUS = {"SUCCEEDED": "passed", "FAILED": "failed", "FAULT": "errored", "TIMED_OUT": "errored", "STOPPED": "errored"}


def run_view(build):
    """A CodeBuild build -> data-model.md Run."""
    env = {e["name"]: e["value"] for e in build.get("environment", {}).get("environmentVariables", [])}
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
    prompts, label = data.get("prompts", {}), data.get("label", "")
    if not isinstance(prompts, dict) or not all(
        a in agents.PROMPT_AGENTS and isinstance(t, str) and t.strip() and len(t) <= MAX_PROMPT for a, t in prompts.items()
    ):
        return f"prompts must map {', '.join(agents.PROMPT_AGENTS)} to a prompt of 1 to {MAX_PROMPT:,} characters."
    if edited(prompts) and set(suites) == {"offline"}:
        return "Edited prompts need a live eval: the offline evals call no agent."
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
    if path == "/api/config" and method == "GET":
        suites = [{"id": k, "label": v, "live": k != "offline"} for k, v in SUITES.items()]
        return web.respond(
            200, {"suites": suites, "models": allowed("QA_MODELS"), "judges": allowed("QA_JUDGES"), "prompts": agents.prompts()}
        )
    if path == "/api/history" and method == "GET":
        days = query.get("days", "90")
        if not days.isdigit() or not 1 <= int(days) <= 730:
            return web.respond(400, {"error": "days must be a whole number from 1 to 730."})
        try:
            return web.respond(200, history(int(days)))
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
        return web.login(data)
    cookies = dict(c.split("=", 1) for c in event.get("cookies", []) if "=" in c)
    if not web.session_id(cookies.get("session")):
        return web.respond(401, {"error": "sign in"})
    return api(method, path, data, event.get("queryStringParameters") or {})
