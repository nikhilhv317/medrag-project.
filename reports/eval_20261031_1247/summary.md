# MedRAG evaluation

Run: 2026-10-31 12:47

Numbers are means with bootstrap 95% confidence intervals in brackets.

## Retrieval (k=8)

### documents questions (80)

| config                                                                              | Hit@8             | MRR               | Recall@8          | nDCG@8            |   Latency (s) |
|:------------------------------------------------------------------------------------|:------------------|:------------------|:------------------|:------------------|--------------:|
| sentence-transformers:BAAI/bge-small-en-v1.5 | hybrid+rerank (MedCPT-Cross-Encoder) | 0.963 [0.91-1.00] | 0.921 [0.86-0.97] | 0.963 [0.91-1.00] | 0.932 [0.87-0.97] |           0.3 |

### MRR by question type

| config                                                                              |   doc_patient_lookup |   doc_semantic |   doc_transcription_lookup |   doc_transcription_semantic |
|:------------------------------------------------------------------------------------|---------------------:|---------------:|---------------------------:|-----------------------------:|
| sentence-transformers:BAAI/bge-small-en-v1.5 | hybrid+rerank (MedCPT-Cross-Encoder) |                 0.95 |          0.835 |                          1 |                          0.9 |
