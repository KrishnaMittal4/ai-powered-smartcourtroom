"""
Persistent Evaluation Caches (Embeddings, FAISS Index, and Public Reranker Scores).

Strictly isolated to the PUBLIC RESEARCH BENCHMARK. Never used for private user cases.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import faiss
import numpy as np

from evaluation_framework.corpus_manager import EVAL_DATA_DIR

CACHE_ROOT = EVAL_DATA_DIR / "cache"


def compute_corpus_hash(chunks: List[Dict[str, Any]]) -> str:
    h = hashlib.sha256()
    for ch in chunks:
        h.update(str(ch.get("chunk_id", "")).encode("utf-8"))
        h.update(str(ch.get("text", "")).encode("utf-8"))
    return h.hexdigest()[:16]


def make_embedding_cache_key(
    corpus_hash: str,
    embed_model_name: str,
    chunk_size: int = 180,
    chunk_overlap: int = 40,
) -> str:
    raw = f"{corpus_hash}|{embed_model_name}|{chunk_size}|{chunk_overlap}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class PersistentEmbeddingAndFaissCache:
    """Persists chunk embeddings (.npy), chunk_ids, metadata, and FAISS index."""

    def __init__(self, cache_root: Path = CACHE_ROOT):
        self.base_dir = cache_root / "embeddings"
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _entry_dir(self, key: str) -> Path:
        return self.base_dir / key

    def load(
        self, key: str, expected_chunk_ids: List[str]
    ) -> Optional[Tuple[np.ndarray, faiss.Index, Dict[str, Any]]]:
        d = self._entry_dir(key)
        emb_path = d / "embeddings.npy"
        idx_path = d / "index.faiss"
        meta_path = d / "meta.json"
        if not (emb_path.exists() and idx_path.exists() and meta_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("chunk_ids") != expected_chunk_ids:
                return None
            vecs = np.load(str(emb_path))
            index = faiss.read_index(str(idx_path))
            return vecs, index, meta
        except Exception:
            return None

    def save(
        self,
        key: str,
        vecs: np.ndarray,
        index: faiss.Index,
        chunk_ids: List[str],
        metadata: Dict[str, Any],
    ) -> Path:
        d = self._entry_dir(key)
        d.mkdir(parents=True, exist_ok=True)
        np.save(str(d / "embeddings.npy"), vecs)
        faiss.write_index(index, str(d / "index.faiss"))
        meta = {**metadata, "chunk_ids": chunk_ids}
        (d / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return d


class RerankerScoreCache:
    """Public-benchmark-only CrossEncoder score cache keyed by (query_hash, chunk_id, model)."""

    def __init__(self, model_name: str, cache_root: Path = CACHE_ROOT):
        self.model_name = model_name
        self.cache_dir = cache_root / "reranker"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        safe_name = hashlib.sha256(model_name.encode("utf-8")).hexdigest()[:12]
        self.path = self.cache_dir / f"scores_{safe_name}.json"
        self._scores: Dict[str, float] = {}
        if self.path.exists():
            try:
                self._scores = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                self._scores = {}

    @staticmethod
    def _key(query: str, chunk_id: str, model_name: str) -> str:
        qh = hashlib.sha256(query.strip().lower().encode("utf-8")).hexdigest()[:16]
        return f"{qh}|{chunk_id}|{model_name}"

    def get(self, query: str, chunk_id: str) -> Optional[float]:
        return self._scores.get(self._key(query, chunk_id, self.model_name))

    def put_many(self, query: str, items: List[Tuple[str, float]]) -> None:
        for chunk_id, score in items:
            self._scores[self._key(query, chunk_id, self.model_name)] = float(score)

    def flush(self) -> None:
        self.path.write_text(json.dumps(self._scores), encoding="utf-8")
