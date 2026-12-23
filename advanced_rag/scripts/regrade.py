"""Grade the shown answers to unanswerable questions again, for several runs in one session, three times each:
is a difference between runs real, or did the judge just decide differently that day?
    python scripts/regrade.py RUN [RUN ...]"""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from arag.config import REPORTS
from arag.judge import Judge

judge, jobs = Judge(), []
for run in sys.argv[1:]:
    for line in (REPORTS / f"answers_{run}" / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["set"] == "unanswerable" and r["mode"] == "rag" and r["found"]:
            jobs.append((run, r))


def grade(job):
    run, r = job
    quotes = [q if isinstance(q, str) else q["text"] for q in r["quotes"]]
    votes = [judge.support(r["question"], quotes, r["answer"])["verdict"] for _ in range(3)]
    old = r["judge"] if isinstance(r["judge"], str) else r["judge"]["verdict"]
    return dict(run=run, qid=r["qid"], old=old, votes=votes, new=Counter(votes).most_common(1)[0][0])


with ThreadPoolExecutor(3) as ex:
    out = list(ex.map(grade, jobs))
for run in sys.argv[1:]:
    rs = [o for o in out if o["run"] == run]
    print(run, "shown", len(rs), "| old", dict(Counter(o["old"] for o in rs)), "| new", dict(Counter(o["new"] for o in rs)),
          "| not unanimous", sum(len(set(o["votes"])) > 1 for o in rs))
(REPORTS / "judge_check").mkdir(exist_ok=True)
(REPORTS / "judge_check" / "regrade.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
