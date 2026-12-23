"""Qdrant collections: one per (chunking strategy, embedding model).

Each point is one child chunk: a named dense vector, an optional named sparse vector (BGE-M3),
and a small payload (chunk_id, doc_id, dataset). Chunk text stays in the parquet files, so the
point id is simply the row number in the chunk table. `dataset` has a keyword index so the
filter is applied inside the HNSW search, not afterwards.
"""
import hashlib
import json

import numpy as np
import pandas as pd
from qdrant_client import QdrantClient, models

from arag.config import DATA, QDRANT_URL
from arag.embed import Embedder, Encoded

UPSERT_BATCH = 512


def client() -> QdrantClient:
    return QdrantClient(url=QDRANT_URL, timeout=120)


def collection_name(strategy: str, embedder: str) -> str:
    return f"{strategy}__{embedder}"


def _shipped(chunks: pd.DataFrame, strategy: str, embedder: str) -> Encoded | None:
    """Ready-made vectors from data/vectors (float16), only if they were made from exactly these chunks."""
    folder = DATA / "vectors"
    if not (folder / "manifest.json").exists():
        return None
    m = json.loads((folder / "manifest.json").read_text())
    same = hashlib.sha256("\n".join(chunks["search_text"]).encode()).hexdigest() == m["search_text_sha256"]
    if (strategy, embedder, len(chunks)) != (m["strategy"], m["embedder"], m["chunks"]) or not same:
        return None
    dense, sparse = [], []
    for k in range(m["parts"]):
        z = np.load(folder / f"{embedder}_{k}.npz")
        ptr, idx, val = z["ptr"], z["idx"], z["val"]
        dense.append(z["dense"])
        sparse += [dict(zip(idx[a:b].tolist(), val[a:b].tolist())) for a, b in zip(ptr, ptr[1:])]
    return Encoded(np.concatenate(dense), sparse)


def ensure(chunks: pd.DataFrame, strategy: str, emb: Embedder, rebuild: bool = False) -> str:
    """Create and fill the collection unless an identical one (same point count) exists."""
    c, name = client(), collection_name(strategy, emb.name)
    if c.collection_exists(name):
        if not rebuild and c.count(name, exact=True).count == len(chunks):
            return name
        c.delete_collection(name)
    c.create_collection(
        name,
        vectors_config={"dense": models.VectorParams(size=emb.dim, distance=models.Distance.COSINE)},
        sparse_vectors_config={"sparse": models.SparseVectorParams()} if emb.has_sparse else None,
        hnsw_config=models.HnswConfigDiff(m=16, ef_construct=128),
    )
    c.create_payload_index(name, "dataset", models.PayloadSchemaType.KEYWORD)
    texts = chunks["search_text"].tolist()
    ready = _shipped(chunks, strategy, emb.name)
    for b in range(0, len(texts), 8192):  # encode in slices to bound memory
        enc = (Encoded(ready.dense[b:b + 8192], ready.sparse[b:b + 8192]) if ready
               else emb.encode_docs(texts[b:b + 8192]))
        points = []
        for j, row in enumerate(chunks.iloc[b:b + 8192].itertuples()):
            vec = {"dense": enc.dense[j].tolist()}
            if enc.sparse is not None:
                sp = enc.sparse[j]
                vec["sparse"] = models.SparseVector(indices=list(sp), values=list(sp.values()))
            points.append(models.PointStruct(id=b + j, vector=vec,
                                             payload={"chunk_id": row.chunk_id, "doc_id": row.doc_id, "dataset": row.dataset}))
        for k in range(0, len(points), UPSERT_BATCH):
            c.upsert(name, points[k:k + UPSERT_BATCH], wait=k + UPSERT_BATCH >= len(points))
    c.update_collection(name, optimizer_config=models.OptimizersConfigDiff())  # nudge the optimiser
    return name


def _filter(dataset: str | None, exclude: set[str] | None = None):
    must = [models.FieldCondition(key="dataset", match=models.MatchValue(value=dataset))] if dataset else []
    must_not = [models.FieldCondition(key="doc_id", match=models.MatchAny(any=sorted(exclude)))] if exclude else []
    return models.Filter(must=must, must_not=must_not) if must or must_not else None


def search_batch(name: str, dense: np.ndarray | None, sparse: list[dict] | None, dataset: str | None,
                 limit: int, ef: int = 128, exclude: list[set[str]] | None = None) -> dict[str, list[list[tuple[int, float]]]]:
    """Run dense and/or sparse searches for many queries; returns {"dense": [[(point, score)]], "sparse": ...}.
    `exclude[i]` hides those documents from query i (used to build unanswerable questions)."""
    c, out = client(), {}
    n = len(dense) if dense is not None else len(sparse)
    flts = [_filter(dataset, exclude[i] if exclude else None) for i in range(n)]
    params = models.SearchParams(hnsw_ef=ef)
    if dense is not None:
        reqs = [models.QueryRequest(query=v.tolist(), using="dense", filter=f, limit=limit, params=params)
                for v, f in zip(dense, flts)]
        out["dense"] = _run(c, name, reqs)
    if sparse is not None:
        reqs = [models.QueryRequest(query=models.SparseVector(indices=list(s), values=list(s.values())),
                                    using="sparse", filter=f, limit=limit) for s, f in zip(sparse, flts)]
        out["sparse"] = _run(c, name, reqs)
    return out


def _run(c: QdrantClient, name: str, reqs) -> list[list[tuple[int, float]]]:
    res = []
    for b in range(0, len(reqs), 64):
        for r in c.query_batch_points(name, reqs[b:b + 64]):
            res.append([(int(p.id), float(p.score)) for p in r.points])
    return res
