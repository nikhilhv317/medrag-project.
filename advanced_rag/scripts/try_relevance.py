"""Offline trial of the relevance check on saved VALIDATION answers, scored against the judge's verdicts.
Validation only: never point this at a test run."""
import json
import sys
import time

from arag import answer
from arag.config import REPORTS

SCHEMA = {"type": "object", "properties": {"asks_for": {"type": "string"}, "answers_it": {"type": "boolean"}},
          "required": ["asks_for", "answers_it"]}
PROMPTS = {
    "strict": """You check an answer before it is shown to a doctor. You get a question, quotes, and an answer.
First write in "asks_for", in a few words, exactly what the question asks for.
Then set "answers_it" to true only if the quotes themselves state that exact thing and the answer gives it.
Set it to false if the quotes are about a related but different topic, a different property, or only partly on the subject.""",
    "plain": """You get a question, quotes from documents, and an answer.
First write in "asks_for", in a few words, what the question asks for.
Then set "answers_it": true if the answer gives that and the quotes support it; false if the answer is about something else.""",
}
items = {}
for run in ("val_repair2", "val_repair3"):
    for line in (REPORTS / f"answers_{run}" / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["mode"] == "rag" and r["found"]:
            items[(r["qid"], r["set"], r["answer"])] = r
rows = list(items.values())
for name in sys.argv[1:] or PROMPTS:
    t, tally = time.time(), {}
    for r in rows:
        user = f"Question: {r['question']}\nQuotes:\n" + "\n".join(f"- {q}" for q in r["quotes"]) + f"\nAnswer: {r['answer']}"
        ok = answer.chat(PROMPTS[name], user, SCHEMA, max_tokens=120).get("answers_it") is True
        k = (r["set"], r["judge"]["verdict"])
        a, b = tally.get(k, (0, 0))
        tally[k] = (a + ok, b + 1)
    print(name, f"{(time.time() - t) / len(rows):.2f}s each", {f"{k[0]}/{k[1]}": f"kept {a}/{b}" for k, (a, b) in sorted(tally.items())}, flush=True)
