"""Draft golden ranking cases from the owner's real ratings (specs/007-digest-feedback, research R6).

Usage: python evals/feedback.py [--out build/feedback-drafts.jsonl]   (needs AWS read access to the quickread table)

Drafts are written outside evals/golden/: review them, rewrite as synthetic where needed, and append the ones you
want to evals/golden/ranking.jsonl (the golden set stays synthetic and reviewed, constitution VI).
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from evals import golden  # noqa: E402
from quickread import digest as dg  # noqa: E402
from quickread.topics import table  # noqa: E402

LABEL = {"up": "interested", "down": "neutral"}  # 👎 = not useful today, not "matches a non-interest"


def ratings():
    items, start = [], None
    while True:
        kw = {"ExclusiveStartKey": start} if start else {}
        resp = table().query(KeyConditionExpression="pk = :p", ExpressionAttributeValues={":p": "FEEDBACK"}, **kw)
        items += resp["Items"]
        start = resp.get("LastEvaluatedKey")
        if not start:
            return items


def drafts(rated):
    """One ranking case per rating (data-model.md Draft golden case), ids after the highest existing rank-NNN."""
    last = max(int(m[1]) for c in golden.load("ranking") if (m := re.fullmatch(r"rank-(\d+)", c["id"])))
    digests, out = {}, []
    for n, r in enumerate(rated, last + 1):
        day, item = r["day"], int(r["item"])
        digests.setdefault(day, dg.get(day))
        story = digests[day]["items"][item]
        out.append(
            {
                "id": f"rank-{n:03d}",
                "url": f"https://eval.example/feedback/{day}-{item}",
                "title": r["title"],
                "source": "eval",
                "published": f"{day}T06:00:00+00:00",
                "excerpt": story["summary"][:1000],
                "label": LABEL[r["rating"]],
                "lang": "en",
            }
        )
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="build/feedback-drafts.jsonl")
    args = ap.parse_args(argv)
    os.environ.setdefault("TABLE_NAME", "quickread")
    os.environ.setdefault("AWS_DEFAULT_REGION", "eu-central-1")
    cases = drafts(ratings())
    if not cases:
        print("no ratings yet: nothing written")
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases))
    print(f"{len(cases)} draft case(s) in {out}: review, then append the ones you want to evals/golden/ranking.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
