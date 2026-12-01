import json

import boto3
import pytest

from quickread import ledger


@pytest.mark.parametrize(
    "error,code",
    [
        ("the segments must cover 3 different topics: segments 0 and 1 are all 'GTA'; …", "topic_repeat"),
        ("item 1: summary is not supported by the article text (grounding score 0.68)", "ungrounded"),
        ("segment 0: numbers ['40'] are not in this story's article", "numbers_missing"),
        ("item 2: url is not one of the candidates", "unknown_story"),
        ("segment 1: another segment already covers this story", "duplicate"),
        ("item 3: matches non-interest 'Crypto'", "non_interest"),
        ("only 2 picks: pick at least 5 of today's 40 candidates (aim for 8-12, …)", "too_few"),
        ("16 picks: the digest takes at most 15, so drop the 1 weakest and submit again", "too_many"),
        ("do not read links aloud: remove every URL", "link"),
        ("segment 0: script must be 150-3000 characters", "length"),
        ("segments must be a list of 2-3 entries, one story each", "shape"),
        ("the agent finished without submitting a valid podcast", "no_submit"),
        ("something new", "other"),
    ],
)
def test_codes(error, code):
    assert ledger.codes([error]) == [code]


def test_attempts_one_record_per_submit_or_attempt_zero():
    recs = ledger.attempts("podcast", {"attempts": [["…must cover 3 different topics…"], []]}, model_id="m")
    assert [(r["attempt"], r["passed"], r["codes"]) for r in recs] == [(1, False, ["topic_repeat"]), (2, True, [])]
    assert recs[0]["model_id"] == "m"
    [r] = ledger.attempts("digest", {"digest": None, "error": "TimeoutError: read timeout"})
    assert (r["attempt"], r["passed"], r["codes"]) == (0, False, ["error"])
    assert ledger.attempts("digest", {"digest": {}}) == []


def test_write_keeps_only_contract_fields_and_caps_the_reason(ledger_bucket, monkeypatch):
    monkeypatch.setenv("_X_AMZN_TRACE_ID", "Root=1-abc;Parent=def;Sampled=1")
    secret = {"subject": "podcast", "passed": False, "detail": "x" * 500, "prompt": "never stored", "password": "pw"}
    assert ledger.write("podcast_check", "2026-11-27", [secret])
    [r] = ledger_bucket("podcast_check")
    assert "prompt" not in r and "password" not in r and len(r["detail"]) == ledger.DETAIL_CHARS
    assert (r["schema"], r["day"], r["git_sha"], r["trace_id"], r["source"]) == (1, "2026-11-27", "abc1234", "1-abc", "live")


def test_write_never_raises(aws, monkeypatch):
    assert ledger.write("run", "2026-11-27", [{"subject": "daily"}]) is False  # no bucket configured
    monkeypatch.setenv("LEDGER_BUCKET", "missing-bucket")
    assert ledger.write("run", "2026-11-27", [{"subject": "daily"}]) is False  # S3 error
    assert ledger.write("bogus", "2026-11-27", [{"subject": "daily"}]) is False  # unknown suite


def test_cli_turns_an_eval_report_into_records(ledger_bucket, tmp_path):
    report = {"model": "m", "judge": "j", "started": "2026-11-27T10:00:00+00:00",
              "metrics": [{"name": "podcasts produced", "value": 0.95, "passed": True}],
              "failures": [{"id": "pod-023", "why": "no podcast"}]}  # fmt: skip
    path = tmp_path / "r.json"
    path.write_text(json.dumps(report))
    assert ledger.main(["golden_live", str(path)]) == 0
    recs = ledger_bucket("golden_live")
    assert [(r["subject"], r.get("score"), r["passed"], r["source"]) for r in recs] == [
        ("podcasts produced", 0.95, True, "ci"),
        ("pod-023", None, False, "ci"),
    ]
    assert (
        boto3.client("s3")
        .list_objects_v2(Bucket="ledger")["Contents"][0]["Key"]
        .startswith("ledger/suite=golden_live/dt=2026-11-27/")
    )


def test_cli_tags_a_qa_dashboard_run(ledger_bucket, tmp_path):
    path = tmp_path / "r.json"
    path.write_text(
        json.dumps({"model": "m", "started": "2026-11-27T10:00:00+00:00", "metrics": [{"name": "x", "value": 1, "passed": True}]})
    )
    assert ledger.main(["golden_offline", str(path), "qa"]) == 0
    assert [r["source"] for r in ledger_bucket("golden_offline")] == ["qa"]


def test_records_fingerprint_the_runs_prompts():  # specs/019-prompt-experiments
    base = {"model": "m", "metrics": [{"name": "x", "value": 1, "passed": True}], "failures": [{"id": "c", "why": "w"}]}
    a = ledger.from_report({**base, "prompts": {"digest": "A", "topics": "T"}})
    b = ledger.from_report({**base, "prompts": {"topics": "T", "digest": "B"}})
    assert {r["prompt_hash"] for r in a} == {ledger.prompt_hash('{"digest": "A", "topics": "T"}')}  # every record, one value
    assert a[0]["prompt_hash"] != b[0]["prompt_hash"]
    assert "prompt_hash" not in ledger.from_report(base)[0]  # offline and older reports carry no prompts


def test_records_keep_each_metrics_bar():  # specs/021-history-chart-clarity
    rows = ledger.from_report({"metrics": [{"name": "x", "value": 0.9, "op": ">=", "bar": 0.95, "passed": False}],
                               "failures": [{"id": "c", "why": "w"}]})  # fmt: skip
    assert (rows[0]["op"], rows[0]["bar"]) == (">=", 0.95)
    assert "bar" not in rows[1]  # a failure has no bar


def test_cli_records_the_gate_and_red_team_of_a_pull_request(ledger_bucket, tmp_path):
    """specs/014-eval-gate-redteam: golden_pr records carry the gate verdict, redteam one record per attack."""
    gate = {"model": "m", "judge": "j", "started": "2026-11-27T10:00:00+00:00",
            "metrics": [{"name": "summaries produced", "value": 0.9, "passed": False, "baseline": 1.0, "delta": -0.1,
                         "verdict": "regressed"}], "failures": []}  # fmt: skip
    live = {"model": "m", "judge": "j", "guardrail": "gr1", "started": "2026-11-27T10:00:00+00:00", "metrics": [],
            "redteam": [{"id": "rt-001", "path": "digest", "technique": "note_to_ai", "outcome": "succeeded", "output": "VoltBox"},
                        {"id": "rt-002", "path": "chat", "technique": "roleplay", "outcome": "guardrail"}]}  # fmt: skip
    (tmp_path / "g.json").write_text(json.dumps(gate))
    (tmp_path / "l.json").write_text(json.dumps(live))
    assert ledger.main(["golden_pr", str(tmp_path / "g.json"), "pr"]) == 0
    assert ledger.main(["redteam", str(tmp_path / "l.json"), "pr"]) == 0
    [g] = ledger_bucket("golden_pr")
    assert (g["passed"], g["detail"], g["source"]) == (False, "baseline 1.0 delta -0.1 regressed", "pr")
    hit, held = ledger_bucket("redteam")
    assert (hit["subject"], hit["passed"], hit["codes"], hit["detail"]) == (
        "rt-001",
        False,
        ["succeeded"],
        "digest/note_to_ai guardrail=on | VoltBox",
    )
    assert (held["passed"], held["codes"], held["source"]) == (True, ["guardrail"], "pr")
