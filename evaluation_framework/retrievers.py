"""Controlled Retrieval Engines for Benchmark Evaluation (Phases 12-16).

Implements 4 distinct, comparable retrieval methods over the exact same chunks:
  1. BM25 (lexical baseline)
  2. FAISS (semantic vector retrieval)
  3. Hybrid RRF: RRF(d) = sum(1 / (k + rank_i(d)))
  4. Hybrid + Reranker (Cross-Encoder over top-N RRF candidates)
Plus normalized weighted fusion for Alpha tuning on the Development Set:
  HybridScore = alpha * norm(SemanticScore) + (1 - alpha) * norm(LexicalScore)
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from rag_pipeline import (
    BM25Okapi,
    build_faiss_index,
    tokenize_for_bm25,
)


class BenchmarkRetrievalEngine:
    """Self-contained, reproducible retrieval engine over a frozen chunk list."""

    def __init__(
        self,
        chunks: List[Dict[str, Any]],
        embed_model: Any,
        reranker_model: Any = None,
    ):
        self.chunks = chunks
        if embed_model is None:
            class _HashEmbedder:
                def encode(self, texts, **kwargs):
                    out = np.zeros((len(texts), 64), dtype="float32")
                    for i, t in enumerate(texts):
                        for tok in tokenize_for_bm25(str(t)):
                            out[i, hash(tok) % 64] += 1.0
                        norm = float(np.linalg.norm(out[i]))
                        if norm > 0:
                            out[i] /= norm
                    return out
            embed_model = _HashEmbedder()
        self.embed_model = embed_model
        self.reranker_model = reranker_model

        # Build BM25 index
        tokenized = [tokenize_for_bm25(c["text"]) for c in chunks]
        self.bm25 = BM25Okapi(tokenized)

        # Build FAISS index
        texts = [c["text"] for c in chunks]
        if texts:
            vecs = np.asarray(
                embed_model.encode(
                    texts,
                    batch_size=64,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                ),
                dtype="float32",
            )
            self.faiss_index = build_faiss_index(vecs)
            self.embedding_dim = int(vecs.shape[1])
        else:
            self.faiss_index = None
            self.embedding_dim = 0

    def retrieve_bm25(self, query: str, top_k: int = 10) -> Tuple[List[Dict[str, Any]], float]:
        t0 = time.perf_counter()
        tokens = tokenize_for_bm25(query)
        scores = self.bm25.get_scores(tokens)
        pos = np.where(scores > 0)[0]
        order = pos[np.argsort(scores[pos])[::-1]][:top_k] if len(pos) else []
        results = []
        for rank, idx in enumerate(order, start=1):
            ch = self.chunks[int(idx)]
            results.append({
                "rank": rank,
                "chunk_idx": int(idx),
                "chunk_id": ch["chunk_id"],
                "document_id": ch["benchmark_document_id"],
                "source_file": ch["source_file"],
                "page": ch["page"],
                "score": float(scores[idx]),
                "text": ch["text"],
            })
        return results, (time.perf_counter() - t0) * 1000.0

    def retrieve_faiss(self, query: str, top_k: int = 10) -> Tuple[List[Dict[str, Any]], float]:
        t0 = time.perf_counter()
        if self.faiss_index is None or not self.chunks:
            return [], 0.0
        qv = np.asarray(
            self.embed_model.encode([query], normalize_embeddings=True, convert_to_numpy=True),
            dtype="float32",
        )
        fetch_k = min(top_k, len(self.chunks))
        ds, di = self.faiss_index.search(qv, fetch_k)
        results = []
        for rank, (score, idx) in enumerate(zip(ds[0], di[0]), start=1):
            if int(idx) == -1:
                continue
            ch = self.chunks[int(idx)]
            results.append({
                "rank": rank,
                "chunk_idx": int(idx),
                "chunk_id": ch["chunk_id"],
                "document_id": ch["benchmark_document_id"],
                "source_file": ch["source_file"],
                "page": ch["page"],
                "score": float(score),
                "text": ch["text"],
            })
        return results, (time.perf_counter() - t0) * 1000.0

    def retrieve_hybrid_rrf(
        self,
        query: str,
        top_k: int = 10,
        *,
        rrf_k: int = 60,
        pool_size: int = 40,
    ) -> Tuple[List[Dict[str, Any]], float]:
        t0 = time.perf_counter()
        bm_rows, _ = self.retrieve_bm25(query, top_k=pool_size)
        fa_rows, _ = self.retrieve_faiss(query, top_k=pool_size)

        bm_rank = {r["chunk_idx"]: r["rank"] for r in bm_rows}
        fa_rank = {r["chunk_idx"]: r["rank"] for r in fa_rows}
        all_idxs = set(bm_rank) | set(fa_rank)

        fused = []
        for idx in all_idxs:
            r_bm = bm_rank.get(idx)
            r_fa = fa_rank.get(idx)
            rrf_score = (1.0 / (rrf_k + r_bm) if r_bm else 0.0) + (1.0 / (rrf_k + r_fa) if r_fa else 0.0)
            ch = self.chunks[idx]
            fused.append({
                "chunk_idx": idx,
                "chunk_id": ch["chunk_id"],
                "document_id": ch["benchmark_document_id"],
                "source_file": ch["source_file"],
                "page": ch["page"],
                "bm25_rank": r_bm,
                "faiss_rank": r_fa,
                "rrf_score": rrf_score,
                "score": rrf_score,
                "text": ch["text"],
            })
        fused.sort(key=lambda x: x["rrf_score"], reverse=True)
        for rank, item in enumerate(fused[:top_k], start=1):
            item["rank"] = rank
        return fused[:top_k], (time.perf_counter() - t0) * 1000.0

    def retrieve_hybrid_weighted(
        self,
        query: str,
        top_k: int = 10,
        *,
        alpha: float = 0.5,
        pool_size: int = 40,
    ) -> Tuple[List[Dict[str, Any]], float]:
        """Normalized weighted fusion: alpha * SemanticScore + (1 - alpha) * LexicalScore."""
        t0 = time.perf_counter()
        bm_rows, _ = self.retrieve_bm25(query, top_k=pool_size)
        fa_rows, _ = self.retrieve_faiss(query, top_k=pool_size)

        def _norm_map(rows: List[Dict[str, Any]]) -> Dict[int, float]:
            if not rows:
                return {}
            vals = [r["score"] for r in rows]
            lo, hi = min(vals), max(vals)
            span = hi - lo
            return {
                r["chunk_idx"]: (1.0 if span < 1e-9 else (r["score"] - lo) / span)
                for r in rows
            }

        bm_norm = _norm_map(bm_rows)
        fa_norm = _norm_map(fa_rows)
        all_idxs = set(bm_norm) | set(fa_norm)

        fused = []
        for idx in all_idxs:
            s_sem = fa_norm.get(idx, 0.0)
            s_lex = bm_norm.get(idx, 0.0)
            score = alpha * s_sem + (1.0 - alpha) * s_lex
            ch = self.chunks[idx]
            fused.append({
                "chunk_idx": idx,
                "chunk_id": ch["chunk_id"],
                "document_id": ch["benchmark_document_id"],
                "source_file": ch["source_file"],
                "page": ch["page"],
                "score": float(score),
                "text": ch["text"],
            })
        fused.sort(key=lambda x: x["score"], reverse=True)
        for rank, item in enumerate(fused[:top_k], start=1):
            item["rank"] = rank
        return fused[:top_k], (time.perf_counter() - t0) * 1000.0

    def retrieve_hybrid_reranked(
        self,
        query: str,
        top_k: int = 10,
        *,
        rrf_k: int = 60,
        candidate_n: int = 20,
    ) -> Tuple[List[Dict[str, Any]], float]:
        """BM25 + FAISS -> RRF -> Candidate Top-N -> Cross-Encoder Reranker -> Final Top-K."""
        t0 = time.perf_counter()
        candidates, _ = self.retrieve_hybrid_rrf(query, top_k=candidate_n, rrf_k=rrf_k, pool_size=40)
        if not candidates or self.reranker_model is None:
            return candidates[:top_k], (time.perf_counter() - t0) * 1000.0

        pairs = [[query, c["text"]] for c in candidates]
        scores = self.reranker_model.predict(pairs)
        for c, s in zip(candidates, scores):
            c["rerank_score"] = float(s)
            c["score"] = float(s)
        candidates.sort(key=lambda x: x["rerank_score"], reverse=True)
        for rank, item in enumerate(candidates[:top_k], start=1):
            item["rank"] = rank
        return candidates[:top_k], (time.perf_counter() - t0) * 1000.0

    def retrieve_conditional_rerank(
        self,
        query: str,
        top_k: int = 10,
    ) -> Tuple[List[Dict[str, Any]], float, Dict[str, Any]]:
        """Use the cross-encoder only for difficult queries when it is available."""
        from evaluation_framework.router import classify_query

        classification = classify_query(query)
        should_rerank = self.reranker_model is not None and classification["difficulty"] == "hard"
        if should_rerank:
            results, latency = self.retrieve_hybrid_reranked(query, top_k=top_k)
        else:
            results, latency = self.retrieve_hybrid_rrf(query, top_k=top_k)
        return results, latency, {
            "reranker_executed": should_rerank,
            "query_type": classification["query_type"],
            "difficulty": classification["difficulty"],
        }
