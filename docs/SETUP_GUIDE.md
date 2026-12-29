# Setup and user guide

How to run both projects on another computer. The setup was tested on Windows from a clean copy of this repository. On
GitHub, each project was also installed on an empty Linux machine and asked a question. That check is started by hand:
[results](https://github.com/nikhilhv317/medrag-project./actions/workflows/fresh-install.yml).

## 1. What you need

| | Minimum | Better |
|---|---|---|
| System | Windows 10/11, Linux or macOS | Windows 11 |
| Memory | 16 GB | 16 GB or more |
| Free disk | 20 GB | 30 GB |
| Graphics card | None (answers are much slower) | NVIDIA with 6 GB or more |
| Internet | For setup only | |

Install three free programs first:

1. **Git**: https://git-scm.com
2. **uv** (installs Python for you): https://docs.astral.sh/uv/getting-started/installation
3. **Ollama** (runs the language models): https://ollama.com. Leave it running.

No API key, database server or paid account is needed to ask questions.

## 2. Install

On Windows, use a short folder such as `C:\projects`; very long paths don't work. Run these one at a time:

```
git clone https://github.com/nikhilhv317/medrag-project..git medrag
cd medrag
uv run --no-project --python 3.13 install.py
```

The address really has two dots before `git`. `install.py` can be run again if the internet connection drops; finished
steps are quick. It:

1. creates one Python environment in `.venv` and installs all packages
2. writes a `.env` file with settings that need no database server
3. downloads the models (about 9 GB)
4. builds both search indexes from the ready-made vectors in this repository

To install one project only, add `--only medrag` or `--only advanced`.

## 3. Ask questions

Start one app at a time on a small graphics card.

**Advanced RAG (research papers), Windows:**

```
cd advanced_rag
..\.venv\Scripts\python.exe -m arag web
```

Open http://127.0.0.1:8100. On Linux or macOS use `../.venv/bin/python -m arag web`.

**MedRAG (patients and scans), Windows, from the main folder:**

```
.venv\Scripts\python.exe -m uvicorn api:app --port 8000
```

Open http://localhost:8000. Stop either app with Ctrl+C.

### Questions that work

| App | Try |
|---|---|
| Advanced RAG | Where is NTCP located in the body? |
| | How is the nutrient-rich food index created? |
| | Which gene is mutated in cystic fibrosis? |
| MedRAG | How many stat MRI studies were performed in 2023? |
| | What was the most recent imaging study for MRN0000042? |

### What to expect

- **They answer only from their documents.** General questions, such as sports or news, get "not found". That is
  intended.
- **Specific questions work best.** "What is diabetes?" gives a weak answer, because research papers rarely define basic
  terms.
- **Advanced RAG, wrong or missing answer?** Choose the matching collection under "Documents". This helps most for virus
  papers.
- **Always read the quote.** It is real text, but it may not fully answer your question.
- **This is not medical advice.**

## 4. Commands

Run with the Python in `.venv`.

| Task | Folder | Command |
|---|---|---|
| Ask in the terminal | `advanced_rag` | `python -m arag ask "your question"` |
| Search one collection | `advanced_rag` | `python -m arag ask "..." --dataset nfcorpus` (or `covidqa`, `bioasq`) |
| Compare search setups | `advanced_rag` | `python -m arag bench p5 p7 --split val` |
| Evaluate answers | `advanced_rag` | `python -m arag answers myrun` |
| Ask in the terminal | main | `python -m medrag ask "your question"` |
| Rebuild all data | main | `python -m medrag pipeline --patients 20000` |
| Update the index while the app runs | main | `python -m medrag watch --interval 30` |
| Evaluate | main | `python -m medrag eval --judge` |
| Add a user with a role | main | `python -m medrag user --help` |
| Tests | either | `python -m pytest -q` |

Evaluating answers needs a judge model: put `NVIDIA_API_KEY=...` in `.env`. Never commit that file.

## 5. Useful settings (`.env` in the main folder)

| Setting | Meaning |
|---|---|
| `LLM_PROVIDER`, `LLM_MODEL` | MedRAG's answer model. Local: `ollama`, `qwen2.5:3b`. Cloud: `gemini`, `nvidia`, `openai`, `anthropic`, `groq`, `openrouter`, `bedrock` |
| `DATA_BACKEND` | `parquet` (files, set by the installer) or `postgres` |
| `USERS_FILE` | Turns on sign-in and roles in MedRAG |
| `PHI_CLOUD` | What happens to patient identifiers before cloud calls: `pseudonymize` (default), `block`, `allow` |
| `ARAG_LLM` | Advanced RAG's answer model (default `qwen3.5:4b`) |
| `ARAG_KEEP_ALIVE` | How long the model stays in memory (default `30m`) |

A cloud model receives the question and the records found. Use only synthetic or public data with it.

## 6. Problems

| You see | Do this |
|---|---|
| "Ollama is not running" | Start Ollama, then run the command again |
| "Qdrant did not start" | Look in `advanced_rag/logs_qdrant.txt`; another program may be using port 6333 |
| "The answer could not be produced" | Check that Ollama is running, then restart the page |
| The first answer is slow | The models are still loading. Wait about a minute |
| Every answer is slow | Without an NVIDIA card the model runs on the processor. On a laptop, plug in the charger |
| Out of graphics memory | Close other apps and run only one of the two projects |
| "checksum differs" | The file at the source has changed. Setup stops on purpose; report it |

## 7. Where the data comes from

| Data | In this repository | Original |
|---|---|---|
| Synthetic patients | Yes | Made by `python -m medrag generate` |
| Open-i chest X-ray reports | Yes, CC BY-NC-ND 4.0 | https://openi.nlm.nih.gov |
| MTSamples | Yes, research and testing only | https://mtsamples.com |
| COVID-QA | **No**, downloaded by the setup | https://github.com/deepset-ai/COVID-QA |
| NFCorpus | Yes, CC BY-SA 4.0 | https://huggingface.co/datasets/BeIR/nfcorpus |
| BioASQ mini | Yes, CC BY 2.5 | https://huggingface.co/datasets/rag-datasets/rag-mini-bioasq |
| Search vectors | Yes, `data/vectors/` in both projects | Made by this project |

Models are downloaded from [Ollama](https://ollama.com/library) (`qwen3.5:4b`, `qwen2.5:3b`) and Hugging Face
(`BAAI/bge-m3`, `BAAI/bge-small-en-v1.5`, `ncbi/MedCPT-Cross-Encoder`).
