# Workflow: how both systems work, from raw data to answer

This repository holds two question-answering systems. Both find the relevant text first and then let a language model
answer only from it. That approach is called retrieval-augmented generation (RAG).

| | MedRAG (`medrag/`) | Advanced RAG (`advanced_rag/`) |
|---|---|---|
| Answers questions about | Synthetic patients, their imaging studies and medical documents | Published biomedical research |
| Data | 20,000 patients, 89,868 studies, 6,211 documents | 31,707 papers and abstracts |
| Built with | Our own code for each step | LlamaIndex, LangChain, LangGraph, Qdrant |
| Special strength | Exact counts and patient timelines, access control | Every answer shows quotes checked word for word |
| Answer model | `qwen2.5:3b` by default; seven other providers can be selected | `qwen3.5:4b`, local only |

## 1. The shared idea

```mermaid
flowchart LR
    A[Raw data] --> B[Check and clean] --> C[Cut into chunks] --> D[Turn into vectors and keyword index]
    Q[Question] --> E[Search]
    D --> E --> F[Re-rank] --> G[Language model reads the best text] --> H[Check] --> I[Answer with sources]
```

The top row runs once. The bottom row runs for every question.

## 2. MedRAG, step by step

```mermaid
flowchart TD
    subgraph Prepare
      S1[Synthetic patients<br>medrag/data/generate.py] --> S3[28 quality checks<br>quality.py]
      S2[Open-i reports, MTSamples<br>medrag/documents] --> S3
      S3 --> S4[Cleaning rules, each one logged<br>clean.py]
      S4 --> S5[Chunks with a patient header<br>medrag/ingest]
      S5 --> S6[bge-small vectors in FAISS + BM25<br>medrag/index/store.py]
    end
    subgraph Answer
      Q[Question] --> P[Find patient, scan type, dates<br>query_parser.py]
      P --> M[Keep only records the user may see<br>security/access.py]
      M --> R[Search vectors and keywords, combine, re-rank<br>retriever.py]
      M --> F[Exact counts and timeline from the tables<br>rag/answer.py]
      R --> L[Language model]
      F --> L
      L --> A[Answer with source numbers, audit log]
    end
    S6 --> R
```

| Step | What happens | Why |
|---|---|---|
| Generate | 20,000 patients with realistic errors in about 3% of records | Real patient data needs legal agreements |
| Check and clean | 342,094 raw records become 330,378. Failing error-level checks go from 9 to 0 | Bad data gives bad answers |
| Chunk | Split at report headings, up to 220 words, with patient and study details on top | A chunk must make sense alone |
| Index | 121,335 chunks, each as a 384-number vector plus a keyword index | Vectors find meaning, keywords find exact terms |
| Read the question | Finds the patient, scan type, body part and dates; expands lay words ("slipped disc" → disc herniation) | Filtering is the biggest gain: without it, ranking quality halves |
| Search | 60 vector and 60 keyword results, combined, best 30 re-ranked, top 8 kept | Each method misses things the other finds |
| Exact facts | Counts and timelines come from the tables, not from the language model | Language models count badly |
| Answer | The model reads the records and facts, and cites `[S1]`, `[S2]` | Every claim can be traced |

New records can be added while the app runs: `POST /api/ingest`, then `python -m medrag watch` updates the index and the
app switches to it.

## 3. Advanced RAG, step by step

```mermaid
flowchart TD
    subgraph Prepare
      D1[COVID-QA, NFCorpus, BioASQ<br>arag/data.py] --> D2[Fix text, remove duplicates, validate]
      D2 --> D3[Large pieces up to 1,024 tokens<br>small pieces of about 200<br>arag/chunking.py]
      D3 --> D4[BGE-M3 vectors in Qdrant<br>arag/store.py]
    end
    subgraph Answer
      Q[Question] --> S[Search small pieces three ways<br>and re-rank the best 30<br>arag/retrieve.py]
      D4 --> S
      S --> G[Model reads the 5 best large pieces<br>copies quotes, then answers<br>arag/answer.py]
      G --> V{Quotes and numbers<br>found in the source?}
      V -- yes --> A[Show answer and quotes]
      V -- "no, first time" --> R[Reword the question] --> S
      V -- "no, second time" --> N[Not found in the documents]
    end
```

| Step | What happens | Why |
|---|---|---|
| Load and clean | Repairs broken characters, removes hidden ones and near-duplicates, checks the format | 31,707 clean documents |
| Two-level chunks | Small pieces are searched; the larger piece around them is read by the model | Precise search, but enough context. The right evidence is in the top 5 for 74% instead of 64% of questions |
| Vectors | BGE-M3 gives a meaning vector and learned keyword weights | One model, two kinds of search |
| Search | Meaning + learned keywords + classic keywords (BM25), combined by rank, then MedCPT re-ranks | See the report, section 4 |
| Answer | The model must copy quotes before it answers | It has to look for evidence first |
| Check | Ordinary code compares each quote with its source, and each number in the answer with the quotes | The check cannot be talked round |
| Retry or refuse | One reworded search, then "Not found in the documents" | A refusal is better than a guess |

The web page starts Qdrant itself, loads the models in the background and searches all documents unless you choose one
collection.

## 4. How quality is measured

1. **Search alone:** is the right record or passage among the first results?
2. **Answers:** correct, partly correct, wrong or refused, graded by a larger model (NVIDIA Nemotron).
3. **Trick questions:** questions whose source is hidden or missing. The system should refuse.
4. **Rule for changes:** settings are chosen on separate validation questions. In Advanced RAG, test questions only
   report the final result, except for the search setups listed in the report.

Results: [REPORT.md](REPORT.md). Setup: [SETUP_GUIDE.md](SETUP_GUIDE.md).
