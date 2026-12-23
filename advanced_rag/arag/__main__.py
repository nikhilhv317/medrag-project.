"""python -m arag <command>

  setup                     everything a new computer needs (downloads, chunks, vector database)
  data                      load, clean, dedupe, validate and split the datasets
  chunks                    build both chunk sets (recursive, parent)
  context                   LLM-written descriptions for the COVID-QA chunks (resumable, about 1.7 hours)
  bench KEY [KEY ...]       retrieval comparison on the test split (keys in arag/bench.py)
  answers NAME [--modes]    answer evaluation with the judge (resumable)
  ask "question"            one grounded answer, with its verified quotes
  web                       the web page, on http://127.0.0.1:8100 (this computer only)
"""
import argparse
import json


def main() -> None:
    ap = argparse.ArgumentParser(prog="arag")
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("setup")
    st.add_argument("--no-llm", action="store_true", help="prepare search only")
    sub.add_parser("data")
    sub.add_parser("chunks")
    sub.add_parser("context")
    b = sub.add_parser("bench")
    b.add_argument("keys", nargs="+")
    b.add_argument("--split", default="test")
    e = sub.add_parser("answers")
    e.add_argument("name")
    e.add_argument("--modes", default="no_rag,rag,oracle")
    e.add_argument("--answerable", type=int, default=150)
    e.add_argument("--unanswerable", type=int, default=100)
    e.add_argument("--no-judge", action="store_true")
    e.add_argument("--split", default="test", help="test, or val for tuning")
    e.add_argument("--skip", type=int, default=0, help="leave out the first N sampled questions (already used)")
    e.add_argument("--prompt", help="file with other answer instructions (e.g. from scripts/tune_prompt.py)")
    e.add_argument("--retrieval", help="key from arag/bench.py instead of the default search setup")
    e.add_argument("--repair", action="store_true", help="switch the repair round on")
    e.add_argument("--relevance", action="store_true", help="switch the relevance check on")
    q = sub.add_parser("ask")
    q.add_argument("question")
    q.add_argument("--dataset", default="all", help="all, covidqa, bioasq or nfcorpus")
    w = sub.add_parser("web")
    w.add_argument("--port", type=int, default=8100)
    a = ap.parse_args()

    if a.cmd in ("bench", "answers", "ask", "web"):
        from arag import setup
        setup.ensure_qdrant()

    if a.cmd == "setup":
        from arag import setup
        setup.run(llm=not a.no_llm)
    elif a.cmd == "data":
        from arag import data
        print(json.dumps(data.build(), indent=1))
    elif a.cmd == "chunks":
        from arag import chunking, data
        docs, _ = data.load()
        for s in ("recursive", "parent"):
            c, p = chunking.build(docs, s)
            chunking.save(c, p, s)
            print(s, len(c), "chunks", len(p), "parents")
    elif a.cmd == "context":
        from arag import context
        context.build()
    elif a.cmd == "bench":
        from arag import bench
        print(bench.compare(a.keys, a.split))
    elif a.cmd == "answers":
        from pathlib import Path

        from arag import answer, bench, eval_answers
        if a.prompt:
            answer.SYSTEM = Path(a.prompt).read_text(encoding="utf-8")
        cfg = bench.PRESETS[a.retrieval] if a.retrieval else answer.DEFAULT_RETRIEVAL
        s = eval_answers.evaluate(a.name, tuple(a.modes.split(",")), a.answerable, a.unanswerable,
                                  use_judge=not a.no_judge, split=a.split, repair=a.repair,
                                  relevance=a.relevance, skip=a.skip, cfg=cfg)
        print(json.dumps(s, indent=1))
    elif a.cmd == "ask":
        from arag import answer
        print(json.dumps(answer.ask(a.question, a.dataset), indent=1))
    elif a.cmd == "web":
        import uvicorn
        uvicorn.run("arag.web:app", host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
