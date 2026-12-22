# Retrieval comparison (test split)

| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |
|---|---|---|---|---|---|---|---|
| r0 | recursive 200 + bge-small dense (baseline) | 0.551 [0.516, 0.585] | 0.7048 | 0.3545 [0.319, 0.391] | 0.6819 [0.661, 0.703] | 0.6518 | 3.4 |
| r1 | recursive 200 + BM25 only | 0.6567 [0.623, 0.69] | 0.7629 | 0.3177 [0.284, 0.352] | 0.7121 [0.694, 0.732] | 0.6849 | 1.6 |
| r2 | recursive 200 + bge-small + BM25 | 0.6418 [0.609, 0.677] | 0.769 | 0.3583 [0.325, 0.393] | 0.7333 [0.715, 0.751] | 0.7118 | 4.3 |
| p2 | parent-child + bge-small + BM25 | 0.7425 [0.711, 0.772] | 0.7646 | 0.3579 [0.324, 0.393] | 0.7348 [0.717, 0.752] | 0.7106 | 4.5 |
