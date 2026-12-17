"""QA dashboard API (specs/016-qa-dashboard): isolated sign-in, run validation and guard, run views, history shaping."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import boto3
import pytest

from qa import app
from quickread import agents

PASSWORD = "correct horse battery staple"
MODELS = ["eu.amazon.nova-2-lite-v1:0", "eu.amazon.nova-micro-v1:0", "claude-haiku-5-5"]
JUDGES = ["eu.amazon.nova-pro-v1:0", "eu.amazon.nova-2-lite-v1:0"]
GOOD = {"suites": ["ranking"], "model": MODELS[1], "judge": JUDGES[0], "guardrail": False}


def build(uuid="0" * 8 + "-1111-2222-3333-" + "4" * 12, status="SUCCEEDED", phase="COMPLETED", **env):
    env = {
        "SUITES": "ranking,offline",
        "MODEL_ID": MODELS[0],
        "JUDGE_MODEL_ID": JUDGES[0],
        "GUARDRAIL": "off",
        "GIT_SHA": "abc1234",
        **env,
    }
    return {
        "id": f"quickread-qa-evals:{uuid}",
        "buildStatus": status,
        "currentPhase": phase,
        "startTime": datetime(2026, 11, 27, 10, 0, tzinfo=UTC),
        "endTime": datetime(2026, 11, 27, 10, 9, tzinfo=UTC) if status != "IN_PROGRESS" else None,
        "environment": {"environmentVariables": [{"name": k, "value": v, "type": "PLAINTEXT"} for k, v in env.items()]},
        "logs": {"deepLink": "https://console.aws.amazon.com/cloudwatch/home#logsV2:x"},
    }


class FakeCodeBuild:
    def __init__(self, builds=()):
        self.builds, self.started = list(builds), []

    def list_builds_for_project(self, projectName, sortOrder):
        assert projectName == "quickread-qa-evals" and sortOrder == "DESCENDING"
        return {"ids": [b["id"] for b in self.builds]}

    def batch_get_builds(self, ids):
        return {"builds": [b for b in reversed(self.builds) if b["id"] in ids]}  # AWS keeps no order either

    def start_build(self, projectName, environmentVariablesOverride):
        self.started.append({e["name"]: e["value"] for e in environmentVariablesOverride})
        return {"build": build(status="IN_PROGRESS", phase="QUEUED", **self.started[-1])}


class FakeAthena:
    """Answers the evals query and the production query with fixed rows, after one RUNNING poll."""

    def __init__(self, state="SUCCEEDED"):
        self.state, self.started, self.polls = state, [], 0

    def start_query_execution(self, QueryString, WorkGroup, QueryExecutionContext, ExecutionParameters):
        self.started.append((QueryString, WorkGroup, QueryExecutionContext, ExecutionParameters))
        return {"QueryExecutionId": "evals" if "golden_live" in QueryString else "production"}

    def get_query_execution(self, QueryExecutionId):
        self.polls += 1
        state = "RUNNING" if self.polls == 1 else self.state
        return {"QueryExecution": {"Status": {"State": state, "StateChangeReason": "syntax error"}}}

    def get_paginator(self, name):
        assert name == "get_query_results"
        return self

    def paginate(self, QueryExecutionId):
        def page(cols, rows):
            head = {"Data": [{"VarCharValue": n} for n, _ in cols]}
            data = [{"Data": [{"VarCharValue": v} if v is not None else {} for v in r]} for r in rows]
            return {
                "ResultSet": {
                    "ResultSetMetadata": {"ColumnInfo": [{"Name": n, "Type": t} for n, t in cols]},
                    "Rows": [head, *data],
                }
            }

        if QueryExecutionId == "evals":
            cols = [("suite", "varchar"), ("metric", "varchar"), ("at", "varchar"), ("value", "double"), ("passed", "boolean"),
                    ("git_sha", "varchar"), ("model", "varchar"), ("judge", "varchar"), ("source", "varchar"),
                    ("op", "varchar"), ("bar", "double")]  # fmt: skip
            yield page(
                cols,
                [
                    [
                        "golden_live",
                        "digest pick precision",
                        "2026-11-27T10:00:00+00:00",
                        "0.9",
                        "true",
                        "abc",
                        MODELS[0],
                        JUDGES[0],
                        "ci",
                        ">=",
                        "0.8",
                    ]
                ],
            )
            yield {"ResultSet": {"Rows": [{"Data": [{"VarCharValue": "golden_offline"}, {"VarCharValue": "golden integrity"},
                   {"VarCharValue": "2026-11-27T10:01:00+00:00"}, {"VarCharValue": "1.0"}, {"VarCharValue": "true"}, {}, {}, {}, {"VarCharValue": "ci"}, {}, {}]}]}}  # fmt: skip
        else:
            cols = [("day", "varchar"), ("suite", "varchar"), ("value", "double"), ("n", "bigint")]
            yield page(
                cols,
                [
                    ["2026-11-27", "live_judge", "0.8", "6"],
                    ["2026-11-27", "judge_agreement", None, "1"],
                    ["2026-11-27", "run", "0.0123", "1"],
                    ["2026-11-27", "StoryErrors", "2", "1"],
                ],
            )


@pytest.fixture
def qa_env(aws, monkeypatch):
    monkeypatch.setattr(app, "_secret", None)
    monkeypatch.setenv("QA_MODELS", json.dumps(MODELS))
    monkeypatch.setenv("QA_JUDGES", json.dumps(JUDGES))
    monkeypatch.setenv("PROJECT", "quickread-qa-evals")
    monkeypatch.setenv("RUNS_BUCKET", "qa-runs")
    boto3.client("s3").create_bucket(Bucket="qa-runs", CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    fakes = {"codebuild": FakeCodeBuild(), "athena": FakeAthena()}
    real = boto3.client
    monkeypatch.setattr(app.boto3, "client", lambda name, **kw: fakes.get(name) or real(name, **kw))
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    return fakes


def req(method, path, data=None, cookie=None, query=None):
    ev = {
        "requestContext": {"http": {"method": method}},
        "rawPath": path,
        "headers": {"content-type": "application/json"} if method == "POST" else {},
        "body": json.dumps(data) if data is not None else "",
        "queryStringParameters": query,
    }
    if cookie:
        ev["cookies"] = [f"session={cookie}"]
    return app.handler(ev)


def body(resp):
    return json.loads(resp["body"])


@pytest.fixture
def cookie(qa_env):
    assert req("POST", "/api/login", {"password": "wrong"})["statusCode"] == 401
    resp = req("POST", "/api/login", {"password": PASSWORD})
    assert resp["statusCode"] == 204 and "HttpOnly" in resp["cookies"][0]
    return resp["cookies"][0].split(";")[0].split("=", 1)[1]


@pytest.mark.parametrize("method,path", [("GET", "/api/config"), ("GET", "/api/runs"), ("POST", "/api/runs"),
                                         ("GET", "/api/history"), ("GET", "/api/runs/" + "0" * 36)])  # fmt: skip
def test_every_route_needs_a_session(qa_env, method, path):
    resp = req(method, path, {} if method == "POST" else None, cookie="1.bad.cookie")
    assert resp["statusCode"] == 401
    assert qa_env["codebuild"].started == [] and qa_env["athena"].started == []


def test_writes_must_be_json(cookie):
    ev = {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/api/runs", "headers": {"content-type": "text/plain"},
          "body": "suites=ranking", "cookies": [f"session={cookie}"]}  # fmt: skip
    assert app.handler(ev)["statusCode"] == 415


def test_config_lists_suites_and_allowed_models(cookie):
    data = body(req("GET", "/api/config", cookie=cookie))
    assert [s["id"] for s in data["suites"]] == list(app.SUITES)
    assert {s["id"] for s in data["suites"] if not s["live"]} == {"offline"}
    assert data["models"] == MODELS and data["judges"] == JUDGES
    assert data["prompts"] == agents.prompts()  # the production prompts the form starts from (specs/019)
    assert list(data["signals"]) == list(agents.PROMPT_AGENTS)  # specs/024-agentcore-optimization
    assert data["signals"]["digest"] == [
        {"id": "Builtin.Faithfulness", "label": "AgentCore faithfulness", "owner": "agentcore"},
        {"id": "Builtin.GoalSuccessRate", "label": "AgentCore goal success", "owner": "agentcore"},
        {"id": "quickread", "label": "QuickRead judge rubric", "owner": "quickread"},
    ]
    assert data["agent_sections"] == {"digest": ["ranking", "summaries"], "podcast": ["podcasts"], "topics": ["chats"]}


def test_start_run_passes_the_choice_to_codebuild(cookie, qa_env):
    resp = req("POST", "/api/runs", {**GOOD, "suites": ["offline", "ranking", "ranking"], "guardrail": True}, cookie=cookie)
    assert resp["statusCode"] == 201
    assert qa_env["codebuild"].started == [
        {"SUITES": "ranking,offline", "MODEL_ID": MODELS[1], "JUDGE_MODEL_ID": JUDGES[0], "GUARDRAIL": "on", "PROMPT_CACHE": "on",
         "AGENTCORE": "off", "RECOMMEND": ""}
    ]  # fmt: skip
    run = body(resp)["run"]
    assert run["status"] == "queued" and run["suites"] == ["ranking", "offline"] and run["guardrail"] is True
    assert run["prompt_cache"] is True  # on unless the request turns it off (specs/022-prompt-caching)
    assert run["agentcore"] is False  # off unless the request turns it on (specs/023-agentcore-evaluations)
    assert run["recommend"] is False  # none unless the request asks (specs/024-agentcore-optimization)


def test_a_run_without_prompt_caching(cookie, qa_env):
    resp = req("POST", "/api/runs", {**GOOD, "prompt_cache": False}, cookie=cookie)
    assert resp["statusCode"] == 201 and qa_env["codebuild"].started[0]["PROMPT_CACHE"] == "off"
    assert body(resp)["run"]["prompt_cache"] is False


def test_a_run_with_agentcore_evaluations(cookie, qa_env):  # specs/023-agentcore-evaluations
    resp = req("POST", "/api/runs", {**GOOD, "agentcore": True}, cookie=cookie)
    assert resp["statusCode"] == 201 and qa_env["codebuild"].started[0]["AGENTCORE"] == "on"
    assert body(resp)["run"]["agentcore"] is True
    resp = req("POST", "/api/runs", {**GOOD, "agentcore": True, "suites": ["offline", "guardrail"]}, cookie=cookie)
    assert resp["statusCode"] == 400 and "pick one of them" in body(resp)["error"]  # nothing for AgentCore to score


def test_a_run_that_asks_for_a_prompt_recommendation(cookie, qa_env):  # specs/024-agentcore-optimization
    resp = req("POST", "/api/runs", {**GOOD, "recommend": {"agent": "digest", "signal": "quickread"}}, cookie=cookie)
    assert resp["statusCode"] == 201 and qa_env["codebuild"].started[0]["RECOMMEND"] == "digest:quickread"
    assert body(resp)["run"]["recommend"] == {"agent": "digest", "signal": "quickread"}
    podcast = {"agent": "podcast", "signal": "Builtin.Faithfulness"}
    resp = req("POST", "/api/runs", {**GOOD, "recommend": podcast}, cookie=cookie)
    assert resp["statusCode"] == 400
    assert body(resp)["error"] == "A podcast prompt recommendation needs one of these evals: Podcasts."
    resp = req("POST", "/api/runs", {**GOOD, "recommend": {"agent": "digest", "signal": "Builtin.Helpfulness"}}, cookie=cookie)
    assert body(resp)["error"].startswith(
        'recommend must be {"agent", "signal"} with a signal of that agent: digest: Builtin.Faithfulness, '
        "Builtin.GoalSuccessRate, quickread; podcast: "
    )
    assert len(qa_env["codebuild"].started) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"suites": []},
        {"suites": "ranking"},
        {"suites": ["ranking", "bogus"]},
        {"model": "eu.amazon.nova-premier-v1:0"},
        {"judge": "claude-haiku-5-5"},  # a model, but not an allowed judge
        {"guardrail": "yes"},
        {"prompt_cache": "off"},
        {"prompt_cache": None},
        {"agentcore": "on"},
        {"agentcore": None},
        {"agentcore": True, "suites": ["offline"]},
        {"recommend": "digest"},
        {"recommend": False},
        {"recommend": {"agent": "digest"}},
        {"recommend": {"agent": "digest", "signal": "quickread", "extra": 1}},
        {"recommend": {"agent": ["digest"], "signal": "quickread"}},
        {"recommend": {"agent": "ranking", "signal": "Builtin.Faithfulness"}},
        {"recommend": {"agent": "topics", "signal": "Builtin.Helpfulness"}},  # no topic chats in the suites
    ],
)
def test_bad_run_requests_start_nothing(cookie, qa_env, change):
    resp = req("POST", "/api/runs", {**GOOD, **change}, cookie=cookie)
    assert resp["statusCode"] == 400 and body(resp)["error"]
    assert qa_env["codebuild"].started == []


def test_edited_prompts_and_label_reach_the_run(cookie, qa_env):  # specs/019-prompt-experiments
    production = agents.prompts()
    prompts = {"topics": "Be terse.", "digest": "Pick one story.", "podcast": production["podcast"]}  # podcast: unchanged
    resp = req("POST", "/api/runs", {**GOOD, "prompts": prompts, "label": " weak digest "}, cookie=cookie)
    assert resp["statusCode"] == 201
    env = qa_env["codebuild"].started[0]
    assert env["LABEL"] == "weak digest" and env["PROMPT_AGENTS"] == "digest,topics"
    assert env["PROMPTS_KEY"].startswith("prompts/") and env["PROMPTS_KEY"].endswith(".json")
    stored = boto3.client("s3").get_object(Bucket="qa-runs", Key=env["PROMPTS_KEY"])["Body"].read()
    assert json.loads(stored) == {"digest": "Pick one story.", "topics": "Be terse."}
    run = body(resp)["run"]
    assert run["label"] == "weak digest" and run["edited_prompts"] == ["digest", "topics"]
    assert agents.prompts() == production  # the app process itself never runs with them


def test_production_prompts_and_blank_label_add_nothing(cookie, qa_env):
    resp = req("POST", "/api/runs", {**GOOD, "prompts": agents.prompts(), "label": "  "}, cookie=cookie)
    assert resp["statusCode"] == 201
    assert set(qa_env["codebuild"].started[0]) == {
        "SUITES",
        "MODEL_ID",
        "JUDGE_MODEL_ID",
        "GUARDRAIL",
        "PROMPT_CACHE",
        "AGENTCORE",
        "RECOMMEND",
    }


@pytest.mark.parametrize(
    "change",
    [
        {"prompts": {"judge": "x"}},
        {"prompts": {"digest": "   "}},
        {"prompts": {"digest": "x" * (app.MAX_PROMPT + 1)}},
        {"prompts": {"digest": 3}},
        {"prompts": ["digest"]},
        {"prompts": {"digest": "Pick one."}, "suites": ["offline"]},  # no agent runs: the edit would do nothing
        {"label": "x" * (app.MAX_LABEL + 1)},
        {"label": "line\nbreak"},
        {"label": 7},
    ],
)
def test_bad_prompt_or_label_starts_nothing(cookie, qa_env, change):
    resp = req("POST", "/api/runs", {**GOOD, **change}, cookie=cookie)
    assert resp["statusCode"] == 400 and body(resp)["error"]
    assert qa_env["codebuild"].started == []
    assert "Contents" not in boto3.client("s3").list_objects_v2(Bucket="qa-runs")


def test_run_view_shows_label_and_edited_prompts(cookie, qa_env):
    qa_env["codebuild"].builds = [build("e" * 36, LABEL="weak digest", PROMPT_AGENTS="digest", PROMPTS_KEY="prompts/x.json")]
    run = body(req("GET", "/api/runs", cookie=cookie))["runs"][0]
    assert run["label"] == "weak digest" and run["edited_prompts"] == ["digest"]


def test_a_model_may_judge_itself(cookie, qa_env):
    resp = req("POST", "/api/runs", {**GOOD, "model": MODELS[0], "judge": MODELS[0]}, cookie=cookie)
    assert resp["statusCode"] == 201
    assert qa_env["codebuild"].started[0]["JUDGE_MODEL_ID"] == MODELS[0] == JUDGES[1]


def test_one_run_at_a_time(cookie, qa_env):
    qa_env["codebuild"].builds = [build(status="IN_PROGRESS", phase="BUILD"), build("1" * 36)]
    resp = req("POST", "/api/runs", GOOD, cookie=cookie)
    assert resp["statusCode"] == 409 and qa_env["codebuild"].started == []


def test_run_list_maps_builds(cookie, qa_env):
    qa_env["codebuild"].builds = [
        build("a" * 36, status="IN_PROGRESS", phase="PROVISIONING"),
        build(
            "b" * 36,
            status="IN_PROGRESS",
            phase="BUILD",
            GUARDRAIL="on",
            PROMPT_CACHE="off",
            AGENTCORE="on",
            RECOMMEND="topics:Builtin.Helpfulness",
        ),
        build("c" * 36, status="FAILED", RECOMMEND=""),
        build("d" * 36, status="TIMED_OUT"),
        build("e" * 36),
    ]
    runs = body(req("GET", "/api/runs", cookie=cookie))["runs"]
    assert [r["status"] for r in runs] == ["queued", "running", "failed", "errored", "passed"]
    assert runs[1]["recommend"] == {"agent": "topics", "signal": "Builtin.Helpfulness"} and runs[2]["recommend"] is False
    assert runs[1]["guardrail"] is True and runs[1]["prompt_cache"] is False and runs[1]["agentcore"] is True and runs[4] == {
        "id": "e" * 36, "status": "passed", "suites": ["ranking", "offline"], "model": MODELS[0], "judge": JUDGES[0],
        "guardrail": False, "prompt_cache": None, "agentcore": None, "recommend": None,  # None: started before specs/022-024
        "git_sha": "abc1234", "label": None, "edited_prompts": [],
        "started": "2026-11-27T10:00:00+00:00", "ended": "2026-11-27T10:09:00+00:00",
        "log_url": "https://console.aws.amazon.com/cloudwatch/home#logsV2:x",
    }  # fmt: skip


def test_run_page_has_its_reports(cookie, qa_env):
    rid = "f" * 36
    qa_env["codebuild"].builds = [build(rid)]
    report = {
        "passed": False,
        "metrics": [{"name": "digest produced", "value": 1, "op": "==", "bar": 1, "passed": True}],
        "failures": [{"id": "rank-001", "why": "x"}],
    }
    boto3.client("s3").put_object(Bucket="qa-runs", Key=f"runs/{rid}/live.json", Body=json.dumps(report))
    data = body(req("GET", f"/api/runs/{rid}", cookie=cookie))
    assert data["run"]["id"] == rid and data["reports"] == {"live": report}  # no offline report written: left out


@pytest.mark.parametrize("rid", ["a" * 36, "../../etc", "a" * 37])
def test_unknown_or_malformed_run_is_404(cookie, qa_env, rid):
    assert req("GET", f"/api/runs/{rid}", cookie=cookie)["statusCode"] == 404


def test_history_shapes_ledger_rows(cookie, qa_env):
    data = body(
        req("GET", "/api/history", cookie=cookie, query={"from": "2026-11-27T09:00:00+01:00", "to": "2026-11-28T00:30:00.5Z"})
    )
    (evals_sql, *_, evals_params), (prod_sql, *_, prod_params) = qa_env["athena"].started
    assert all(s[1] == "quickread" and s[2] == {"Database": "quickread_quality"} for s in qa_env["athena"].started)
    # days for partitions, exact UTC times for eval points; all re-formatted by the app (research.md R2)
    assert evals_params == ["'2026-11-27'", "'2026-11-28'", "'2026-11-27T08:00:00+00:00'", "'2026-11-28T00:30:00+00:00'"]
    assert prod_params == ["'2026-11-27'", "'2026-11-28'"] and "from_iso8601_timestamp" not in prod_sql
    assert "feedback" not in prod_sql
    assert evals_sql.count("?") == 4 and prod_sql.count("?") == 2
    assert (data["from"], data["to"]) == ("2026-11-27T08:00:00+00:00", "2026-11-28T00:30:00+00:00")
    assert data["evals"][0] == {"suite": "golden_live", "metric": "digest pick precision", "at": "2026-11-27T10:00:00+00:00",
                                "value": 0.9, "passed": True, "git_sha": "abc", "model": MODELS[0], "judge": JUDGES[0], "source": "ci", "op": ">=", "bar": 0.8}  # fmt: skip
    assert data["evals"][1]["metric"] == "golden integrity" and data["evals"][1]["model"] is None  # second page, no header
    assert data["evals"][1]["bar"] is None  # written before specs/021-history-chart-clarity
    assert data["production"] == [
        {"day": "2026-11-27", "measure": "Live judge faithfulness", "value": 0.8, "n": 6, "op": ">=", "bar": 0.8},
        {"day": "2026-11-27", "measure": "Digest agent cost (USD)", "value": 0.0123, "n": 1, "op": None, "bar": None},
        {"day": "2026-11-27", "measure": "Story comparison failures", "value": 2, "n": 1, "op": None, "bar": None},
    ]  # kappa undefined (null) leaves no point
    assert "StoryErrors" in prod_sql and "element_at(metrics, measure)" in prod_sql
    assert "element_at(metrics, 'DigestCostUsd') IS NOT NULL" in prod_sql  # older runs have no cost: no point, no error


def test_history_defaults_to_the_last_30_days(cookie, qa_env):
    data = body(req("GET", "/api/history", cookie=cookie))
    start, end = (datetime.fromisoformat(data[k]) for k in ("from", "to"))
    assert end - start == timedelta(days=30) and abs(datetime.now(UTC) - end) < timedelta(minutes=1)


@pytest.mark.parametrize(
    "query",
    [
        {"from": "2026-11-27T09:00:00Z"},  # to missing
        {"to": "2026-11-27T09:00:00Z"},
        {"from": "yesterday", "to": "2026-11-27T09:00:00Z"},
        {"from": "2026-11-27T09:00:00", "to": "2026-11-27T10:00:00"},  # no offset
        {"from": "2026-11-27T10:00:00Z", "to": "2026-11-27T10:00:00Z"},  # empty
        {"from": "2026-11-27T11:00:00Z", "to": "2026-11-27T10:00:00Z"},  # reversed
        {"from": "2024-11-26T10:00:00Z", "to": "2026-11-27T10:00:00Z"},  # over 730 days
        {"from": "2026-11-27T09:00:00Z'; DROP TABLE checks; --", "to": "2026-11-27T10:00:00Z"},
        {"from": "0001-01-01T00:00:00+14:00", "to": "0001-01-02T00:00:00+14:00"},  # no UTC equivalent
    ],
)
def test_history_range_is_validated(cookie, qa_env, query):
    resp = req("GET", "/api/history", cookie=cookie, query=query)
    assert resp["statusCode"] == 400 and body(resp)["error"]
    assert qa_env["athena"].started == []


def test_history_failure_is_a_502(cookie, qa_env):
    qa_env["athena"].state = "FAILED"
    resp = req("GET", "/api/history", cookie=cookie)
    assert resp["statusCode"] == 502 and "syntax error" in body(resp)["error"]


def test_guardrail_suite_turns_the_guardrail_on(cookie, qa_env):
    req("POST", "/api/runs", {**GOOD, "suites": ["guardrail"], "guardrail": False}, cookie=cookie)
    assert qa_env["codebuild"].started[0]["GUARDRAIL"] == "on"  # evals/live.py needs GUARDRAIL_ID for that section


# ---- scripts/qa_run.sh with stand-ins for uv and aws that log their arguments and write the reports


STUB = """#!/bin/sh
echo "$(basename "$0") $*" >> "$LOG"
case "$*" in
  *"bedrock list-guardrails"*) echo gr-123 ;;
  *"s3 cp --quiet s3://"*) [ -z "${S3_FAIL:-}" ] || exit 1 ;;
  *"evals/live.py"*) echo "GUARDRAIL_ID=${GUARDRAIL_ID:-} PROMPT_CACHE=${PROMPT_CACHE:-}" >> "$LOG"; echo '{}' > build/live.json; exit "${LIVE_EXIT:-0}" ;;
  *"evals/offline.py"*) [ -n "${NO_OFFLINE_REPORT:-}" ] || echo '{}' > build/offline.json ;;
esac
"""


def qa_run(tmp_path, suites, guardrail="off", **env):
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    shutil.copy(Path(__file__).parent.parent / "scripts/qa_run.sh", root / "scripts/qa_run.sh")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name in ("uv", "aws"):
        (bin_ / name).write_text(STUB)
        (bin_ / name).chmod(0o755)
    log = tmp_path / "log"
    run_env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "LOG": str(log), "SUITES": suites, "GUARDRAIL": guardrail,
               "MODEL_ID": "m", "JUDGE_MODEL_ID": "j", "RUNS_BUCKET": "runs", "CODEBUILD_BUILD_ID": "quickread-qa-evals:abc", **env}  # fmt: skip
    code = subprocess.run(["sh", str(root / "scripts/qa_run.sh")], env=run_env, capture_output=True, check=False).returncode  # noqa: S603, S607
    return code, log.read_text().splitlines()


def test_run_script_hands_edited_prompts_to_the_live_evals(tmp_path):  # specs/019-prompt-experiments
    code, log = qa_run(tmp_path, "ranking,offline", PROMPTS_KEY="prompts/abc.json")
    assert code == 0
    assert "aws s3 cp --quiet s3://runs/prompts/abc.json build/prompts.json" in log
    assert "uv run python evals/live.py --only ranking --report build/live.json --prompts build/prompts.json" in log
    assert qa_run(tmp_path / "a", "ranking", PROMPTS_KEY="prompts/abc.json", S3_FAIL="1")[0] == 1  # never silently production


def test_run_script_runs_live_and_offline_and_keeps_both(tmp_path):
    code, log = qa_run(tmp_path, "ranking,summaries,offline", guardrail="on")
    assert code == 0
    assert "uv run python evals/live.py --only ranking,summaries --report build/live.json" in log
    assert "GUARDRAIL_ID=gr-123 PROMPT_CACHE=" in log  # nothing set: evals/live.py caches by default
    assert "aws s3 cp --quiet build/live.json s3://runs/runs/abc/live.json" in log
    assert "uv run python -m quickread.ledger golden_live build/live.json qa" in log
    assert "uv run python -m quickread.ledger golden_offline build/offline.json qa" in log
    assert not any("ledger redteam" in line for line in log)


def test_run_script_leaves_prompt_caching_to_the_environment(tmp_path):  # specs/022-prompt-caching
    code, log = qa_run(tmp_path, "summaries", PROMPT_CACHE="off")
    assert code == 0 and "GUARDRAIL_ID= PROMPT_CACHE=off" in log  # the live evals see the run's choice


def test_run_script_turns_agentcore_on_for_the_live_evals(tmp_path):  # specs/023-agentcore-evaluations
    code, log = qa_run(tmp_path, "summaries,offline", AGENTCORE="on", PROMPTS_KEY="prompts/abc.json")
    assert code == 0
    assert "uv run python evals/live.py --only summaries --report build/live.json --prompts build/prompts.json --agentcore" in log
    code, log = qa_run(tmp_path / "a", "summaries", AGENTCORE="off")
    assert code == 0 and "uv run python evals/live.py --only summaries --report build/live.json" in log


def test_run_script_asks_for_a_prompt_recommendation(tmp_path):  # specs/024-agentcore-optimization
    code, log = qa_run(tmp_path, "summaries,offline", AGENTCORE="on", RECOMMEND="digest:quickread")
    assert code == 0
    assert "uv run python evals/live.py --only summaries --report build/live.json --agentcore --recommend digest:quickread" in log
    code, log = qa_run(tmp_path / "a", "summaries", RECOMMEND="")
    assert code == 0 and "uv run python evals/live.py --only summaries --report build/live.json" in log


def test_run_script_keeps_red_team_attacks(tmp_path):
    code, log = qa_run(tmp_path, "redteam")
    assert code == 0
    assert "uv run python evals/live.py --only redteam --report build/live.json" in log
    assert "uv run python -m quickread.ledger redteam build/live.json qa" in log


def test_run_script_offline_only_and_failures(tmp_path):
    code, log = qa_run(tmp_path, "offline")
    assert code == 0 and not any("live.py" in line or "bedrock" in line for line in log)
    assert qa_run(tmp_path / "a", "ranking", LIVE_EXIT="1")[0] == 1  # a missed bar fails the build, report still kept
    code, log = qa_run(tmp_path / "b", "offline", NO_OFFLINE_REPORT="1")
    assert code == 1 and not any("quickread.ledger" in line for line in log)  # nothing to keep: the run broke


def test_learning_report_reads_only_the_latest_snapshot(cookie, monkeypatch):
    monkeypatch.setenv("QUALITY_BUCKET", "qa-runs")
    assert req("GET", "/api/learning")["statusCode"] == 401
    assert body(req("GET", "/api/learning", cookie=cookie)) == {}
    boto3.client("s3").put_object(Bucket="qa-runs", Key="ledger/learning/aggregate.json", Body=b'{"shadow":14}')
    assert body(req("GET", "/api/learning", cookie=cookie)) == {"shadow": 14}


def test_qa_and_reader_credentials_are_independent(qa_env, cookie, pool):
    from test_accounts import cookie as reader_cookie, login, request

    assert not hasattr(app.web, "login")
    assert request("me", session="session=" + cookie)["statusCode"] == 401
    assert request("me", session="__Host-reader=" + cookie)["statusCode"] == 401
    reader = reader_cookie(login()).split("=", 1)[1]
    assert req("GET", "/api/config", cookie=reader)["statusCode"] == 401
    assert req("GET", "/api/config", cookie=cookie)["statusCode"] == 200
