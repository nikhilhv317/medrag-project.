"""Retrieval and answer metrics, with bootstrap confidence intervals."""
import json
import math
import re
import string
from collections import Counter

import numpy as np
import pandas as pd


def doc_ranking(rows: list[int], doc_ids: np.ndarray) -> list[str]:
    seen: dict[str, None] = {}
    for i in rows:
        seen.setdefault(doc_ids[i], None)
    return list(seen)


def ndcg(ranked: list[str], gains: dict[str, float], k: int = 10) -> float:
    dcg = sum(gains.get(d, 0.0) / math.log2(r + 2) for r, d in enumerate(ranked[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(r + 2) for r, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def recall(ranked: list[str], gold: set[str], k: int = 10) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


def mrr(ranked: list[str], gold: set[str], k: int = 10) -> float:
    return next((1 / (r + 1) for r, d in enumerate(ranked[:k]) if d in gold), 0.0)


def gains_of(q) -> dict[str, float]:
    g = getattr(q, "gold_grades", None)
    if isinstance(g, str) and g:
        return json.loads(g)
    return {d: 1.0 for d in q.gold_doc_ids}


def evidence_hit(parent_ids: list[str], parents: pd.DataFrame, q) -> float:
    """COVID-QA: is the expert's answer span fully inside one of the passages the LLM will read?"""
    p = parents.loc[[x for x in parent_ids if x in parents.index]]
    p = p[p["doc_id"] == q.gold_doc_ids[0]]
    return float(((p["start"] <= q.answer_start) & (p["end"] >= q.answer_end)).any())


def bootstrap(values, n: int = 1000, seed: int = 7) -> tuple[float, float]:
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = v[rng.integers(0, len(v), (n, len(v)))].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


# ---------- answers (SQuAD-style normalisation) ----------

def normalize_answer(s: str) -> str:
    s = s.lower()
    s = "".join(ch for ch in s if ch not in set(string.punctuation))
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    return " ".join(s.split())


def exact_match(pred: str, gold: str) -> float:
    return float(normalize_answer(pred) == normalize_answer(gold))


def f1(pred: str, gold: str) -> float:
    p, g = normalize_answer(pred).split(), normalize_answer(gold).split()
    common = sum((Counter(p) & Counter(g)).values())
    if not p or not g or common == 0:
        return float(p == g)
    prec, rec = common / len(p), common / len(g)
    return 2 * prec * rec / (prec + rec)


def answer_recall(pred: str, gold: str) -> float:
    """Share of the gold answer's words present in the prediction (expert spans are often long)."""
    p, g = Counter(normalize_answer(pred).split()), Counter(normalize_answer(gold).split())
    return sum((p & g).values()) / max(sum(g.values()), 1)
