# Project report: MedRAG and Advanced RAG

23 December 2026. This is the short, complete report for both projects. Code-level detail and every MedRAG table are in
[END_TO_END_REPORT.md](../END_TO_END_REPORT.md) and [PROJECT_REPORT.md](../PROJECT_REPORT.md). Every Advanced RAG table
is in [advanced_rag/PROJECT_REPORT.md](../advanced_rag/PROJECT_REPORT.md).

## 1. Summary

**MedRAG** answers questions about patients and their scans. It finds the right record among the top 8 for almost every
test question (Recall@8 0.984). Answers were rated correct for 96% of questions with the best cloud model and 67% with
the small local default model.

**Advanced RAG** answers questions about published research and shows quotes checked against the source. On 300 test
questions it answered 56% correctly, got 16% wrong and refused 25%.

The two percentages are not comparable. MedRAG's questions are generated from its own records; Advanced RAG's were
written by experts about full research papers.

**Neither system is ready for clinical use.** MedRAG was tested on synthetic patients only, and both still give some
wrong answers.

## 2. Data

| Project | Source | After cleaning | Terms |
|---|---|---|---|
| MedRAG | Generated patients | 20,000 patients, 89,868 studies | Synthetic |
| MedRAG | Open-i chest X-ray reports | 3,878 | CC BY-NC-ND 4.0 (non-commercial) |
| MedRAG | MTSamples transcriptions | 2,333 | Research and testing only |
| Advanced RAG | COVID-QA | 147 papers, 2,019 questions | Mostly CC BY; 6 papers have no stated licence, so it is downloaded, not stored here |
| Advanced RAG | NFCorpus | 3,593 nutrition abstracts, 323 questions | CC BY-SA 4.0 |
| Advanced RAG | BioASQ mini | 27,967 PubMed abstracts, 1,600 questions | CC BY 2.5 |

No real patient data is used in either project.

## 3. Methods

| Stage | MedRAG | Advanced RAG |
|---|---|---|
| Cleaning | 28 checks; logged rules; hidden characters removed | Text repair, near-duplicate removal (MinHash), schema checks (Pandera) |
| Chunks | Report sections up to 220 words, with a patient header: 121,335 | 1,024-token parents, 200-token children: 81,330 |
| Vectors | bge-small, 384 numbers | BGE-M3, 1,024 numbers plus learned keyword weights |
| Storage | FAISS files, exact search | Qdrant server on the same computer |
| Search | Filters, vectors + BM25, rank fusion, MedCPT re-ranker | Vectors + learned keywords + BM25, rank fusion, MedCPT re-ranker |
| Exact numbers | Computed from the tables | Every number must appear in a quote or in the question |
| Answer control | Prompt rules, cited sources, "not found" | LangGraph: answer, check, reword once, answer or refuse |
| Security | Four roles, patient-level access, audit log, identifiers replaced for cloud models | One user, reachable from this computer only |

## 4. Search results

**MedRAG** (258 questions with a known record):

| | MRR@8 | Recall@8 | nDCG@8 |
|---|---|---|---|
| Current setup | 0.952 | 0.984 | 0.960 |

MRR is 1.0 when the right record is always first. Without filters it falls to about 0.5.

**Advanced RAG** (test questions). Evidence@5 is the share of questions whose full answer is in the 5 passages the model
would read.

| Setup | COVID-QA Evidence@5 | NFCorpus nDCG@10 | BioASQ nDCG@10 |
|---|---|---|---|
| Simple chunks, bge-small + BM25 | 0.642 | 0.358 | 0.733 |
| Parent-child chunks, bge-small + BM25 | 0.743 | 0.358 | 0.735 |
| Parent-child, BGE-M3, three searches | 0.822 | 0.341 | 0.747 |
| Same + re-ranker (default) | 0.796 | 0.358 | 0.782 |

The re-ranker was chosen on validation questions, where it won. On the COVID-QA test questions it did slightly worse.

**Searching all documents at once** (validation questions). The web page does this by default, so you need not know which
collection holds the answer.

| Questions | Right document in the top 5, one collection | All collections |
|---|---|---|
| COVID-QA (482) | 0.896 | 0.828 |
| BioASQ (300) | 0.937 | 0.940 |

Virus questions lose some accuracy because more papers compete. All other Advanced RAG results in this report were
measured inside one collection.

## 5. Answer results

**MedRAG**: 54 questions per model, judged by NVIDIA Nemotron 3.5 Super.

| Model | Correct | Typical seconds |
|---|---|---|
| Gemini 3 Flash preview | 96% | 3.7 |
| Gemini 3.5 Flash | 94% | 4.7 |
| NVIDIA Nemotron 3.5 Super (also the judge) | 94% | 0.9 |
| Gemini 3.1 Flash-Lite | 93% | 1.3 |
| Gemini 3.5 Flash-Lite | 93% | 3.8 |
| NVIDIA Nemotron 3.5 Lightning | 89% | 1.2 |
| qwen3:1.7b, local | 78% | 3.8 |
| qwen2.5:3b, local, default | 67% | 3.9 |

**Advanced RAG**: local `qwen3.5:4b`, same judge.

| | Questions | Correct | Partly | Wrong | Refused |
|---|---|---|---|---|---|
| Model alone, no documents | 150 | 20% | 7% | 41% | 31% |
| **Full system** | 300 | **56%** (95% CI 50-61) | 4% | 16% | 25% |
| Model given the correct passage | 150 | 65% | 5% | 1% | 29% |

On 200 questions whose source was hidden, it refused 128, gave 53 answers supported by another paper, and gave **19
unsupported answers**. When search found the evidence, 161 of 228 answers were correct; when it did not, 6 of 72.

## 6. What was tried and not kept

| Idea | Project | Result |
|---|---|---|
| Five other embedding models | MedRAG | No clear gain, vectors twice as large |
| Five other chunk settings | MedRAG | Within 0.004 MRR of the current one |
| Letting a model reword each question (rewrite, multi-query, HyDE) | MedRAG | About 4 seconds slower, no real gain |
| Repair round, relevance check | Advanced RAG | Within chance |
| Model-written description for each chunk | Advanced RAG | Search slightly better; unsupported answers rose from 4 to 10 of 60 |
| DSPy-tuned instructions | Advanced RAG | As many correct answers; unsupported rose from 4 to 9 of 60 |

What was kept: MedRAG gives the model the whole record instead of one chunk (93% against 83% correct on 60 document
questions) and counts keywords twice as much as vectors when combining results.

## 7. Safety

- **MedRAG:** access is enforced before the language model sees anything. It has not had a security review.
- **Hidden instructions in documents (Advanced RAG):** planted text reached the user in 1 of 250 tries, inside a quote.
  The attacks also caused more refusals. The planted answer was obviously fake; a believable false statement could be
  quoted like any other text.
- **Quotes:** a checked quote is real, but it can still miss the point of the question.

## 8. Limits

- MedRAG's patients and test questions come from the same generator, so its scores are higher than real use would give.
- Answers were graded by an AI model. For Advanced RAG, a 50-answer sheet for a person to check is prepared but not
  filled in yet (`advanced_rag/reports/judge_check/sheet.csv`).
- Differences of a few points on 54 to 300 questions can be chance.
- PDFs, tables, figures and scanned pages are not supported. Input is text.
- Neither system answers general questions. If the documents do not hold the answer, it should refuse.

## 9. Next steps

1. Grade the 50-answer sheet by hand.
2. PDF reading with page numbers, then tables and figures.
3. Better search or a larger answer model for Advanced RAG; missing evidence causes most wrong answers.
4. MedRAG: recognise findings worded in ways its dictionary does not know.
5. Later: MCP server, cloud version. For real patient data: legal agreements, a security review and clinical validation.
