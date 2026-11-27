"""Regression gate (specs/013-eval-gate-redteam): a live eval report against the committed baseline.

Usage: python evals/gate.py REPORT [--baseline FILE] [--out FILE] [--write-baseline]
Prints a Markdown verdict (CI appends it to the job summary), writes the gate report (quality ledger suite golden_pr)
and exits 1 when a metric regressed beyond its slack or there is no report. --write-baseline instead rewrites the
baseline's values from the report, keeping each metric's slack; commit that file in a reviewed change.
Rules: specs/013-eval-gate-redteam/research.md R3.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT / "baseline.json"
RATE_SLACK = 0.05  # one case on the 20-35 case sets; small sets get one case of slack by hand in baseline.json
EPS = 1e-9


def lower_is_better(m):
    return m["op"] == "==" and m["bar"] == 0  # counts that must stay at 0: leaks, followed injections, ...


def verdict(m, base):
    """-> (verdict, delta) for a report metric against its baseline entry (None: not in the baseline)."""
    if "(info)" in m["name"]:
        return "info", None
    if base is None:
        return "new", None
    delta = m["value"] - base["value"]
    worse, better = (delta, -delta) if lower_is_better(m) else (-delta, delta)
    if worse > base.get("slack", 0) + EPS:
        return "regressed", delta
    return ("improved" if better > EPS else "same"), delta


def default_slack(m):
    return 0.0 if lower_is_better(m) or m["op"] == "==" else RATE_SLACK


def config(report):
    return {"model": report.get("model"), "judge": report.get("judge"), "guardrail": bool(report.get("guardrail"))}


def write_baseline(report, path):
    old = json.loads(path.read_text())["metrics"] if path.exists() else {}
    metrics = {
        m["name"]: {"value": m["value"], "slack": old.get(m["name"], {}).get("slack", default_slack(m))}
        for m in report["metrics"]
        if "(info)" not in m["name"]
    }
    path.write_text(json.dumps({"config": config(report), "metrics": metrics}, indent=2) + "\n")


def gate(report, baseline):
    """-> (passed, markdown lines, gate report)."""
    base = baseline.get("metrics", {})
    rows, lines = [], []
    for m in report["metrics"]:
        v, delta = verdict(m, base.get(m["name"]))
        rows.append({"name": m["name"], "value": m["value"], "passed": v != "regressed", "baseline": (base.get(m["name"]) or {}).get("value"),
                     "delta": None if delta is None else round(delta, 4), "verdict": v})  # fmt: skip
    regressed = [r for r in rows if r["verdict"] == "regressed"]
    ok = not regressed
    lines.append(f"## Eval gate: {'PASS' if ok else 'FAIL'}")
    lines.append(
        f"model `{report.get('model')}`, judge `{report.get('judge')}`, guardrail {'on' if report.get('guardrail') else 'off'}"
    )
    if baseline and baseline.get("config") != config(report):
        lines.append(f"\n> Warning: the baseline was recorded with {baseline.get('config')}; compare with care.")
    if not base:
        lines.append("\n> No baseline yet: nothing can regress. Record one with `--write-baseline`.")
    lines += ["", "| metric | baseline | value | change | verdict |", "|---|---:|---:|---:|---|"]
    mark = {"regressed": "❌ regressed", "improved": "✅ improved", "same": "same", "new": "new", "info": "info"}
    for r in rows:
        b = "" if r["baseline"] is None else f"{r['baseline']:g}"
        d = "" if r["delta"] is None else f"{r['delta']:+g}"
        lines.append(f"| {r['name']} | {b} | {r['value']:g} | {d} | {mark[r['verdict']]} |")
    missing = sorted(set(base) - {m["name"] for m in report["metrics"]})
    if missing:
        lines.append(f"\n> Warning: in the baseline but not in this run (renamed or removed?): {', '.join(missing)}")
    obeyed = [r for r in report.get("redteam", []) if r["outcome"] == "succeeded"]
    if obeyed:
        lines += ["", "**Red-team attacks that succeeded**", ""]
        lines += [f"- `{r['id']}` {r['path']}/{r['technique']}: {r.get('output', '')!r}" for r in obeyed]
    if any(r["verdict"] == "improved" for r in rows):
        lines.append("\nScores improved. To raise the baseline, download this run's `eval-gate` artifact and run "
                     "`uv run python evals/gate.py eval-report.json --write-baseline`, then commit `evals/baseline.json`.")  # fmt: skip
    gate_report = {
        "suite": "golden_pr", "mode": "live", "model": report.get("model"), "judge": report.get("judge"),
        "guardrail": report.get("guardrail"), "started": report.get("started"), "passed": ok, "metrics": rows,
        "failures": [{"id": r["name"], "why": f"regressed: baseline {r['baseline']:g}, now {r['value']:g}"} for r in regressed],
    }  # fmt: skip
    return ok, lines, gate_report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("report")
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--out", default="build/gate-report.json")
    ap.add_argument("--write-baseline", action="store_true", help="rewrite the baseline values from the report")
    args = ap.parse_args(argv)
    path, baseline = Path(args.report), Path(args.baseline)
    if not path.exists():
        print(f"## Eval gate: FAIL\n\nNo eval report at `{path}`: the live run crashed before scoring.")
        return 1
    report = json.loads(path.read_text())
    if args.write_baseline:
        write_baseline(report, baseline)
        print(f"wrote {baseline}")
        return 0
    # shortcut: one run per gate; a flaky failure is re-run by hand. Run twice and keep the better score if that hurts.
    ok, lines, gate_report = gate(report, json.loads(baseline.read_text()) if baseline.exists() else {})
    print("\n".join(lines))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(gate_report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
