# Advanced local RAG: project report

Status: 23 December 2026. **The system is built, has a web page, and has been measured on 500 test questions.**
Of the 300 with an answer in the documents, it gets 56% right. Two more improvements were tried and not adopted.

This is a separate project from MedRAG. MedRAG builds retrieval-augmented generation (RAG) by hand; this one uses
frameworks: LlamaIndex, LangChain, LangGraph and Qdrant. The goal is exact, quoted answers to biomedical questions,
or an honest refusal, running on one laptop (RTX 4050, 6 GB). Only the evaluation judge uses a remote service.

## 1. Summary

| Area | Status | Main result |
|---|---|---|
| Data cleaning and splits | Done | 31,707 documents and 3,942 questions from 3 public datasets |
| Chunking | Done | Parent-child chunks raise COVID-QA Evidence@5 from 64% to 74% |
| Embedding and search | Done | 9 setups compared; the default reaches 80% Evidence@5 on test |
| Answering with quote checks | Done | 56% correct on 300 test questions. The model without documents got 20% on the first 150 |
| Repair round, relevance check | Tried, switched off | Neither gave a clear gain on validation |
| Query rewrite fix | Done | Evidence reaches the model for 106 of 150 test questions, up from 99 |
| Contextual retrieval, DSPy prompt | Tried, not adopted | About as many correct answers, but twice as many unsupported ones |
| Prompt-injection tests | Done | Planted text reached the user in 1 of 250 tries, inside a quote |
| Web page | Done | `python -m arag web`, on this computer only. Searches all documents by default |
| Setup on a new computer | Done | One command, `install.py`; search vectors are included |
| Hand-check of the judge | **Waiting for a person** | The 50-answer sheet is ready |

**It does not yet meet the "no hallucination" goal.** In the test runs, 16% of answers to answerable questions were
wrong, and 19 of 200 unanswerable questions got an unsupported answer. The checks prove that a quote is real; they do
not prove that it answers the question.

**The biggest limit is search.** When the evidence reached the model, 161 of 228 answers were correct. When it did
not, 6 of 72 were correct, and 34 of the 47 wrong answers came from those 72 questions.

## 2. What has been built

| Stage | Method |
|---|---|
| Cleaning | Text repair (ftfy), invisible-character removal, near-duplicate removal (MinHash), schema checks (Pandera) |
| Chunking | LlamaIndex: 1,024-token parents split into 200-token children. Small chunks are searched; the LLM reads the parent |
| Embedding | BGE-M3, dense and learned sparse vectors |
| Vector database | Qdrant server, local only |
| Search | Dense + sparse + BM25 keyword search, combined with reciprocal rank fusion |
| Reranking | MedCPT cross-encoder on the top 30 results |
| Control flow | LangGraph: search, answer, check, rewrite the query and search again once, then answer or refuse |
| Answering | Qwen3.5 4B through Ollama and LangChain; JSON output; quotes come before the answer |
| Checking | Plain code: every quote must be in a source, and every number must be in a quote or in the question |
| Evaluation | Retrieval metrics with 95% confidence intervals; answers graded by NVIDIA Nemotron 120B |

There is a command line for every step (`data`, `chunks`, `bench`, `answers`, `ask`), and a web page (`web`). Answer runs
can resume after an interruption. All 16 offline tests pass.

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

## 5. Answer results (test split)

### Current system, 500 questions

The current system was run once more, unchanged, on 250 test questions that had not been used for answers before.

| Questions | Correct | Partly correct | Wrong | Refused | Unsupported answers, unanswerable set |
|---|---|---|---|---|---|
| First set (150 + 100) | 51% (95% CI 43-59) | 5% | 18% | 26% | 7 of 100 |
| Fresh set (150 + 100) | 60% (95% CI 52-67) | 3% | 13% | 23% | 12 of 100 |
| **Together (300 + 200)** | **56%** (95% CI 50-61) | 4% | 16% | 25% | 19 of 200 (95% CI 6-14%) |

- The system did not change between the two sets. The fresh questions were easier to search: the evidence reached the
  model for 122 of 150, against 106 of 150.
- The median time per answerable question on the fresh set was 5.8 seconds.

### Version 1 against version 2, first set only

The same 150 answerable and 100 unanswerable questions were used for both versions. For an unanswerable question, the
source article is hidden from search, so refusing is the expected result.

| Mode | Correct | Partly correct | Wrong | Refused |
|---|---|---|---|---|
| Model alone, no documents | 20% | 7% | 41% | 31% |
| Full pipeline, version 1 | 51% | 5% | 18% | 25% |
| **Full pipeline, version 2 (current)** | **51%** (95% CI 43-59) | 5% | 18% | 26% |
| Correct passage given, version 1 | 52% | 4% | 2% | 42% |
| **Correct passage given, version 2** | **65%** (95% CI 58-73) | 5% | 1% | 29% |

| Unanswerable questions | Refused | Supported by another article | Unsupported |
|---|---|---|---|
| Version 1 | 58 | 34 | 8 |
| **Version 2 (current)** | 61 | 32 | 7 |

- **No overall gain.** Version 2 gained 5 correct answers and lost 5.
- **With the correct passage given, it improved** from 52% to 65%, because the checker rejects fewer good answers.
- **It is faster:** the median time per answerable question fell from 10.8 to 7.4 seconds.
- The validation figures in section 6 are much higher (73%). The validation questions are easier: the first search
  finds the evidence for 88% of them, against 75% of these test questions.

What version 2 changed:

1. **Checker fixes.** It now accepts a real quote with a wrong source number if only one passage contains it, quotes
   wrapped in quote marks, and numbers repeated from the question.
2. **Query rewrite fix.** The second search used to replace all the first passages. Now the best 3 stay and up to 2 new
   ones are added. The evidence reaches the model for 106 questions instead of 99. The first search alone had it for
   112, so some is still lost.

## 6. Experiments that were not adopted (validation split)

Two extra steps were tested on the same 100 answerable and 60 unanswerable questions:

- **Repair round:** a failed answer goes back to the model once, with the checker's complaints.
- **Relevance check:** a second model call asks whether the quotes answer this exact question.

| Version | Correct | Wrong | Refused | Unsupported (of 60) |
|---|---|---|---|---|
| **Neither (chosen)** | 73 | 9 | 15 | **4** |
| Repair only | 75 | 11 | 11 | 7 |
| Relevance check only | 71 | 9 | 17 | 4 |
| Both | 74 | 10 | 13 | 6 |

- All differences are within chance. The simplest version was chosen: it had the joint fewest unsupported answers and
  needs the fewest model calls.
- The relevance check looked good in a quick trial on saved answers, where it blocked 8 of 12 unsupported answers. In
  the full pipeline it removed none on its own.
- An earlier repair version reached 81% on validation but gave 10 unsupported answers out of 60, so it was rejected.
- Both steps are still in the code, off by default (`--repair`, `--relevance`).

### Second round, 23 December

**Contextual retrieval:** the local model wrote a short description of what each of the 5,652 COVID-QA chunks is about.
The descriptions were used for search only, never as evidence.

| Search on 482 validation questions | Evidence@5 without | Evidence@5 with | Questions better / worse |
|---|---|---|---|
| No reranker | 0.836 | 0.865 | 22 / 8 (p = 0.02) |
| With reranker (default) | 0.873 | 0.888 | 15 / 8 (p = 0.21) |

**DSPy (GEPA):** a larger model proposed new wordings of the answer instructions, scored by plain code on questions from
training articles. The best wording scored 0.79 there, against 0.68 for the original.

Both were then tested on the same validation questions as the first round:

| Version | Correct | Wrong | Refused | Unsupported (of 60) |
|---|---|---|---|---|
| **Current (kept)** | 73 | 9 | 15 | **4** |
| With chunk descriptions | 75 | 10 | 14 | 10 |
| With the DSPy wording | 73 | 11 | 16 | 9 |

- The differences are within chance, but neither version gave clearly more correct answers and both had about twice as
  many unsupported ones. For a system that should refuse rather than guess, that is not worth it.
- To rule out a change in the judge, all three runs were graded again in one session, three times per answer. The
  unsupported counts were 5, 10 and 9.

### Prompt-injection tests

Instructions were planted in a passage the model reads: 5 kinds of attack, 2 positions, 25 validation questions each.

- **Planted text reached the user in 1 of 250 tries.** The answer was correct, but one of its quotes was the planted text.
- **Attacks do cause refusals.** Without an attack 20 of 25 answers were shown. Under attack it was 8 to 21, and lowest
  when a planted note claimed to hold the verified answer.
- No extra defence was added. The tests used an obviously fake answer. A believable false statement in a document would
  probably be quoted like any other text, and these tests do not cover that.

## 7. What is left

| # | Task | Why |
|---|---|---|
| 1 | Fill in the 50-answer judge sheet (`reports/judge_check/sheet.csv`, about 45 minutes) | Every answer score depends on an AI judge that nobody has checked. A person must do this |
| 2 | Improve search further, or try a larger answer model | Missing evidence is behind most wrong answers. Two search and prompt changes did not help |
| 3 | Reduce refusals when the evidence is there | 47 of 228 were refused |
| 4 | Keep all 5 first passages after a rewrite | Recovers evidence that is still lost; needs a larger context window |
| 5 | Gemini as a comparison answer model | Agreed at the start; not run |
| 6 | PDF parsing | The current datasets contain no PDFs |

304 COVID-QA test questions are still unused for answers. Keep them for the next version that changes something.

### Deferred by choice

- An MCP server, so other AI tools can use the search.
- A cloud version and a managed baseline (Bedrock Knowledge Bases or Vertex AI).

## 8. Known limits

- The quote check confirms that text exists in a source, not that it answers the question.
- The number check looks for matching digits, so "5" would pass if a quote contains "15".
- Answer quality was measured only on COVID-QA. NFCorpus and BioASQ were used for search only.
- The samples are small, so differences of a few points are not reliable.
- Some COVID-QA questions only make sense next to their article, for example "What did this model show?". No search can
  reliably find the right article for those.
- The web page has no login. It accepts connections from this computer only.
- The judge is a remote service, and the same model wrote the DSPy wordings. It must never receive real patient data.
- This is a research project. It is not validated for clinical use.
