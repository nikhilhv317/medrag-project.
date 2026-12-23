"""Small web page for asking questions: python -m arag web  ->  http://127.0.0.1:8100
For this computer only (it has no login), and one question at a time (one GPU)."""
import logging
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from arag import answer, chunking, data
from arag.config import ROOT

log = logging.getLogger("arag.web")
gpu = threading.Lock()


def warm_up() -> None:
    """Load every model before the first question. A question asked meanwhile waits for the lock."""
    with gpu:
        try:
            library()
            answer.ask("What is a coronavirus?", "all", graph=graph())
            log.warning("models loaded, ready for questions")
        except Exception:
            log.exception("loading failed; check that Ollama and Qdrant are running")


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=warm_up, daemon=True).start()
    yield


app = FastAPI(title="Advanced RAG", lifespan=lifespan)
# other websites must not be able to reach the page through a DNS name that points to 127.0.0.1
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    dataset: Literal["all", "covidqa", "bioasq", "nfcorpus"] = "all"


@lru_cache(maxsize=1)
def graph():
    return answer.build_graph()


@lru_cache(maxsize=1)
def library() -> tuple[dict, dict]:
    """Passage text by parent id, and title / link by document id."""
    docs, _ = data.load()
    _, parents = chunking.load("parent")
    meta = {d.doc_id: {"title": d.title or d.doc_id, "url": d.url or ""} for d in docs.itertuples()}
    return chunking.parent_text(parents, docs), meta


@app.get("/")
def page() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.post("/api/ask")
def ask(q: Question) -> dict:
    if not gpu.acquire(timeout=300):
        raise HTTPException(503, "Another question is still running. Please try again in a moment.")
    try:
        r = answer.ask(q.question.strip(), q.dataset, graph=graph())
    except Exception:
        log.exception("question failed")
        raise HTTPException(503, "The answer could not be produced. Check that Ollama and Qdrant are running.") from None
    finally:
        gpu.release()
    text, meta = library()
    cited = {x["parent_id"] for x in r["quotes"]}
    r["passages"] = [{"parent_id": p, "text": text[p], "cited": p in cited, **meta[p.split("#")[0]]}
                     for p in r["passages"]]
    return r
