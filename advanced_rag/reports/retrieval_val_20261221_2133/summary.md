# Retrieval comparison (val split)

| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |
|---|---|---|---|---|---|---|---|
| p5 | parent-child + BGE-M3 dense + sparse + BM25 | 0.8361 [0.803, 0.867] | 0.8487 |   | 0.7644 [0.732, 0.795] | 0.7233 | 16.5 |
| p7 | parent-child + BGE-M3 dense + sparse + BM25 + MedCPT rerank | 0.8734 [0.844, 0.9] | 0.8653 |   | 0.7954 [0.767, 0.825] | 0.7546 | 97.5 |
