# Retrieval comparison (test split)

| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |
|---|---|---|---|---|---|---|---|
| p3 | parent-child + BGE-M3 dense | 0.7649 [0.731, 0.794] | 0.7661 | 0.3218 [0.289, 0.355] | 0.6862 [0.665, 0.706] | 0.6487 | 3.9 |
| p4 | parent-child + BGE-M3 dense + sparse | 0.8022 [0.772, 0.83] | 0.7934 | 0.3178 [0.285, 0.352] | 0.7113 [0.691, 0.731] | 0.6795 | 5.0 |
| p5 | parent-child + BGE-M3 dense + sparse + BM25 | 0.8221 [0.796, 0.847] | 0.8223 | 0.3414 [0.307, 0.376] | 0.7466 [0.728, 0.765] | 0.7158 | 5.8 |
