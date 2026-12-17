"""Draft golden ranking cases from consenting readers' aggregate ratings (specs/007-digest-feedback, research R6).

Usage: python evals/feedback.py [--out build/feedback-drafts.jsonl]   (needs AWS read access to the quickread table)

Review drafts outside evals/golden/. Rewrite approved cases as synthetic data before adding them to the golden set.
"""

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from evals import golden  # noqa: E402
from quickread import accounts, feedback  # noqa: E402

LABEL = {"up": "interested", "down": "neutral"}  # 👎 = not useful today, not "matches a non-interest"


def drafts(rated):
    """Only public article text with at least three matching, independent votes."""
    last = max(int(c["id"][5:]) for c in golden.load("ranking"))
    votes = defaultdict(list)
    for row in rated:
        votes[row["url"]].append(row)
    out = []
    for group in votes.values():
        up = sum(r["rating"] == "up" for r in group)
        if max(up, len(group) - up) < 3 or 2 * up == len(group):
            continue
        r = group[0]
        n = last + len(out) + 1
        out.append(
            {
                "id": f"rank-{n:03d}",
                "url": f"https://eval.example/feedback/{n}",
                "title": r["title"],
                "source": "eval",
                "published": None,
                "excerpt": r["excerpt"][:1000],
                "label": LABEL["up" if 2 * up > len(group) else "down"],
                "lang": r["lang"],
            }
        )
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="build/feedback-drafts.jsonl")
    args = ap.parse_args(argv)
    os.environ.setdefault("TABLE_NAME", "quickread")
    os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
    if not accounts.online():
        raise SystemExit("The reader store is closed.")
    cases = drafts(feedback.samples())
    if not cases:
        print("no ratings with sufficient agreement")
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases))
    print(f"{len(cases)} draft case(s) in {out}: review and rewrite as synthetic cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
