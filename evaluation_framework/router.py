"""
Adaptive Query Router, BM25-FAISS Agreement Signal, Conditional Reranking Policy,
and GPU/CPU-Aware Model Lifecycle Registry.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from evaluation_framework.id_schema import get_document_id


def detect_device() -> str:
    """Detect CUDA if available, otherwise CPU (never requires GPU)."""
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


class ModelRegistry:
    """Process-level singleton cache for embedding and reranker models."""

    _embedders: Dict[str, Any] = {}
    _rerankers: Dict[str, Any] = {}

    @classmethod
    def get_embedder(cls, model_name: str = "BAAI/bge-base-en-v1.5", device: Optional[str] = None) -> Any:
        dev = device or detect_device()
        key = f"{model_name}|{dev}"
        if key not in cls._embedders:
            from sentence_transformers import SentenceTransformer

            cls._embedders[key] = SentenceTransformer(model_name, device=dev)
        return cls._embedders[key]

    @classmethod
    def get_reranker(cls, model_name: str = "BAAI/bge-reranker-base", device: Optional[str] = None) -> Any:
        dev = device or detect_device()
        key = f"{model_name}|{dev}"
        if key not in cls._rerankers:
            from sentence_transformers import CrossEncoder

            cls._rerankers[key] = CrossEncoder(model_name, device=dev)
        return cls._rerankers[key]


_SECTION_RE = re.compile(r"\b(section|sec\.|s\.|article|art\.|rule|order)\s+\d+[a-z0-9\-()]*", re.I)
_TERM_RE = re.compile(
    r"\b(ratio decidendi|obiter dicta|res judicata|ultra vires|mens rea|actus reus|"
    r"habeas corpus|mandamus|certiorari|locus standi|prima facie|estoppel|novation|"
    r"bail|acquittal|dishonour|limitation|jurisdiction|injunction)\b",
    re.I,
)


def classify_query(query: str) -> Dict[str, str]:
    """Classify query into category and difficulty (EASY / MEDIUM / HARD)."""
    q = (query or "").strip()
    words = q.split()
    n_words = len(words)
    has_section = bool(_SECTION_RE.search(q))
    has_term = bool(_TERM_RE.search(q))
    has_multi = (" and " in q.lower() or " versus " in q.lower() or " vs " in q.lower() or q.count(",") >= 2)

    if has_section and not has_multi:
        qtype = "exact_section"
    elif has_multi or n_words >= 18:
        qtype = "multi_concept"
    elif has_term:
        qtype = "legal_terminology"
    elif any(w in q.lower() for w in ("when", "who", "date", "amount", "filed", "ordered", "facts")):
        qtype = "factual"
    else:
        qtype = "semantic"

    if qtype in {"exact_section", "legal_terminology"} and n_words <= 10:
        difficulty = "EASY"
    elif qtype == "multi_concept" or n_words >= 16:
        difficulty = "HARD"
    else:
        difficulty = "MEDIUM"

    return {"query_type": qtype, "difficulty": difficulty}


def compute_bm25_faiss_agreement(
    bm25_results: List[Dict[str, Any]],
    faiss_results: List[Dict[str, Any]],
    top_k: int = 5,
) -> Dict[str, float]:
    """Compute overlap and rank-agreement signals between BM25 and FAISS."""
    b_top = bm25_results[:top_k]
    f_top = faiss_results[:top_k]
    if not b_top or not f_top:
        return {
            "top_k_overlap": 0.0,
            "rank_agreement": 0.0,
            "reciprocal_rank_agreement": 0.0,
            "source_agreement": 0.0,
        }

    b_chunks = [str(r.get("chunk_id", "")) for r in b_top]
    f_chunks = [str(r.get("chunk_id", "")) for r in f_top]
    overlap_chunks = set(b_chunks) & set(f_chunks)
    top_k_overlap = len(overlap_chunks) / max(top_k, 1)

    exact_rank_matches = sum(1 for bc, fc in zip(b_chunks, f_chunks) if bc and bc == fc)
    rank_agreement = exact_rank_matches / max(top_k, 1)

    rr_sum = 0.0
    for cid in overlap_chunks:
        rb = b_chunks.index(cid) + 1
        rf = f_chunks.index(cid) + 1
        rr_sum += 1.0 / max(rb, rf)
    reciprocal_rank_agreement = min(1.0, rr_sum / max(len(overlap_chunks), 1)) if overlap_chunks else 0.0

    b_docs = {get_document_id(r) for r in b_top if get_document_id(r)}
    f_docs = {get_document_id(r) for r in f_top if get_document_id(r)}
    source_agreement = len(b_docs & f_docs) / max(len(b_docs | f_docs), 1)

    return {
        "top_k_overlap": round(top_k_overlap, 4),
        "rank_agreement": round(rank_agreement, 4),
        "reciprocal_rank_agreement": round(reciprocal_rank_agreement, 4),
        "source_agreement": round(source_agreement, 4),
    }


def should_rerank(
    query_info: Dict[str, str],
    agreement: Dict[str, float],
    rrf_results: List[Dict[str, Any]],
    *,
    overlap_threshold: float = 0.4,
    margin_threshold: float = 0.005,
    reranker_available: bool = True,
) -> Tuple[bool, str]:
    """Conditional reranking policy: skip reranker when BM25+FAISS strongly agree on EASY queries."""
    if not reranker_available:
        return False, "reranker_unavailable"

    difficulty = query_info.get("difficulty", "MEDIUM")
    overlap = agreement.get("top_k_overlap", 0.0)
    top1_score = float(rrf_results[0].get("score", 0.0)) if len(rrf_results) >= 1 else 0.0
    top2_score = float(rrf_results[1].get("score", 0.0)) if len(rrf_results) >= 2 else 0.0
    margin = top1_score - top2_score

    if difficulty == "EASY" and overlap >= overlap_threshold and margin >= margin_threshold:
        return False, f"easy_high_agreement(overlap={overlap:.2f},margin={margin:.4f})"
    if difficulty == "HARD":
        return True, "hard_query_requires_rerank"
    if overlap < overlap_threshold:
        return True, f"low_bm25_faiss_agreement(overlap={overlap:.2f})"
    if margin < margin_threshold:
        return True, f"ambiguous_rrf_margin(margin={margin:.4f})"
    return False, f"sufficient_rrf_confidence(overlap={overlap:.2f},margin={margin:.4f})"


class AdaptiveQueryRouter:
    """Routes queries to BM25, FAISS, Hybrid RRF, or Hybrid + Reranker with explainable reasons."""

    def route(
        self,
        query: str,
        *,
        reranker_available: bool = True,
        dense_available: bool = True,
    ) -> Dict[str, Any]:
        info = classify_query(query)
        qtype = info["query_type"]
        difficulty = info["difficulty"]

        if not dense_available:
            return {
                "query_type": qtype,
                "difficulty": difficulty,
                "selected_strategy": "bm25",
                "reason": "dense_embeddings_unavailable",
                "reranking_required": False,
            }

        if difficulty == "HARD" or qtype == "multi_concept":
            return {
                "query_type": qtype,
                "difficulty": difficulty,
                "selected_strategy": "hybrid_reranked" if reranker_available else "hybrid_rrf",
                "reason": f"{qtype}_{difficulty.lower()}_benefits_from_hybrid_reranking",
                "reranking_required": reranker_available,
            }

        return {
            "query_type": qtype,
            "difficulty": difficulty,
            "selected_strategy": "hybrid_rrf",
            "reason": f"{qtype}_{difficulty.lower()}_routed_to_hybrid_rrf_with_conditional_rerank",
            "reranking_required": False,
        }
