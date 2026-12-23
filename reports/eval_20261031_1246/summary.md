# MedRAG evaluation

Run: 2026-10-31 12:46

Numbers are means with bootstrap 95% confidence intervals in brackets.

## Retrieval (k=8)

### documents questions (80)

| config                                                                              | Hit@8             | MRR               | Recall@8          | nDCG@8            |   Latency (s) |
|:------------------------------------------------------------------------------------|:------------------|:------------------|:------------------|:------------------|--------------:|
| sentence-transformers:BAAI/bge-small-en-v1.5 | hybrid+rerank (MedCPT-Cross-Encoder) | 0.988 [0.96-1.00] | 0.946 [0.90-0.98] | 0.988 [0.96-1.00] | 0.957 [0.92-0.99] |           0.3 |

### MRR by question type

| config                                                                              |   doc_patient_lookup |   doc_semantic |   doc_transcription_lookup |   doc_transcription_semantic |
|:------------------------------------------------------------------------------------|---------------------:|---------------:|---------------------------:|-----------------------------:|
| sentence-transformers:BAAI/bge-small-en-v1.5 | hybrid+rerank (MedCPT-Cross-Encoder) |                 0.95 |          0.835 |                          1 |                            1 |
