"""Retrieval comparison: every configuration on the same questions, one change at a time.

Scored per dataset (never averaged across datasets): nDCG@10, Recall@10 and MRR@10 on documents;
for COVID-QA also Evidence@5 = the expert's answer is fully inside the 5 passages the LLM would read.
"""
import json
import time
from datetime import datetime

import pandas as pd

from arag import chunking, data, metrics
from arag.config import REPORTS
from arag.retrieve import Config, Retriever, to_parents

PRESETS = {
    "r0": Config("recursive", "bge-small", label="recursive 200 + bge-small dense (baseline)"),
    "r1": Config("recursive", "bge-small", dense=0, bm25=1, label="recursive 200 + BM25 only"),
    "r2": Config("recursive", "bge-small", bm25=1, label="recursive 200 + bge-small + BM25"),
    "p2": Config("parent", "bge-small", bm25=1, label="parent-child + bge-small + BM25"),
    "p3": Config("parent", "bge-m3", label="parent-child + BGE-M3 dense"),
    "p4": Config("parent", "bge-m3", sparse=1, label="parent-child + BGE-M3 dense + sparse"),
    "p5": Config("parent", "bge-m3", sparse=1, bm25=1, label="parent-child + BGE-M3 dense + sparse + BM25"),
    "p6": Config("parent", "qwen3-emb", bm25=1, label="parent-child + Qwen3-Embedding + BM25"),
    "p7": Config("parent", "bge-m3", sparse=1, bm25=1, rerank=True,
                 label="parent-child + BGE-M3 dense + sparse + BM25 + MedCPT rerank"),
    # COVID-QA only
    "c5": Config("context", "bge-m3", sparse=1, bm25=1, label="p5 + LLM-written chunk descriptions"),
    "c7": Config("context", "bge-m3", sparse=1, bm25=1, rerank=True, label="p7 + LLM-written chunk descriptions"),
}


def run(cfg: Config, split: str = "test", datasets=("covidqa", "nfcorpus", "bioasq")) -> tuple[dict, pd.DataFrame]:
    docs, qs = data.load()
    chunks, parents = chunking.load(cfg.strategy)
    retr = Retriever(cfg, chunks)
    doc_ids = chunks["doc_id"].to_numpy()
    pidx = parents.set_index("parent_id")
    rows, summary = [], {"config": cfg.describe(), "split": split}
    for ds in datasets:
        q = qs[(qs["dataset"] == ds) & (qs["split"] == split)]
        if q.empty:
            continue
        ranked, sec = retr.search_batch(q["question"].tolist(), ds)
        for qr, r in zip(q.itertuples(), ranked):
            docs_ranked = metrics.doc_ranking(r, doc_ids)
            gold = set(qr.gold_doc_ids)
            row = dict(config=cfg.describe(), dataset=ds, qid=qr.qid,
                       ndcg10=metrics.ndcg(docs_ranked, metrics.gains_of(qr)),
                       recall10=metrics.recall(docs_ranked, gold), mrr10=metrics.mrr(docs_ranked, gold))
            if ds == "covidqa":
                row["evidence5"] = metrics.evidence_hit(to_parents(r, chunks, 5), pidx, qr)
            rows.append(row)
        df = pd.DataFrame([x for x in rows if x["dataset"] == ds])
        s = {m: round(df[m].mean(), 4) for m in ("ndcg10", "recall10", "mrr10", "evidence5") if m in df}
        lo, hi = metrics.bootstrap(df["ndcg10"])
        s |= {"ndcg10_ci": [round(lo, 3), round(hi, 3)], "n": len(df), "ms_per_query": round(sec * 1000, 1)}
        if "evidence5" in df:
            lo, hi = metrics.bootstrap(df["evidence5"])
            s["evidence5_ci"] = [round(lo, 3), round(hi, 3)]
        summary[ds] = s
    return summary, pd.DataFrame(rows)


def compare(keys: list[str], split: str = "test") -> str:
    out = REPORTS / f"retrieval_{split}_{datetime.now():%Y%m%d_%H%M}"
    out.mkdir(parents=True, exist_ok=True)
    sums, frames = [], []
    for k in keys:
        t = time.time()
        s, df = run(PRESETS[k], split, ("covidqa",)) if PRESETS[k].strategy == "context" else run(PRESETS[k], split)
        s["key"], s["wall_s"] = k, round(time.time() - t)
        sums.append(s)
        frames.append(df.assign(key=k))
        print(json.dumps(s), flush=True)
        (out / "summary.json").write_text(json.dumps(sums, indent=1))
        pd.concat(frames).to_csv(out / "per_question.csv", index=False)
    lines = [f"# Retrieval comparison ({split} split)", "",
             "| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |",
             "|---|---|---|---|---|---|---|---|"]
    for s in sums:
        c, n, b = s.get("covidqa", {}), s.get("nfcorpus", {}), s.get("bioasq", {})
        lines.append(f"| {s['key']} | {s['config']} | {c.get('evidence5', '')} {c.get('evidence5_ci', '')} | "
                     f"{c.get('ndcg10', '')} | {n.get('ndcg10', '')} {n.get('ndcg10_ci', '')} | "
                     f"{b.get('ndcg10', '')} {b.get('ndcg10_ci', '')} | {b.get('recall10', '')} | {c.get('ms_per_query', '')} |")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    return str(out)
