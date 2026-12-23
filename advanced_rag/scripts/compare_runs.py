"""Compare answer runs on the same questions: python scripts/compare_runs.py BASE OTHER [OTHER ...]"""
import collections
import json
import sys
from math import comb

from arag.config import REPORTS


def load(n):
    return [json.loads(x) for x in (REPORTS / f"answers_{n}" / "results.jsonl").read_text(encoding="utf-8").splitlines()]


def verdict(r):
    return (r.get("judge") or {}).get("verdict") if r["found"] else "refused"


def sign(a, b):  # two-sided exact sign test
    n = a + b
    return min(1.0, 2 * sum(comb(n, k) for k in range(min(a, b) + 1)) / 2 ** n) if n else 1.0


base = None
for name in sys.argv[1:]:
    rows = load(name)
    print("\n#", name)
    for m, s in sorted({(r["mode"], r["set"]) for r in rows}):
        g = [r for r in rows if (r["mode"], r["set"]) == (m, s)]
        sec = sorted(r["seconds"] for r in g)
        ev = sum(bool(r.get("evidence_in_context")) for r in g)
        print(f"{m}/{s} n={len(g)}", dict(collections.Counter(map(verdict, g))), f"evidence={ev} median={sec[len(sec)//2]}s")
    cur = {(r["qid"], r["set"]): verdict(r) for r in rows if r["mode"] == "rag"}
    if base is None:
        base = cur
        continue
    for s, v in (("answerable", "correct"), ("answerable", "wrong"), ("unanswerable", "unsupported")):
        ks = [k for k in cur if k[1] == s and k in base]
        up, down = sum(cur[k] == v != base[k] for k in ks), sum(base[k] == v != cur[k] for k in ks)
        print(f"  vs base, {v}: +{up} -{down} p={sign(up, down):.3f}")
