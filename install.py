"""Set up both projects on a new computer (Windows, Linux or macOS). Safe to run again.

    uv run --no-project --python 3.13 install.py

Needs git, uv (https://docs.astral.sh/uv) and Ollama (https://ollama.com). About 20 GB of free disk space.
Options:  --only medrag | advanced     one project instead of both
          --skip-packages              use the Python that runs this script, install nothing into it
          --no-llm                     do not download the Ollama answer models
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(*cmd, cwd=ROOT) -> None:
    print(">", *cmd, flush=True)
    # uv normally hard-links package files from its cache; NLTK (used by LlamaIndex) refuses to open linked files
    env = os.environ | {"PYTHONUTF8": "1", "UV_LINK_MODE": "copy"}
    subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, env=env)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["medrag", "advanced"])
    ap.add_argument("--skip-packages", action="store_true")
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    if os.name != "nt":
        os.umask(0o022)  # NLTK (used by LlamaIndex) refuses package files that other accounts could change
    medrag, advanced = a.only != "advanced", a.only != "medrag"

    need = ([] if a.skip_packages else ["uv"]) + ([] if a.no_llm else ["ollama"])
    missing = [t for t in need if not shutil.which(t)]
    if missing:
        sys.exit(f"Please install first: {', '.join(missing)} (links are at the top of install.py)")

    py = sys.executable
    if not a.skip_packages:
        py = VENV_PY
        if not py.exists():
            run("uv", "venv", "--python", "3.13", ROOT / ".venv")
        # picks the PyTorch build that fits this computer's graphics card, or the CPU build
        run("uv", "pip", "install", "--python", py, "torch", "--torch-backend=auto")
        run("uv", "pip", "install", "--python", py, "-r", "requirements.txt", "-r", "advanced_rag/requirements.txt")

    env = ROOT / ".env"
    if not env.exists():  # files instead of PostgreSQL, so no database server is needed
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        env.write_text(text.replace("DATA_BACKEND=postgres", "DATA_BACKEND=parquet"), encoding="utf-8")

    if medrag:
        if not a.no_llm:
            run("ollama", "pull", "qwen2.5:3b")
        run(py, "-m", "medrag", "index")
    if advanced:
        run(py, "-m", "arag", "setup", *(["--no-llm"] if a.no_llm else []), cwd=ROOT / "advanced_rag")

    print("\nReady. Start one of these (one at a time on a small graphics card):")
    if advanced:
        print(f"  cd advanced_rag, then: {py} -m arag web                      http://127.0.0.1:8100")
    if medrag:
        print(f"  {py} -m uvicorn api:app --port 8000        http://localhost:8000")


if __name__ == "__main__":
    main()
