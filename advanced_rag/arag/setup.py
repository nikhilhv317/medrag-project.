"""First-time setup on a new computer: python -m arag setup   (safe to run again; finished steps are skipped)

Downloads what cannot be in git (Qdrant, one dataset, the models), rebuilds the documents and chunks, and loads the
ready-made search vectors from data/vectors, so no GPU is needed to prepare the 81,330 chunks.
"""
import atexit
import hashlib
import io
import os
import platform
import subprocess
import tarfile
import time
import zipfile

import httpx

from arag.config import CHUNKS, CLEAN, LLM_MODEL, OLLAMA_URL, QDRANT_URL, RAW, RERANK_MODEL, ROOT

QDRANT_RELEASE = "https://github.com/qdrant/qdrant/releases/download/v1.20.1/"
QDRANT_FILES = {  # (system, machine): (file, sha256 published by GitHub)
    ("windows", "amd64"): ("qdrant-x86_64-pc-windows-msvc.zip", "cdbcf8831a19b40785af300d10b762501fb3ff796f1a3c8d7fa142c67f76ad62"),
    ("linux", "x86_64"): ("qdrant-x86_64-unknown-linux-musl.tar.gz", "52ea6723c10f8bd7be63950f4210bd52e93a8f45e8e81347f5ec94aa918fe14f"),
    ("linux", "aarch64"): ("qdrant-aarch64-unknown-linux-musl.tar.gz", "d608764d7d8e331633cba9f953ac15270e1330b55a2ff61cd1a6748222f97355"),
    ("darwin", "arm64"): ("qdrant-aarch64-apple-darwin.tar.gz", "5deb80dfa44afea90fa27bb3fcd269e60b1e88347e769f2547a0269aadb37003"),
    ("darwin", "x86_64"): ("qdrant-x86_64-apple-darwin.tar.gz", "5f3ae5d62d476788f0c529b6f9276d5517e9c70b4707ef6374c1cceea4369597"),
}
# not in git: a few of its 147 papers have no open licence. The publisher's own copy, checked byte for byte
COVID_QA = ("https://raw.githubusercontent.com/deepset-ai/COVID-QA/master/data/question-answering/COVID-QA.json",
            "291abf17f4bc2bd343838fd8ef5debb6278bbbb61b262db1f1bd58048fff76b9")
BGE_M3_FILES = ["*.json", "pytorch_model.bin", "*.model", "sparse_linear.pt", "1_Pooling/*", "tokenizer*"]


def _download(url: str, sha256: str) -> bytes:
    r = httpx.get(url, follow_redirects=True, timeout=300)
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != sha256:
        raise RuntimeError(f"{url} is not the file this project was built with (checksum differs)")
    return r.content


def qdrant_binary():
    system = platform.system().lower()
    exe = ROOT / "bin" / ("qdrant.exe" if system == "windows" else "qdrant")
    if exe.exists():
        return exe
    key = (system, platform.machine().lower())
    if key not in QDRANT_FILES:
        raise RuntimeError(f"No ready Qdrant build for {key}. Start Qdrant 1.20.1 yourself and set QDRANT_URL.")
    name, sha = QDRANT_FILES[key]
    blob = io.BytesIO(_download(QDRANT_RELEASE + name, sha))
    exe.parent.mkdir(exist_ok=True)
    if name.endswith(".zip"):
        exe.write_bytes(zipfile.ZipFile(blob).read(exe.name))
    else:
        exe.write_bytes(tarfile.open(fileobj=blob).extractfile("qdrant").read())
        exe.chmod(0o755)
    return exe


def _healthy() -> bool:
    try:
        return httpx.get(f"{QDRANT_URL}/healthz", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def check_folder() -> None:
    """Windows limits a full path to 260 characters, and Qdrant's own files need up to about 175 of them."""
    if os.name == "nt" and len(str(ROOT)) > 80:
        raise RuntimeError(f"This folder's path is too long for Windows ({len(str(ROOT))} characters): {ROOT}\n"
                           "Move the project to a short folder such as C:\\medrag and run the setup again.")


def ensure_qdrant() -> None:
    """Use the running Qdrant, or start one that listens on this computer only and stops with this program."""
    if _healthy():
        return
    url = httpx.URL(QDRANT_URL)
    if url.host not in ("127.0.0.1", "localhost"):
        raise RuntimeError(f"Qdrant at {QDRANT_URL} does not answer")
    env = os.environ | {"QDRANT__SERVICE__HOST": "127.0.0.1", "QDRANT__SERVICE__HTTP_PORT": str(url.port or 6333),
                        "QDRANT__SERVICE__GRPC_PORT": str((url.port or 6333) + 1), "QDRANT__TELEMETRY_DISABLED": "true",
                        "QDRANT__STORAGE__STORAGE_PATH": "./qdrant_storage",
                        "QDRANT__STORAGE__SNAPSHOTS_PATH": "./qdrant_storage/snapshots"}
    with open(ROOT / "logs_qdrant.txt", "ab") as log:
        p = subprocess.Popen([str(qdrant_binary())], cwd=ROOT, env=env, stdout=log, stderr=log)
    atexit.register(lambda: (p.terminate(), p.wait(20)))
    for _ in range(120):
        if _healthy():
            return
        if p.poll() is not None:
            break
        time.sleep(1)
    raise RuntimeError("Qdrant did not start; see logs_qdrant.txt")


def _ollama() -> None:
    try:
        have = {m["name"] for m in httpx.get(f"{OLLAMA_URL}/api/tags", timeout=10).json()["models"]}
    except httpx.HTTPError:
        raise RuntimeError("Ollama is not running. Install it from https://ollama.com, start it, and run this again.") from None
    if LLM_MODEL not in have:
        subprocess.run(["ollama", "pull", LLM_MODEL], check=True)


def run(llm: bool = True) -> None:
    from huggingface_hub import snapshot_download

    from arag import answer, chunking, data

    def step(text: str) -> None:
        print(f"[setup] {text}", flush=True)

    check_folder()
    if llm:
        step(f"answer model {LLM_MODEL}")
        _ollama()
    step("search models (about 2.7 GB the first time)")
    snapshot_download("BAAI/bge-m3", allow_patterns=BGE_M3_FILES)
    snapshot_download(RERANK_MODEL)
    if not (RAW / "covid_qa.json").exists():
        step("COVID-QA dataset")
        (RAW / "covid_qa.json").write_bytes(_download(*COVID_QA))
    if not (CLEAN / "docs.parquet").exists():
        step("cleaning the documents (a few minutes)")
        data.build()
    if not (CHUNKS / "parent_chunks.parquet").exists():
        step("cutting the documents into chunks")
        docs, _ = data.load()
        chunking.save(*chunking.build(docs, "parent"), "parent")
    step("vector database")
    ensure_qdrant()
    answer.resources()
    step("ready. Start the web page with: python -m arag web")
