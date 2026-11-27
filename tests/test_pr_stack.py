"""scripts/pr_stack.sh sweep (specs/017-pr-agent-stacks/contracts/pr-stack.md) against fake `aws` and `tofu` commands."""

import json
import os
import shutil
import subprocess
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A stand-in for the AWS CLI over a JSON world: state objects {key: last modified}, runtime log groups, tagged
# resources [arn, PR], roles [arn, name]. Every call is logged; deletes change the world.
FAKE_AWS = textwrap.dedent("""\
    #!/usr/bin/env python3
    import json, os, sys
    path = os.environ["FAKE_WORLD"]
    w = json.load(open(path))
    a = sys.argv[1:]
    w["calls"].append(" ".join(a))
    def arg(name):
        return a[a.index(name) + 1]
    if a[:2] == ["sts", "get-caller-identity"]:
        print("123456789012")
    elif a[:2] == ["s3api", "list-objects-v2"]:
        keys = sorted(w["objects"])
        if "Key,LastModified" in arg("--query"):
            print("\\n".join(f"{k}\\t{w['objects'][k]}" for k in keys))
        else:
            print("\\t".join(keys))
    elif a[:2] == ["s3api", "head-object"]:
        sys.exit(0 if arg("--key") in w["objects"] else 255)
    elif a[:2] == ["s3", "rm"]:
        w["objects"].pop(a[-1].split("/", 3)[3], None)
    elif a[:2] == ["logs", "describe-log-groups"]:
        print("\\t".join(g for g in w["logs"] if g.startswith(arg("--log-group-name-prefix"))))
    elif a[:2] == ["logs", "delete-log-group"]:
        w["logs"].remove(arg("--log-group-name"))
    elif a[:2] == ["resourcegroupstaggingapi", "get-resources"]:
        print("\\n".join("\\t".join(r) for r in w["tagged"]))
    elif a[:2] == ["iam", "list-roles"]:
        print("\\n".join("\\t".join(r) for r in w["roles"]))
    json.dump(w, open(path, "w"))
""")


def run_sweep(tmp_path, world):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "infra").mkdir()
    shutil.copy(ROOT / "scripts/pr_stack.sh", tmp_path / "scripts/pr_stack.sh")
    shutil.copy(ROOT / "infra/backend.hcl.example", tmp_path / "infra/backend.hcl.example")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "aws").write_text(FAKE_AWS)
    (bin_ / "tofu").write_text('#!/bin/sh\necho "tofu $*" >> "$FAKE_TOFU_LOG"\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    (tmp_path / "world.json").write_text(json.dumps({**world, "calls": []}))
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "FAKE_WORLD": str(tmp_path / "world.json"),
           "FAKE_TOFU_LOG": str(tmp_path / "tofu.log")}  # fmt: skip
    out = subprocess.run(["/bin/sh", "scripts/pr_stack.sh", "sweep"], cwd=tmp_path, env=env, capture_output=True, text=True)
    tofu = (tmp_path / "tofu.log").read_text() if (tmp_path / "tofu.log").exists() else ""
    return out, json.loads((tmp_path / "world.json").read_text()), tofu


def test_sweep_destroys_old_stacks_keeps_running_ones_and_fails_on_leftovers(tmp_path):
    old, new = (datetime.now(UTC) - timedelta(hours=h) for h in (3, 0.1))
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S+00:00")  # noqa: E731 - as the CLI prints LastModified
    runtime = "/aws/bedrock-agentcore/runtimes/quickread_pr_{}_agents-x/runtime-logs"
    world = {
        "objects": {
            "quickread/pr/5.tfstate": stamp(old),  # a killed run's stack: destroyed
            "quickread/pr/6.tfstate": stamp(new),  # a run in progress
            "quickread/pr/7.tfstate.tflock": stamp(old),  # a killed run's lock: removed
            "quickread/pr/8.tfstate.tflock": stamp(new),  # a first deploy, no state written yet: still running
        },
        "logs": [runtime.format(n) for n in (5, 6, 8, 9)],
        "tagged": [
            ["arn:aws:dynamodb:eu-central-1:123456789012:table/quickread-pr-8", "8"],
            ["arn:aws:s3:::quickread-pr-9-code-abc", "9"],
        ],  # fmt: skip
        "roles": [["arn:aws:iam::123456789012:role/quickread-pr-6-agent", "quickread-pr-6-agent"]],
    }

    out, world, tofu = run_sweep(tmp_path, world)

    assert "destroy" in tofu and "pr=5" in tofu and "pr=6" not in tofu and "pr=8" not in tofu
    assert sorted(world["objects"]) == ["quickread/pr/6.tfstate", "quickread/pr/8.tfstate.tflock"]
    assert world["logs"] == [runtime.format(6), runtime.format(8)]  # 5 with its stack, 9 orphaned
    assert out.returncode == 1 and "quickread-pr-9-code-abc (PR 9)" in out.stdout
    assert "PR 8)" not in out.stdout and "PR 6)" not in out.stdout
