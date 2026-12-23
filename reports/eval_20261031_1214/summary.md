# MedRAG evaluation

Run: 2026-10-31 12:32

Numbers are means with bootstrap 95% confidence intervals in brackets.

## Answers

| llm               | difficulty   | auto_correct      | fact_recall       | number_correct   | negative_correct   | abstain_correct   | cites_sources     | judge_correctness   | judge_faithfulness   | judge_answer_relevance   | judge_context_relevance   |   Gen. time (s) |
|:------------------|:-------------|:------------------|:------------------|:-----------------|:-------------------|:------------------|:------------------|:--------------------|:---------------------|:-------------------------|:--------------------------|----------------:|
| ollama:qwen2.5:3b | documents    | 0.667 [0.42-0.92] | 0.778 [0.56-0.97] | -                | -                  | 1.000             | 0.167 [0.00-0.42] | -                   | -                    | -                        | -                         |             8   |
| ollama:qwen2.5:3b | easy         | 1.000             | 1.000             | 1.000            | -                  | 1.000             | 0.083 [0.00-0.21] | -                   | -                    | -                        | -                         |             7.8 |
| ollama:qwen2.5:3b | hard         | 0.722 [0.50-0.94] | 0.917 [0.81-1.00] | 0.000            | 1.000              | 0.833 [0.67-1.00] | 0.000             | -                   | -                    | -                        | -                         |             5.8 |
| ollama:qwen3:1.7b | documents    | 0.833 [0.58-1.00] | 0.889 [0.72-1.00] | -                | -                  | 0.667 [0.42-0.92] | 0.083 [0.00-0.25] | -                   | -                    | -                        | -                         |            10.5 |
| ollama:qwen3:1.7b | easy         | 1.000             | 1.000             | 1.000            | -                  | 0.792 [0.62-0.96] | 0.292 [0.12-0.46] | -                   | -                    | -                        | -                         |            14   |
| ollama:qwen3:1.7b | hard         | 0.833 [0.67-1.00] | 1.000             | 0.000            | 1.000              | 0.333 [0.11-0.56] | 0.278 [0.11-0.50] | -                   | -                    | -                        | -                         |            12.5 |

- auto_correct: pass/fail from the deterministic check that fits the question (exact number, all key facts, correct 'no', correct 'not found')
- judge_*: 1-5 scores from the judge model, which is a different model from the one answering

### Answer quality, one metric per column

| llm               |   answers | correct (exact)   |   abstain when needed | false abstain     | exact numbers     | citation precision   | citation coverage   |   invalid citation rate |   gen. s p50 |   gen. s p95 |
|:------------------|----------:|:------------------|----------------------:|:------------------|:------------------|:---------------------|:--------------------|------------------------:|-------------:|-------------:|
| ollama:qwen2.5:3b |        54 | 0.833 [0.74-0.93] |                     1 | 0.059 [0.00-0.14] | 0.667 [0.33-1.00] | 1.000                | 0.000               |                       0 |          5.4 |         20.6 |
| ollama:qwen3:1.7b |        54 | 0.907 [0.83-0.98] |                     1 | 0.412 [0.27-0.55] | 0.667 [0.33-1.00] | 0.873 [0.76-0.97]    | 0.127 [0.06-0.21]   |                       0 |         12.1 |         27.9 |

- correct (exact): deterministic check; correct (judge): judge correctness >= 4
- abstain when needed: share of unanswerable questions answered 'not found'; false abstain: share of answerable ones
- exact numbers: count questions only; citations: cited sentences supported by the cited sources (verify_citations)

### auto_correct by question type

| llm               |   ambiguous_name |   count_cohort |   count_patient |   doc_patient_lookup |   doc_semantic |   doc_transcription_lookup |   doc_transcription_semantic |   hard_count_finding |   hard_negative |   hard_paraphrase_patient |   hard_semantic_cohort |   hard_trend |   hard_typo_name |   latest |   lookup_by_mrn |   lookup_by_name |   not_found |   semantic |
|:------------------|-----------------:|---------------:|----------------:|---------------------:|---------------:|---------------------------:|-----------------------------:|---------------------:|----------------:|--------------------------:|-----------------------:|-------------:|-----------------:|---------:|----------------:|-----------------:|------------:|-----------:|
| ollama:qwen2.5:3b |                1 |              1 |               1 |                 0.67 |           0.33 |                       0.67 |                            1 |                    0 |               1 |                         1 |                   0.33 |            1 |                1 |        1 |               1 |                1 |           1 |          1 |
| ollama:qwen3:1.7b |                1 |              1 |               1 |                 0.67 |           0.67 |                       1    |                            1 |                    0 |               1 |                         1 |                   1    |            1 |                1 |        1 |               1 |                1 |           1 |          1 |
