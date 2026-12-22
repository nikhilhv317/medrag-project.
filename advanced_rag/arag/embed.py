"""Embedding models. All run locally on the GPU (fp16) and return L2-normalised dense vectors.

bge-small : BAAI/bge-small-en-v1.5, 384-d (MedRAG's model; the baseline)
bge-m3    : BAAI/bge-m3, 1024-d dense + learned sparse token weights from the same forward pass
qwen3-emb : Qwen/Qwen3-Embedding-0.6B, 1024-d, instruction-prompted queries
"""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import snapshot_download

# ARAG_DEVICE=cpu keeps the GPU free for the LLM while answering (one query at a time is fast on CPU)
DEVICE = os.getenv("ARAG_DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu")
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32
BATCH = 64  # fits a 6 GB GPU with 512-token inputs in fp16


@dataclass
class Encoded:
    dense: np.ndarray                              # (n, dim), float32, unit length
    sparse: list[dict[int, float]] | None = None   # token id -> weight, BGE-M3 only


class Embedder:
    name: str
    dim: int
    has_sparse = False

    def encode_docs(self, texts: list[str]) -> Encoded: ...
    def encode_queries(self, texts: list[str]) -> Encoded: ...


class STEmbedder(Embedder):
    """sentence-transformers models; queries get the model's retrieval instruction."""

    def __init__(self, name: str, model_id: str, query_prompt: str | None = None, prompt_name: str | None = None):
        from sentence_transformers import SentenceTransformer
        self.name = name
        self.model = SentenceTransformer(model_id, device=DEVICE, model_kwargs={"torch_dtype": DTYPE})
        self.model.max_seq_length = 512
        self.dim = self.model.get_sentence_embedding_dimension()
        self.query_prompt, self.prompt_name = query_prompt, prompt_name

    def _enc(self, texts, **kw) -> Encoded:
        v = self.model.encode(texts, batch_size=BATCH, normalize_embeddings=True, convert_to_numpy=True,
                              show_progress_bar=False, **kw)
        return Encoded(v.astype(np.float32))

    def encode_docs(self, texts):
        return self._enc(texts)

    def encode_queries(self, texts):
        if self.prompt_name:
            return self._enc(texts, prompt_name=self.prompt_name)
        return self._enc(texts, prompt=self.query_prompt) if self.query_prompt else self._enc(texts)


class BGEM3(Embedder):
    """Dense = normalised [CLS]; sparse = ReLU(linear(token states)), max weight per token id,
    special tokens dropped (the same recipe as BAAI's FlagEmbedding, without that dependency)."""
    name, dim, has_sparse = "bge-m3", 1024, True

    def __init__(self, max_len: int = 512):
        from transformers import AutoModel, AutoTokenizer
        path = Path(snapshot_download("BAAI/bge-m3", local_files_only=True, allow_patterns=[
            "*.json", "pytorch_model.bin", "*.model", "sparse_linear.pt", "1_Pooling/*", "tokenizer*"]))
        self.tok = AutoTokenizer.from_pretrained(path)
        self.model = AutoModel.from_pretrained(path, dtype=DTYPE).to(DEVICE).eval()
        self.sparse_linear = torch.nn.Linear(self.dim, 1)
        self.sparse_linear.load_state_dict(torch.load(path / "sparse_linear.pt", map_location="cpu", weights_only=True))
        self.sparse_linear = self.sparse_linear.to(DEVICE, DTYPE).eval()
        self.skip = {self.tok.cls_token_id, self.tok.eos_token_id, self.tok.pad_token_id, self.tok.unk_token_id}
        self.max_len = max_len

    @torch.inference_mode()
    def _enc(self, texts: list[str]) -> Encoded:
        order = np.argsort([-len(t) for t in texts])  # similar lengths per batch = less padding
        dense = np.zeros((len(texts), self.dim), dtype=np.float32)
        sparse: list[dict[int, float]] = [{} for _ in texts]
        for b in range(0, len(texts), BATCH):
            idx = order[b:b + BATCH]
            enc = self.tok([texts[i] for i in idx], padding=True, truncation=True, max_length=self.max_len,
                           return_tensors="pt").to(DEVICE)
            h = self.model(**enc).last_hidden_state
            d = torch.nn.functional.normalize(h[:, 0].float(), dim=-1)
            w = torch.relu(self.sparse_linear(h)).squeeze(-1).float()
            dense[idx] = d.cpu().numpy()
            ids, w = enc["input_ids"].cpu().numpy(), w.cpu().numpy()
            for row, i in enumerate(idx):
                out: dict[int, float] = {}
                for t, x in zip(ids[row], w[row]):
                    if x > 0 and t not in self.skip and x > out.get(int(t), 0.0):
                        out[int(t)] = float(x)
                sparse[i] = out
        return Encoded(dense, sparse)

    def encode_docs(self, texts):
        return self._enc(texts)

    def encode_queries(self, texts):
        return self._enc(texts)  # BGE-M3 needs no query instruction


@lru_cache(maxsize=1)
def get(name: str) -> Embedder:
    """One model in memory at a time (6 GB GPU)."""
    torch.cuda.empty_cache()
    if name == "bge-small":
        return STEmbedder(name, "BAAI/bge-small-en-v1.5",
                          query_prompt="Represent this sentence for searching relevant passages: ")
    if name == "bge-m3":
        return BGEM3()
    if name == "qwen3-emb":
        return STEmbedder(name, "Qwen/Qwen3-Embedding-0.6B", prompt_name="query")
    raise ValueError(name)
