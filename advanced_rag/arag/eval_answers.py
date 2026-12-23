"""Answer evaluation on COVID-QA (expert answers), with three reference points:

  no_rag : the LLM alone, no documents            -> what RAG adds
  rag    : the full pipeline                      -> the system
  oracle : the LLM gets the correct passage only  -> the best this LLM can do

Two question sets from the held-out test articles:
  answerable   : normal questions
  unanswerable : other questions whose source article is hidden from search, so the right
                 behaviour is to refuse (a related article may still exist: the judge checks
                 whether an answer given anyway is really supported by its quotes)

Every result is appended to a JSONL resume file; rerunning skips finished items.
"""
import json
import random
import statistics
import time
from pathlib import Path

import pandas as pd

from arag import answer, chunking, data, metrics
from arag.config import REPORTS, SEED
from arag.judge import Judge

NO_RAG = """Answer the biomedical question briefly from your own knowledge.
If you do not know, set found to false and answer to ""."""
NO_RAG_SCHEMA = {"type": "object", "properties": {"found": {"type": "boolean"}, "answer": {"type": "string"}},
                 "required": ["found", "answer"]}


def sample(n_answerable: int, n_unanswerable: int, split: str = "test", skip: int = 0) -> pd.DataFrame:
    """Fixed random order; `skip` leaves out questions already used by an earlier run."""
    _, qs = data.load()
    q = qs[(qs.dataset == "covidqa") & (qs.split == split)].reset_index(drop=True)
    idx = list(range(len(q)))
    random.Random(SEED).shuffle(idx)
    idx = idx[skip:]
    a = q.iloc[idx[:n_answerable]].assign(set="answerable")
    u = q.iloc[idx[n_answerable:n_answerable + n_unanswerable]].assign(set="unanswerable")
    return pd.concat([a, u], ignore_index=True)


def _gold_parent(q, parents: pd.DataFrame) -> str:
    p = parents[(parents.doc_id == q.gold_doc_ids[0]) & (parents.start <= q.answer_start) & (parents.end >= q.answer_end)]
    return p.iloc[0].parent_id


def run_item(q, mode: str, graph, ptext: dict, parents: pd.DataFrame, repair: bool = False,
             relevance: bool = False) -> dict:
    t = time.time()
    if mode == "no_rag":
        d = answer.chat(NO_RAG, f"Question: {q.question}", NO_RAG_SCHEMA, max_tokens=200)
        found = bool(d.get("found")) and bool((d.get("answer") or "").strip())
        return dict(found=found, answer=(d.get("answer") or "").strip() if found else answer.REFUSAL,
                    quotes=[], why=[], seconds=round(time.time() - t, 2), llm_calls=1, retried=False, passages=[])
    if mode == "oracle":
        pid = _gold_parent(q, parents)
        passages = [{"n": 1, "parent_id": pid, "text": ptext[pid]}]
        d, probs, calls = answer.generate_checked(q.question, passages, repair, relevance)
        ok = not probs
        return dict(found=ok, answer=d.get("answer", "").strip() if ok else answer.REFUSAL,
                    quotes=[x["text"] for x in d.get("quotes", [])] if ok else [], why=probs,
                    seconds=round(time.time() - t, 2), llm_calls=calls, retried=calls > 1, passages=[pid])
    excl = list(q.gold_doc_ids) if q.set == "unanswerable" else None
    r = answer.ask(q.question, "covidqa", graph, exclude=excl)
    r["quotes"] = [x["text"] for x in r["quotes"]]
    return r


def evaluate(name: str, modes=("rag",), n_answerable: int = 150, n_unanswerable: int = 100,
             cfg=answer.DEFAULT_RETRIEVAL, use_judge: bool = True, split: str = "test",
             repair: bool = False, relevance: bool = False, skip: int = 0) -> dict:
    out = REPORTS / f"answers_{name}"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "results.jsonl"
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[(r["qid"], r["set"], r["mode"])] = r
    docs, _ = data.load()
    chunks, parents = chunking.load("parent")
    ptext = chunking.parent_text(parents, docs)
    pidx = parents.set_index("parent_id")
    graph = answer.build_graph(cfg, repair, relevance)
    judge = Judge() if use_judge else None
    items = sample(n_answerable, n_unanswerable, split, skip)
    with path.open("a", encoding="utf-8") as f:
        for mode in modes:
            for q in items.itertuples():
                if mode != "rag" and q.set == "unanswerable":
                    continue  # hiding a document only means something when there is a search
                key = (q.qid, q.set, mode)
                if key in done:
                    continue
                r = run_item(q, mode, graph, ptext, parents, repair, relevance)
                rec = dict(qid=q.qid, set=q.set, mode=mode, question=q.question, gold=q.answer, **r)
                if q.set == "answerable":
                    rec["evidence_in_context"] = metrics.evidence_hit(r["passages"], pidx, q) if r["passages"] else None
                    rec["answer_recall"] = metrics.answer_recall(r["answer"], q.answer) if r["found"] else 0.0
                if judge and r["found"]:
                    if q.set == "answerable":
                        rec["judge"] = judge.correctness(q.question, q.answer, r["answer"])
                    else:
                        rec["judge"] = judge.support(q.question, r["quotes"], r["answer"])
                done[key] = rec
                f.write(json.dumps(rec) + "\n")
                f.flush()
    summary = summarize(pd.DataFrame(done.values()))
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def summarize(df: pd.DataFrame) -> dict:
    s = {}
    verdict = df.apply(lambda r: (r.get("judge") or {}).get("verdict") if isinstance(r.get("judge"), dict) else None, axis=1)
    df = df.assign(verdict=verdict)
    for mode, g in df.groupby("mode"):
        a, u = g[g.set == "answerable"], g[g.set == "unanswerable"]
        m = {}
        if len(a):
            correct = (a.verdict == "correct").astype(float)
            m["answerable"] = {
                "n": len(a),
                "correct": round(correct.mean(), 3), "correct_ci": [round(x, 3) for x in metrics.bootstrap(correct)],
                "partial": round((a.verdict == "partial").mean(), 3),
                "wrong": round((a.verdict == "wrong").mean(), 3),
                "refused": round((~a.found).mean(), 3),
                "answer_recall_mean": round(a.answer_recall.mean(), 3),
                "median_seconds": round(statistics.median(a.seconds), 1),
                "retried": round(a.retried.mean(), 3),
            }
            if a.evidence_in_context.notna().any():
                ev = a.evidence_in_context.dropna()
                m["answerable"]["evidence_in_context"] = round(ev.mean(), 3)
                # of the questions whose answer WAS in the passages, how many were refused?
                m["answerable"]["refused_when_evidence_present"] = round((~a[a.evidence_in_context == 1].found).mean(), 3)
        if len(u):
            m["unanswerable"] = {
                "n": len(u), "refused": round((~u.found).mean(), 3),
                "answered_supported": round((u.verdict == "supported").mean(), 3),
                "answered_unsupported": round((u.verdict == "unsupported").mean(), 3),
            }
        s[mode] = m
    return s
