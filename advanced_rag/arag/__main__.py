"""python -m arag <command>

  data                      load, clean, dedupe, validate and split the datasets
  chunks                    build both chunk sets (recursive, parent)
  bench KEY [KEY ...]       retrieval comparison on the test split (keys in arag/bench.py)
  answers NAME [--modes]    answer evaluation with the judge (resumable)
  ask "question"            one grounded answer, with its verified quotes
"""
import argparse
import json


def main() -> None:
    ap = argparse.ArgumentParser(prog="arag")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("data")
    sub.add_parser("chunks")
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
    e.add_argument("--no-repair", action="store_true", help="v1 behaviour: no repair round")
    q = sub.add_parser("ask")
    q.add_argument("question")
    q.add_argument("--dataset", default="covidqa")
    a = ap.parse_args()

    if a.cmd == "data":
        from arag import data
        print(json.dumps(data.build(), indent=1))
    elif a.cmd == "chunks":
        from arag import chunking, data
        docs, _ = data.load()
        for s in ("recursive", "parent"):
            c, p = chunking.build(docs, s)
            chunking.save(c, p, s)
            print(s, len(c), "chunks", len(p), "parents")
    elif a.cmd == "bench":
        from arag import bench
        print(bench.compare(a.keys, a.split))
    elif a.cmd == "answers":
        from arag import eval_answers
        s = eval_answers.evaluate(a.name, tuple(a.modes.split(",")), a.answerable, a.unanswerable,
                                  use_judge=not a.no_judge, split=a.split, repair=not a.no_repair)
        print(json.dumps(s, indent=1))
    elif a.cmd == "ask":
        from arag import answer
        print(json.dumps(answer.ask(a.question, a.dataset), indent=1))


if __name__ == "__main__":
    main()
