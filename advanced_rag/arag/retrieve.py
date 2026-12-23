"""Hybrid retrieval: dense (Qdrant HNSW) + sparse (BGE-M3 weights in Qdrant) + BM25 (bm25s),
fused with weighted reciprocal rank fusion, then an optional MedCPT cross-encoder rerank,
then expansion from children to unique parents (what the LLM reads).
"""
import time
from dataclasses import dataclass, field
from functools import lru_cache

import bm25s
import numpy as np
import pandas as pd
import Stemmer
import torch

from arag import embed, store
from arag.config import RERANK_MODEL


@dataclass(frozen=True)
class Config:
    strategy: str = "parent"          # chunking: recursive | parent
    embedder: str = "bge-m3"
    dense: float = 1.0                # RRF weights; 0 switches a list off
    sparse: float = 0.0               # BGE-M3 learned sparse
    bm25: float = 0.0
    rrf_k: int = 60
    candidates: int = 60              # per list
    rerank: bool = False
    pool: int = 30                    # how many fused results the reranker re-reads
    label: str = field(default="")

    def describe(self) -> str:
        if self.label:
            return self.label
        parts = [f"{self.strategy}", self.embedder if self.dense or self.sparse else "",
                 *(f"{n}x{w:g}" for n, w in (("dense", self.dense), ("sparse", self.sparse), ("bm25", self.bm25)) if w)]
        return " + ".join(p for p in parts if p) + (" + MedCPT rerank" if self.rerank else "")


def rrf(lists: list[tuple[float, list[int]]], k: int) -> list[tuple[int, float]]:
    """Weighted RRF: score(d) = sum over lists of w / (k + rank)."""
    score: dict[int, float] = {}
    for w, ranked in lists:
        for r, i in enumerate(ranked, 1):
            score[i] = score.get(i, 0.0) + w / (k + r)
    return sorted(score.items(), key=lambda x: -x[1])


@lru_cache(maxsize=8)
def _bm25(strategy: str, dataset: str, rows: tuple[int, ...], texts: tuple[str, ...]):
    stemmer = Stemmer.Stemmer("english")
    r = bm25s.BM25()
    r.index(bm25s.tokenize(list(texts), stopwords="en", stemmer=stemmer, show_progress=False), show_progress=False)
    return r, np.array(rows), stemmer


@lru_cache(maxsize=1)
def reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANK_MODEL, max_length=512, device=embed.DEVICE,
                        model_kwargs={"torch_dtype": embed.DTYPE})


class Retriever:
    def __init__(self, cfg: Config, chunks: pd.DataFrame):
        self.cfg, self.chunks = cfg, chunks
        self.collection = None
        if cfg.dense or cfg.sparse:
            self.emb = embed.get(cfg.embedder)
            if cfg.sparse and not self.emb.has_sparse:
                raise ValueError(f"{cfg.embedder} has no sparse vectors")
            self.collection = store.ensure(chunks, cfg.strategy, self.emb)

    def search_batch(self, questions: list[str], dataset: str,
                     exclude: list[set[str]] | None = None) -> tuple[list[list[int]], float]:
        """Ranked chunk rows per question (best first) and the mean seconds per question.
        `dataset="all"` searches every collection. `exclude[i]`: documents hidden from question i."""
        cfg, t0 = self.cfg, time.time()
        only = None if dataset == "all" else dataset
        lists: list[list[tuple[float, list[int]]]] = [[] for _ in questions]
        if self.collection:
            q = self.emb.encode_queries(questions)
            res = store.search_batch(self.collection, q.dense if cfg.dense else None,
                                     q.sparse if cfg.sparse else None, only, cfg.candidates, exclude=exclude)
            for kind, w in (("dense", cfg.dense), ("sparse", cfg.sparse)):
                for i, hits in enumerate(res.get(kind, [])):
                    lists[i].append((w, [p for p, _ in hits]))
        if cfg.bm25:
            part = self.chunks[self.chunks["dataset"] == only] if only else self.chunks
            r, rows, stemmer = _bm25(cfg.strategy, dataset, tuple(part.index), tuple(part["search_text"]))
            qt = bm25s.tokenize(questions, stopwords="en", stemmer=stemmer, show_progress=False)
            extra = 200 if exclude else 0  # fetch more, then drop hidden documents
            idx, _ = r.retrieve(qt, k=min(cfg.candidates + extra, len(rows)), show_progress=False)
            doc_of = self.chunks["doc_id"].to_numpy()
            for i in range(len(questions)):
                hits = rows[idx[i]].tolist()
                if exclude and exclude[i]:
                    hits = [h for h in hits if doc_of[h] not in exclude[i]]
                lists[i].append((cfg.bm25, hits[:cfg.candidates]))
        ranked = [[i for i, _ in rrf(l, cfg.rrf_k)] for l in lists]
        if cfg.rerank:
            ranked = self._rerank(questions, ranked)
        return ranked, (time.time() - t0) / max(len(questions), 1)

    def _rerank(self, questions: list[str], ranked: list[list[int]]) -> list[list[int]]:
        ce, text = reranker(), self.chunks["search_text"].to_numpy()
        pairs, spans = [], []
        for q, r in zip(questions, ranked):
            head = r[:self.cfg.pool]
            spans.append((len(pairs), head, r[self.cfg.pool:]))
            pairs += [(q, text[i]) for i in head]
        scores = ce.predict(pairs, batch_size=64, show_progress_bar=False) if pairs else []
        out = []
        for start, head, tail in spans:
            s = scores[start:start + len(head)]
            out.append([head[j] for j in np.argsort(-np.asarray(s))] + tail)
        return out


def to_parents(rows: list[int], chunks: pd.DataFrame, k: int) -> list[str]:
    """Unique parents in rank order: three hits in one section send that section once."""
    seen: dict[str, None] = {}
    pid = chunks["parent_id"].to_numpy()
    for i in rows:
        seen.setdefault(pid[i], None)
        if len(seen) == k:
            break
    return list(seen)
