"""Paths and settings. Everything runs locally; only the evaluation judge may call a remote API."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
CLEAN = DATA / "clean"
CHUNKS = DATA / "chunks"
REPORTS = ROOT / "reports"

# Keys stay in a git-ignored .env: this project's own, else the MedRAG one.
for env in (ROOT / ".env", ROOT.parent / ".env", ROOT.parent / "medrag_transfer" / ".env"):
    if env.exists():
        load_dotenv(env, override=False)
        break

QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
LLM_MODEL = os.getenv("ARAG_LLM", "qwen3.5:4b")
LLM_CTX = int(os.getenv("ARAG_LLM_CTX", "8192"))
RERANK_MODEL = os.getenv("ARAG_RERANKER", "ncbi/MedCPT-Cross-Encoder")
JUDGE_MODEL = os.getenv("ARAG_JUDGE", "nvidia/nemotron-3.5-super-vl-120b-a12b")
JUDGE_URL = os.getenv("ARAG_JUDGE_URL", "https://integrate.api.nvidia.com/v1")
SEED = 7

DATASETS = ("covidqa", "nfcorpus", "bioasq")
