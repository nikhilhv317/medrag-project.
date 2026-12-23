# MedRAG and Advanced RAG

[![tests](https://github.com/nikhilhv317/medrag-project./actions/workflows/tests.yml/badge.svg)](https://github.com/nikhilhv317/medrag-project./actions/workflows/tests.yml)

Two medical question-answering systems that run on one laptop, with local models and no paid service.

| | [MedRAG](medrag/) | [Advanced RAG](advanced_rag/) |
|---|---|---|
| Ask about | Synthetic patients, scans and medical documents | 31,707 published biomedical papers and abstracts |
| Answers with | Cited records and exact computed counts | Quotes checked word for word against the source, or a refusal |
| Built with | Own pipeline: FAISS, BM25, MedCPT, FastAPI | LlamaIndex, LangChain, LangGraph, Qdrant, BGE-M3 |
| Result | Recall@8 0.984; answers 67% correct with the local default model, 96% with Gemini 3 Flash | 56% correct, 16% wrong, 25% refused on 300 expert questions |

The two scores can't be compared: MedRAG's questions are generated from its own records.

## Run it on your computer

Install [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/getting-started/installation) and
[Ollama](https://ollama.com). You need about 20 GB of free disk space. A graphics card is optional, but answers are much
slower without one.

```
git clone https://github.com/nikhilhv317/medrag-project..git medrag
cd medrag
uv run --no-project --python 3.13 install.py
```

Then start one of the two (Windows):

```
cd advanced_rag
..\.venv\Scripts\python.exe -m arag web
```

```
.venv\Scripts\python.exe -m uvicorn api:app --port 8000
```

The first opens at http://127.0.0.1:8100. The second starts from the main folder and opens at http://localhost:8000. For
Linux, macOS, example questions and problems, see the [setup guide](docs/SETUP_GUIDE.md).

Both systems answer only from their own documents and refuse other questions.

## Documents

| Document | What it covers |
|---|---|
| [Setup and user guide](docs/SETUP_GUIDE.md) | Install, ask questions, commands, settings, problems |
| [Workflow](docs/WORKFLOW.md) | How both systems work, step by step, with diagrams |
| [Report](docs/REPORT.md) | Data, methods, results, failed experiments, limits, next steps |
| [Interview guide](docs/INTERVIEW_GUIDE.md) ([complete PDF, 112 pages](docs/MedRAG_Interview_Guide.pdf)) | How to explain the projects, with questions and answers |
| [MedRAG, end to end](END_TO_END_REPORT.md) and [code-level detail](PROJECT_REPORT.md) | Every MedRAG table, experiment and bug fix |
| [Advanced RAG report](advanced_rag/PROJECT_REPORT.md) | Every Advanced RAG table and experiment |

## Folders

| Folder | Content |
|---|---|
| `medrag/`, `api.py`, `static/` | MedRAG code and web page (`app.py` is the older Streamlit page) |
| `advanced_rag/` | Advanced RAG: code in `arag/`, web page in `static/`, scripts, tests, results |
| `data/`, `advanced_rag/data/` | Data and ready-made search vectors |
| `reports/`, `advanced_rag/reports/` | Evaluation results |
| `install.py` | Sets up both projects |
| `tests/` | MedRAG tests (43). Advanced RAG has 16 of its own |

## Limits

- Research prototypes, not medical devices. No clinical validation or security review.
- Some answers are wrong. Always check the quoted or cited source.
- Text only: no PDFs, tables or images yet.
- Patients are synthetic. Never load real patient data without the legal agreements it needs.

## Licence

Code: MIT, see [LICENSE](LICENSE). Data keeps its own terms: Open-i is CC BY-NC-ND 4.0 (non-commercial), NFCorpus CC BY-SA
4.0, BioASQ mini CC BY 2.5, and MTSamples is for research and testing only. Sources are listed in the
[setup guide](docs/SETUP_GUIDE.md#7-where-the-data-comes-from).
