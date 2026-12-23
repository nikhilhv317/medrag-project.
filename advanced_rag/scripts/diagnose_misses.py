"""Where does the evidence rank on the COVID-QA VALIDATION questions? (default retrieval)"""
import collections

from arag import chunking, data
from arag.answer import DEFAULT_RETRIEVAL as cfg
from arag.retrieve import Retriever, to_parents

docs, qs = data.load()
chunks, parents = chunking.load(cfg.strategy)
q = qs[(qs.dataset == "covidqa") & (qs.split == "val")].reset_index(drop=True)
rows, _ = Retriever(cfg, chunks).search_batch(q.question.tolist(), "covidqa")
doc_of, pi = dict(zip(parents.parent_id, parents.doc_id)), parents.set_index("parent_id")
c = collections.Counter()
for r, x in zip(rows, q.itertuples()):
    pids = to_parents(r, chunks, 60)
    g = {p for p in pi.index[(pi.doc_id == x.gold_doc_ids[0]) & (pi.start <= x.answer_start) & (pi.end >= x.answer_end)]}
    rank = next((i + 1 for i, p in enumerate(pids) if p in g), 0)
    c["1-3" if 0 < rank <= 3 else "4-5" if 0 < rank <= 5 else "6-10" if 0 < rank <= 10 else "11+" if rank else "not found"] += 1
    if not 0 < rank <= 5:
        c["miss: right article in top 5" if x.gold_doc_ids[0] in {doc_of[p] for p in pids[:5]} else "miss: wrong articles"] += 1
print(len(q), dict(c))
print(chunks.groupby("dataset").size().to_dict(), parents.groupby("dataset").size().to_dict())
