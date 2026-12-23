"""Hand-check of the AI judge.  make: write a sheet of 50 answers (the judge's grade is NOT shown, so it cannot
influence you).  score: compare your grades with the judge's."""
import json
import random
import sys

import pandas as pd

from arag.config import REPORTS

OUT = REPORTS / "judge_check"
if sys.argv[1] == "make":
    if (OUT / "sheet.csv").exists():
        sys.exit("sheet.csv already exists: delete it yourself first if you really want a new one")
    rows = [json.loads(x) for x in (REPORTS / "answers_v2" / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if r["mode"] == "rag" and r["found"]]
    rng, pick = random.Random(7), []
    for v, n in (("correct", 16), ("wrong", 14), ("partial", 5), ("supported", 9), ("unsupported", 6)):
        g = [r for r in rows if r["judge"]["verdict"] == v]
        pick += rng.sample(g, min(n, len(g)))
    rng.shuffle(pick)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"no": i, "allowed_grades": "correct / partial / wrong" if r["set"] == "answerable" else "supported / unsupported",
                   "your_grade": "", "question": r["question"],
                   "expert_answer": r["gold"] if r["set"] == "answerable" else "(source hidden: judge the answer by its quotes)",
                   "system_answer": r["answer"], "quotes": "\n".join(r["quotes"])} for i, r in enumerate(pick, 1)]
                 ).to_csv(OUT / "sheet.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([{"no": i, "qid": r["qid"], "judge": r["judge"]["verdict"]} for i, r in enumerate(pick, 1)]
                 ).to_csv(OUT / "key.csv", index=False)
    print(len(pick), "answers written to", OUT / "sheet.csv")
else:
    d = pd.read_csv(OUT / "sheet.csv", encoding="utf-8-sig").merge(pd.read_csv(OUT / "key.csv"), on="no")
    d["your_grade"] = d.your_grade.fillna("").str.strip().str.lower()
    d = d[d.your_grade != ""]
    print(f"{len(d)} graded, agreement {(d.your_grade == d.judge).mean():.0%}")
    print(pd.crosstab(d.judge, d.your_grade))
