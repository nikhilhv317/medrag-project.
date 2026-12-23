"""Chunking strategies, all built on LlamaIndex's SentenceSplitter (token-counted, sentence-aware).

recursive : one level, ~200-token chunks with 30-token overlap. The LLM sees the chunk itself (baseline).
parent    : parents of up to ~1024 tokens cut at paragraph breaks; inside each parent, ~200-token children.
            Children are searched, their parent goes to the LLM.

Every chunk stores character offsets into the cleaned document text, and `text == doc[start:end]` is
asserted, so a quote can always be traced back to its exact place in the source. `search_text` is what
gets embedded (title label + child, optionally with LLM-written context); `text` is the evidence.
"""
import pandas as pd
from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter

from arag.config import CHUNKS

CHILD = dict(chunk_size=200, chunk_overlap=30)
PARENT = dict(chunk_size=1024, chunk_overlap=0, paragraph_separator="\n\n")


def _split(splitter: SentenceSplitter, text: str, base: int = 0) -> list[tuple[int, int]]:
    spans = []
    for n in splitter.get_nodes_from_documents([Document(text=text)]):
        s, e = n.start_char_idx, n.end_char_idx
        if s is None or text[s:e] != n.text:  # never guess an offset
            raise ValueError("chunk offset could not be traced back to the source")
        spans.append((base + s, base + e))
    return spans


def _label(title: str) -> str:
    return f"{title}\n" if title else ""


def build(docs: pd.DataFrame, strategy: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (chunks, parents). For `recursive`, every chunk is its own parent."""
    child_sp = SentenceSplitter(**CHILD)
    parent_sp = SentenceSplitter(**PARENT)
    chunks, parents = [], []
    for d in docs.itertuples():
        if strategy == "recursive":
            groups = [(s, e, [(s, e)]) for s, e in _split(child_sp, d.text)]
        elif strategy == "parent":
            groups = [(ps, pe, _split(child_sp, d.text[ps:pe], ps)) for ps, pe in _split(parent_sp, d.text)]
        else:
            raise ValueError(strategy)
        for p_i, (ps, pe, kids) in enumerate(groups):
            pid = f"{d.doc_id}#p{p_i}"
            parents.append(dict(parent_id=pid, doc_id=d.doc_id, dataset=d.dataset, start=ps, end=pe))
            for c_i, (s, e) in enumerate(kids):
                text = d.text[s:e]
                chunks.append(dict(chunk_id=f"{pid}c{c_i}", parent_id=pid, doc_id=d.doc_id, dataset=d.dataset,
                                   start=s, end=e, text=text, search_text=_label(d.title) + text))
    return pd.DataFrame(chunks), pd.DataFrame(parents)


def save(chunks: pd.DataFrame, parents: pd.DataFrame, strategy: str) -> None:
    CHUNKS.mkdir(parents=True, exist_ok=True)
    chunks.to_parquet(CHUNKS / f"{strategy}_chunks.parquet", index=False)
    parents.to_parquet(CHUNKS / f"{strategy}_parents.parquet", index=False)


def load(strategy: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """`context` = the parent strategy with an LLM-written description added to the search text (COVID-QA only)."""
    if strategy == "context":
        from arag import context
        chunks, parents = load("parent")
        return context.apply(chunks, context.load()), parents
    return (pd.read_parquet(CHUNKS / f"{strategy}_chunks.parquet"),
            pd.read_parquet(CHUNKS / f"{strategy}_parents.parquet"))


def parent_text(parents: pd.DataFrame, docs: pd.DataFrame) -> dict[str, str]:
    text = dict(zip(docs["doc_id"], docs["text"]))
    return {p.parent_id: text[p.doc_id][p.start:p.end] for p in parents.itertuples()}
