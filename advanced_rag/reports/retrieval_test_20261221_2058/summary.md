# Retrieval comparison (test split)

| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |
|---|---|---|---|---|---|---|---|
| p7 | parent-child + BGE-M3 dense + sparse + BM25 + MedCPT rerank | 0.796 [0.765, 0.825] | 0.7844 | 0.3584 [0.326, 0.391] | 0.782 [0.764, 0.799] | 0.7524 | 93.3 |
| p6 | parent-child + Qwen3-Embedding + BM25 | 0.7923 [0.764, 0.818] | 0.7877 | 0.3614 [0.327, 0.395] | 0.753 [0.736, 0.771] | 0.7248 | 12.4 |
