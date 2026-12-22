"""Load the three datasets into one layout, clean the text, drop near-duplicates, validate, split.

docs:       doc_id, dataset, title, text, license, url
questions:  qid, dataset, split, question, answer, gold_doc_ids, answer_start, answer_end
            (answer_start/end are character offsets into the *cleaned* text of the single gold doc;
            only COVID-QA has them, the others are scored on documents)

Every rule counts what it changed; the counts go to data/clean/cleaning_report.json.
"""
import ast
import json
import random
import re
import unicodedata
from collections import Counter

import ftfy
import pandas as pd
from datasketch import MinHash, MinHashLSH

from arag.config import CLEAN, RAW, SEED

try:  # pandera >= 0.24 moved the pandas API
    import pandera.pandas as pa
except ImportError:  # pragma: no cover
    import pandera as pa

INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")
ODD_SPACE = re.compile("[\u00a0\u2000-\u200a\u202f\u205f\u3000\t]")
MANY_SPACES = re.compile(r" {2,}")
MANY_BREAKS = re.compile(r"\n{3,}")


def clean_text(s: str) -> str:
    """Fix mojibake, remove invisible characters, normalise spaces; keep paragraph breaks."""
    s = ftfy.fix_text(s or "", normalization="NFC")
    s = INVISIBLE.sub("", s)
    s = ODD_SPACE.sub(" ", s)
    s = "\n".join(MANY_SPACES.sub(" ", line).strip() for line in s.replace("\r\n", "\n").split("\n"))
    return MANY_BREAKS.sub("\n\n", s).strip()


def _find_span(text: str, answer: str, hint: float) -> tuple[int, int] | None:
    """Locate the cleaned answer in the cleaned text; with several matches take the one nearest `hint` (0-1)."""
    if not answer:
        return None
    starts = [m.start() for m in re.finditer(re.escape(answer), text)]
    if not starts:
        return None
    best = min(starts, key=lambda s: abs(s - hint * len(text)))
    return best, best + len(answer)


# ---------- loaders ----------

def load_covidqa(report: Counter) -> tuple[pd.DataFrame, pd.DataFrame]:
    data = json.load(open(RAW / "covid_qa.json", encoding="utf-8"))["data"]
    docs, qs = [], []
    for i, art in enumerate(data):
        ctx = art["paragraphs"][0]["context"]
        lines = ctx.split("\n")
        title = lines[0].strip()
        lic = re.search(r"^License:\s*(\S*)", ctx, re.M)
        url = re.search(r"^(https?://\S+)", ctx, re.M)
        body_at = re.search(r"^(Abstract|Text):", ctx, re.M)
        body = ctx[body_at.start():] if body_at else ctx
        body = re.sub(r"^Abstract: nan\s*$", "", body, flags=re.M)
        text = clean_text(body)
        if text != body.strip():
            report["covidqa: texts changed by cleaning"] += 1
        doc_id = f"covid-{i:03d}"
        docs.append(dict(doc_id=doc_id, dataset="covidqa", title=clean_text(title), text=text,
                         license=(lic.group(1) if lic else "") or "unknown", url=url.group(1) if url else ""))
        for q in art["paragraphs"][0]["qas"]:
            a = q["answers"][0]
            span = _find_span(text, clean_text(a["text"]), a["answer_start"] / max(len(ctx), 1))
            if span is None:
                report["covidqa: questions dropped, answer not in cleaned body"] += 1
                continue
            qs.append(dict(qid=f"cq-{q['id']}", dataset="covidqa", question=clean_text(q["question"]),
                           answer=text[span[0]:span[1]], gold_doc_ids=[doc_id],
                           answer_start=span[0], answer_end=span[1]))
    return pd.DataFrame(docs), pd.DataFrame(qs)


def load_nfcorpus(report: Counter) -> tuple[pd.DataFrame, pd.DataFrame]:
    c = pd.read_parquet(RAW / "nfcorpus_corpus.parquet")
    docs = pd.DataFrame(dict(doc_id=c["_id"], dataset="nfcorpus", title=c["title"].map(clean_text),
                             text=c["text"].map(clean_text), license="CC BY-SA 4.0 (BEIR NFCorpus)", url=""))
    q = pd.read_parquet(RAW / "nfcorpus_queries.parquet").set_index("_id")
    rel = pd.read_parquet(RAW / "nfcorpus_qrels_test.parquet")
    rel = rel[rel["score"] > 0]
    grades = rel.groupby("query-id").apply(lambda g: dict(zip(g["corpus-id"], g["score"])), include_groups=False)
    qs = pd.DataFrame(dict(qid=grades.index, dataset="nfcorpus",
                           question=[clean_text(q.loc[i, "text"]) for i in grades.index],
                           answer=None, gold_doc_ids=[list(g) for g in grades],
                           gold_grades=[json.dumps(g) for g in grades]))
    report["nfcorpus: test queries"] = len(qs)
    return docs, qs


def load_bioasq(report: Counter) -> tuple[pd.DataFrame, pd.DataFrame]:
    c = pd.read_parquet(RAW / "bioasq_corpus.parquet").reset_index()
    c["text"] = c["passage"].map(clean_text)
    short = c["text"].str.split().str.len() < 5
    report["bioasq: passages dropped, under 5 words"] = int(short.sum())
    c = c[~short]
    docs = pd.DataFrame(dict(doc_id="pm-" + c["id"].astype(str), dataset="bioasq", title="",
                             text=c["text"], license="CC BY 2.5 (rag-mini-bioasq)", url=""))
    have = set(docs["doc_id"])
    q = pd.read_parquet(RAW / "bioasq_qa.parquet").reset_index()
    rows = []
    for r in q.itertuples():
        gold = [f"pm-{x}" for x in ast.literal_eval(r.relevant_passage_ids)]
        kept = [g for g in gold if g in have]
        report["bioasq: gold ids missing from corpus"] += len(gold) - len(kept)
        if not kept:
            report["bioasq: questions dropped, no gold passage left"] += 1
            continue
        rows.append(dict(qid=f"bq-{r.id}", dataset="bioasq", question=clean_text(r.question),
                         answer=clean_text(r.answer), gold_doc_ids=kept))
    return docs, pd.DataFrame(rows)


# ---------- near-duplicates ----------

def _shingles(text: str, n: int = 5) -> set[str]:
    w = re.findall(r"\w+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(1, len(w) - n + 1))}


def dedupe(docs: pd.DataFrame, report: Counter, threshold: float = 0.9) -> tuple[pd.DataFrame, dict[str, str]]:
    """MinHash LSH within each dataset. Returns kept docs and {dropped_id: kept_id}."""
    alias: dict[str, str] = {}
    keep = []
    for ds, part in docs.groupby("dataset", sort=False):
        lsh = MinHashLSH(threshold=threshold, num_perm=128)
        for r in part.itertuples():
            m = MinHash(num_perm=128)
            for s in _shingles(r.text):
                m.update(s.encode())
            hit = lsh.query(m)
            if hit:
                alias[r.doc_id] = hit[0]
                report[f"{ds}: near-duplicate docs dropped"] += 1
                continue
            lsh.insert(r.doc_id, m)
            keep.append(r.Index)
    return docs.loc[keep].reset_index(drop=True), alias


def _apply_alias(qs: pd.DataFrame, alias: dict[str, str], docs: pd.DataFrame, report: Counter) -> pd.DataFrame:
    """Point questions at the kept copy of a dropped duplicate (re-finding COVID-QA spans)."""
    text = dict(zip(docs["doc_id"], docs["text"]))
    out = []
    for r in qs.to_dict("records"):
        gold = list(dict.fromkeys(alias.get(g, g) for g in r["gold_doc_ids"]))
        if gold != list(r["gold_doc_ids"]):
            report[f"{r['dataset']}: questions re-pointed to a kept duplicate"] += 1
            if r["dataset"] == "covidqa":
                span = _find_span(text[gold[0]], r["answer"], 0.5)
                if span is None:
                    report["covidqa: questions dropped after dedupe"] += 1
                    continue
                r["answer_start"], r["answer_end"] = span
            if "gold_grades" in r and isinstance(r["gold_grades"], str):
                g = json.loads(r["gold_grades"])
                r["gold_grades"] = json.dumps({alias.get(k, k): v for k, v in g.items()})
        r["gold_doc_ids"] = gold
        out.append(r)
    return pd.DataFrame(out)


# ---------- splits and validation ----------

def assign_splits(qs: pd.DataFrame) -> pd.DataFrame:
    """COVID-QA split by article (no article in two splits); BioASQ by question; NFCorpus is test only."""
    rng = random.Random(SEED)
    split = pd.Series("test", index=qs.index)
    cq = qs["dataset"] == "covidqa"
    arts = sorted({d[0] for d in qs.loc[cq, "gold_doc_ids"]})
    rng.shuffle(arts)
    part = {a: "train" for a in arts[:45]} | {a: "val" for a in arts[45:75]} | {a: "test" for a in arts[75:]}
    split[cq] = qs.loc[cq, "gold_doc_ids"].map(lambda d: part[d[0]])
    bq = qs.index[qs["dataset"] == "bioasq"].tolist()
    rng.shuffle(bq)
    split[bq[:300]] = "train"
    split[bq[300:600]] = "val"
    split[bq[1600:]] = "unused"
    qs = qs.assign(split=split)
    return qs[qs["split"] != "unused"].reset_index(drop=True)


DOC_SCHEMA = pa.DataFrameSchema({
    "doc_id": pa.Column(str, unique=True),
    "dataset": pa.Column(str, pa.Check.isin(["covidqa", "nfcorpus", "bioasq"])),
    "title": pa.Column(str),
    "text": pa.Column(str, pa.Check(lambda s: s.str.split().str.len() >= 5)),
    "license": pa.Column(str),
    "url": pa.Column(str),
})
Q_SCHEMA = pa.DataFrameSchema({
    "qid": pa.Column(str, unique=True),
    "dataset": pa.Column(str),
    "split": pa.Column(str, pa.Check.isin(["train", "val", "test"])),
    "question": pa.Column(str, pa.Check(lambda s: s.str.len() >= 2)),  # NFCorpus has "DHA", "BPH"
    "gold_doc_ids": pa.Column(object, pa.Check(lambda s: s.map(len) > 0)),
}, strict=False)


def build() -> dict:
    report: Counter = Counter()
    parts = [load_covidqa(report), load_nfcorpus(report), load_bioasq(report)]
    docs = pd.concat([p[0] for p in parts], ignore_index=True)
    qs = pd.concat([p[1] for p in parts], ignore_index=True)
    report["docs before dedupe"] = len(docs)
    docs, alias = dedupe(docs, report)
    qs = _apply_alias(qs, alias, docs, report)
    have = set(docs["doc_id"])
    assert all(g in have for gold in qs["gold_doc_ids"] for g in gold), "gold doc missing after cleaning"
    qs = assign_splits(qs)
    DOC_SCHEMA.validate(docs)
    Q_SCHEMA.validate(qs)
    CLEAN.mkdir(parents=True, exist_ok=True)
    docs.to_parquet(CLEAN / "docs.parquet", index=False)
    qs.to_parquet(CLEAN / "questions.parquet", index=False)
    summary = {
        "rules": dict(sorted(report.items())),
        "docs": docs.groupby("dataset").size().to_dict(),
        "questions": qs.groupby(["dataset", "split"]).size().unstack(fill_value=0).to_dict("index"),
        "covidqa licences": docs[docs.dataset == "covidqa"]["license"].value_counts().to_dict(),
    }
    (CLEAN / "cleaning_report.json").write_text(json.dumps(summary, indent=2))
    return summary


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_parquet(CLEAN / "docs.parquet"), pd.read_parquet(CLEAN / "questions.parquet")
