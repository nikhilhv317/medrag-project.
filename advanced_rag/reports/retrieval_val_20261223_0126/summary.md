# Retrieval comparison (val split)

| key | configuration | COVID-QA Evidence@5 | COVID-QA nDCG@10 | NFCorpus nDCG@10 | BioASQ nDCG@10 | BioASQ Recall@10 | ms/query (COVID) |
|---|---|---|---|---|---|---|---|
| c5 | p5 + LLM-written chunk descriptions | 0.8651 [0.834, 0.894] | 0.8599 |   |   |  | 4.0 |
| c7 | p7 + LLM-written chunk descriptions | 0.888 [0.861, 0.915] | 0.8667 |   |   |  | 86.8 |
