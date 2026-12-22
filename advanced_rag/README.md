# Advanced local RAG for biomedical question answering

A retrieval-augmented question-answering system that runs entirely on one laptop (RTX 4050, 6 GB),
built to give **exact, quoted answers or an honest refusal**. Status, results and remaining work:
[PROJECT_REPORT.md](PROJECT_REPORT.md).

Companion to [MedRAG](https://github.com/nikhilhv317/medrag-project.), which builds the same ideas by
hand; this project uses the framework stack (LlamaIndex, LangChain, LangGraph, Qdrant).

## Pipeline

| Stage | Method |
|---|---|
| Cleaning | ftfy text repair, invisible-character removal, MinHash near-duplicate removal (questions re-pointed to the kept copy), Pandera schema validation |
| Chunking | LlamaIndex `SentenceSplitter`: parents of ≤1024 tokens cut at paragraph breaks, children of ~200 tokens; exact character offsets checked for every chunk |
| Embedding | BGE-M3 (dense + learned sparse), compared with bge-small and Qwen3-Embedding-0.6B |
| Vector database | Qdrant server (local, bound to 127.0.0.1), HNSW, dataset filter applied inside the search |
| Retrieval | Dense + sparse + BM25 fused with weighted reciprocal rank fusion; children expanded to unique parents |
| Reranking | MedCPT cross-encoder (biomedical) |
| Control flow | LangGraph: retrieve → generate → verify → (one repair, then one rewrite and retry) → answer or refuse |
| Generation | Qwen3.5 4B via Ollama, JSON-schema output, quotes required before the answer |
| Grounding | Plain code checks every quote is in its cited source and every number in the answer is quoted |
| Evaluation | Retrieval per dataset; answers judged by NVIDIA Nemotron 120B against expert answers; no-RAG and oracle reference points; tempting unanswerable questions |

## Data

| Dataset | Used for | Size after cleaning | Licence |
|---|---|---|---|
| COVID-QA (deepset) | Exact answers, long-document chunking | 147 articles, 2,019 expert questions | Apache 2.0 (questions); articles mostly CC BY / CC0 |
| NFCorpus (BEIR) | Semantic search: lay questions vs scientific abstracts | 3,593 abstracts, 323 test queries | CC BY-SA 4.0 |
| BioASQ mini (rag-datasets) | Larger-scale retrieval | 27,967 abstracts, 1,600 questions | CC BY 2.5 |

Splits: COVID-QA by article (45 train / 30 val / 72 test articles, so no article is in two splits),
BioASQ by question (300 / 300 / 1,000), NFCorpus test only. Tuning uses train/val; tables report test.

## Results

### Retrieval (test split, `reports/retrieval_test_*`)

| key | setup | COVID-QA Evidence@5 | NFCorpus nDCG@10 | BioASQ nDCG@10 |
|---|---|---|---|---|
| r0 | recursive chunks, bge-small dense | 0.551 [0.516-0.585] | 0.355 | 0.682 |
| r1 | BM25 only | 0.657 | 0.318 | 0.712 |
| r2 | recursive, bge-small + BM25 | 0.642 | 0.358 | 0.733 |
| p2 | parent-child, bge-small + BM25 | 0.743 [0.711-0.772] | 0.358 | 0.735 |
| p3 | parent-child, BGE-M3 dense | 0.765 | 0.322 | 0.686 |
| p4 | + BGE-M3 sparse | 0.802 | 0.318 | 0.711 |
| p5 | + BM25 | 0.822 [0.796-0.847] | 0.341 | 0.747 |
| p6 | Qwen3-Embedding-0.6B + BM25 | 0.792 | 0.361 | 0.753 |
| p7 | p5 + MedCPT rerank (default) | 0.796 | 0.358 | 0.782 [0.764-0.799] |

- Parent-child chunking gives the biggest gain: COVID-QA Evidence@5 goes from 0.64 to 0.74.
- The reranker (p7) was chosen on the validation split, where it won on both COVID-QA (0.873 vs 0.836) and
  BioASQ (0.795 vs 0.764). On the COVID-QA test split p5 is slightly better. This is reported as measured,
  not re-tuned on test.
- BGE-M3 is weaker than bge-small on NFCorpus.
- Speed: p7 takes about 93 ms per query on an RTX 4050; p5 takes about 6 ms.

### Answers (COVID-QA test split, judged by NVIDIA Nemotron, `reports/answers_v1`)

150 answerable questions and 100 unanswerable ones. A question is made unanswerable by removing its source
article from search.

| mode | correct | partial | wrong | refused |
|---|---|---|---|---|
| no RAG (model alone) | 20% [13-27] | 7% | 41% | 31% |
| RAG (full pipeline) | 51% [44-59] | 5% | **18%** | 25% |
| oracle (gold passage given) | 52% [44-60] | 4% | 2% | 42% |

On the 100 unanswerable questions, RAG refused 58, gave 34 answers supported by another article it found, and
gave 8 unsupported answers. These results predate the repair round.

What this shows:
- The first search found the evidence for 112 of 150 questions, but only 99 had it in the final context: the
  query rewrite replaces the first passages (lost 14, gained 1). Not fixed yet.
- The quote checker blocks most wrong answers, but it also rejects too many good ones. With the gold passage
  given (oracle), 42% were refused. The causes:
  - the model cited a source number that does not exist (25 cases);
  - it gave no quotes (30);
  - an answer number was not inside a quote (44).
- A repair round has since been added and measured on validation only; see the report.

## Run it

```bash
# Python 3.13 environment with CUDA PyTorch, then the packages in requirements.txt
./bin/start_qdrant.sh                      # Qdrant 1.20.1, Windows build: download qdrant.exe into bin/ first
ollama pull qwen3.5:4b
python -m arag data                        # clean, dedupe, validate, split
python -m arag chunks                      # recursive and parent-child chunk sets
python -m arag bench r0 r2 p2 p5           # retrieval comparison (keys in arag/bench.py)
python -m arag answers run1                # answer evaluation (needs NVIDIA_API_KEY in .env for the judge)
python -m arag ask "How is TIV administered?"
python -m pytest -q                        # offline tests
```

The datasets are not in git. Download these files into `data/raw/` first (names are in `arag/data.py`).

Keys live only in a git-ignored `.env`. The judge sees only public test data.
