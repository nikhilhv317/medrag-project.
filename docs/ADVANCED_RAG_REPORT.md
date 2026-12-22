# Advanced local RAG: project report

Status: 22 December 2026. **The core system is built and measured, but it is not finished.** Work is paused at one
open design decision (section 7). The final test run with the latest code has not been done.

This is a separate project from MedRAG. MedRAG builds retrieval-augmented generation (RAG) by hand; this one uses
frameworks: LlamaIndex, LangChain, LangGraph and Qdrant. Its code is not in this repository yet. The goal is exact, quoted answers to biomedical questions,
or an honest refusal, running on one laptop (RTX 4050, 6 GB). Only the evaluation judge uses a remote service.

## 1. Summary

| Area | Status | Main result |
|---|---|---|
| Data cleaning and splits | Done | 31,707 documents and 3,942 questions from 3 public datasets |
| Chunking | Done | Parent-child chunks raise COVID-QA Evidence@5 from 64% to 74% |
| Embedding and search | Done | 9 setups compared; the default reaches 80% Evidence@5 on test |
| Answering with quote checks | Working | 51% correct on test, against 20% for the model without documents |
| Repair round | Built, not final | 76% correct on validation, but more unsupported answers |
| Final test run | **Not done** | The test figures here are from the first version |
| DSPy, app, contextual retrieval, safety tests | **Not started** | |

**It does not yet meet the "no hallucination" goal.** In the test run, 18% of answers to answerable questions were
wrong. The checks prove that a quote is real; they do not prove that it answers the question.

## 2. What has been built

| Stage | Method |
|---|---|
| Cleaning | Text repair (ftfy), invisible-character removal, near-duplicate removal (MinHash), schema checks (Pandera) |
| Chunking | LlamaIndex: 1,024-token parents split into 200-token children. Small chunks are searched; the LLM reads the parent |
| Embedding | BGE-M3, dense and learned sparse vectors |
| Vector database | Qdrant server, local only |
| Search | Dense + sparse + BM25 keyword search, combined with reciprocal rank fusion |
| Reranking | MedCPT cross-encoder on the top 30 results |
| Control flow | LangGraph: search, answer, check, repair once, rewrite the query once, then answer or refuse |
| Answering | Qwen3.5 4B through Ollama and LangChain; JSON output; quotes come before the answer |
| Checking | Plain code: every quote must be in a source, and every number must be in a quote or in the question |
| Evaluation | Retrieval metrics with 95% confidence intervals; answers graded by NVIDIA Nemotron 120B |

There is a command line for every step (`data`, `chunks`, `bench`, `answers`, `ask`). Answer runs can resume after an
interruption. All 11 offline tests pass.

## 3. Data

| Dataset | Used for | After cleaning |
|---|---|---|
| COVID-QA | Exact answers from long articles | 147 articles, 2,019 questions |
| NFCorpus | Everyday questions matched to scientific abstracts | 3,593 abstracts, 323 questions |
| BioASQ mini | Search at larger scale | 27,967 abstracts, 1,600 questions |

- COVID-QA is split by article (45 train, 30 validation, 72 test), so no article is in two splits.
- Cleaning dropped 12,244 BioASQ passages under 5 words and 333 BioASQ questions left with no source passage.
- Every chunk is checked against its exact position in the source text.
- All data is public. No patient data is used.

## 4. Search results (test split)

Evidence@5 is the share of questions where the expert's full answer is inside the 5 passages the LLM would read.
nDCG@10 measures how well the right documents are ranked.

| Setup | COVID-QA Evidence@5 | NFCorpus nDCG@10 | BioASQ nDCG@10 |
|---|---|---|---|
| Simple chunks, bge-small | 0.551 | 0.355 | 0.682 |
| Simple chunks, BM25 only | 0.657 | 0.318 | 0.712 |
| Simple chunks, bge-small + BM25 | 0.642 | 0.358 | 0.733 |
| Parent-child, bge-small + BM25 | 0.743 | 0.358 | 0.735 |
| Parent-child, BGE-M3 dense | 0.765 | 0.322 | 0.686 |
| Parent-child, BGE-M3 dense + sparse | 0.802 | 0.318 | 0.711 |
| Parent-child, BGE-M3 dense + sparse + BM25 | **0.822** | 0.341 | 0.747 |
| Parent-child, Qwen3-Embedding + BM25 | 0.792 | **0.361** | 0.753 |
| **Default:** BGE-M3 dense + sparse + BM25 + reranker | 0.796 | 0.358 | **0.782** |

- The reranker was chosen on validation, where it won on both datasets (COVID-QA 0.873 against 0.836, BioASQ 0.795
  against 0.764). On test it did not help COVID-QA. It was not re-tuned on test.
- Only the reranker choice has a validation run. The other setups were compared directly on test, so their
  differences may be slightly optimistic.
- NFCorpus stays hard for every setup.
- A search takes about 93 ms with the reranker and 6 ms without it.

## 5. Answer results (test split, first version)

These 150 answerable questions were run **before** the repair round and the later checker fixes.

| Mode | Correct | Partly correct | Wrong | Refused |
|---|---|---|---|---|
| Model alone, no documents | 20% | 7% | 41% | 31% |
| **Full pipeline** | **51%** (95% CI 44-59) | 5% | 18% | 25% |
| Correct passage given to the model | 52% (95% CI 44-60) | 4% | 2% | 42% |

A further 100 questions had their source article hidden, so refusing was the expected result. The pipeline refused 58,
gave 34 answers supported by another article, and gave 8 unsupported answers. The median time was 10.8 seconds per
answerable question.

Two problems explain most of the lost answers:

1. **The checker rejected good answers.** With the correct passage given, 42% were still refused, mostly over slips
   such as a wrong source number or a missing quote. This led to the repair round.
2. **The query rewrite discards good passages.** After a failed answer, the second search replaces the first set of
   passages. The first search had the evidence for 112 of 150 questions; the final set had it for 99. The rewrite
   lost it for 14 questions and gained it for 1. **This is not fixed yet.** Of the 27 wrong answers, 20 were given
   without the expert's evidence in the final passages.

## 6. Repair round (validation split)

When an answer fails the check, the model now sees the list of problems and gets one more try on the same passages.
The new answer goes through the same check. Each version was run on the same 100 answerable and 60 unanswerable
questions.

| Version | Correct | Wrong | Refused | Unsupported (of 60) | Correct with the right passage given |
|---|---|---|---|---|---|
| No repair | 72% | 11% | 14% | **4** | 73% |
| Repair | 77% | 12% | 9% | 6 | 72% |
| Repair + quote-mark fix | **81%** | 10% | 6% | 10 | **83%** |
| Repair + quote-mark fix + stricter prompt (**current code**) | 76% | 12% | 9% | 7 | 80% |

- **Gain:** more correct answers and fewer needless refusals.
- **Cost:** more unsupported answers. The model sometimes copies a real sentence on a related topic. For example,
  asked which *morphological* cell changes go with apoptosis, it answered "DNA fragmentation".
- The current code gained 5 correct answers and lost 1 against no repair, which is within chance. The differences in
  unsupported answers are also small counts.
- The "no repair" run was made before the quote-mark fix, so part of the later gain may come from that fix alone.
- Do not compare these figures with section 5: the questions and the checker are both different.

## 7. What is left

### Needed to finish the core system

| # | Task | Why |
|---|---|---|
| 1 | **Decide on the repair round:** add a relevance check, or turn repair off | Open decision. The check would ask "does this quote answer this exact question?" and refuse if not. Recommended, because it targets the main remaining risk |
| 2 | Keep the first passages when the query is rewritten | Fixes the loss described in section 5 |
| 3 | Rerun validation, including "no repair" with the quote-mark fix | Gives a fair comparison |
| 4 | Run the test split once with the final code | No test result exists for the current code. The last full run took about 1.5 hours |
| 5 | Hand-check about 50 judge verdicts | Every answer score depends on an AI judge that nobody has checked yet |

### Planned improvements, not started

| Task | Notes |
|---|---|
| DSPy prompt tuning | Installed but not used in the code. Train and validation data only |
| Contextual retrieval | Add a short LLM-written context to each chunk, then compare |
| Gemini as a comparison answer model | Agreed at the start; not run |
| Safety tests | For example, instructions hidden inside documents. Only a prompt rule exists today |
| Web app | Only the command line exists |
| PDF parsing | Docling was considered; the current datasets contain no PDFs |

### Deferred by choice

- An MCP server, so other AI tools can use the search.
- A cloud version and a managed baseline (Bedrock Knowledge Bases or Vertex AI).

## 8. Known limits

- The quote check confirms that text exists in a source, not that it answers the question.
- The number check looks for matching digits, so "5" would pass if a quote contains "15".
- Answer quality was measured only on COVID-QA. NFCorpus and BioASQ were used for search only.
- The samples are small, so differences of a few points are not reliable.
- The judge is a remote service. It must never receive real patient data.
- This is a research project. It is not validated for clinical use.
