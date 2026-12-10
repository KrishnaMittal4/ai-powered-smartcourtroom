"""Deterministic query classification and retrieval-strategy selection."""
from __future__ import annotations

import re
from typing import Any


_SECTION_PATTERN = re.compile(
    r"\b(section|article|rule|order)\s+\d+[a-z]?(?:\(\d+\))?\b|§\s*\d+",
    re.IGNORECASE,
)
_LEGAL_TERMS = (
    "burden of proof",
    "natural justice",
    "benefit of doubt",
    "circumstantial evidence",
    "specific performance",
    "vicarious liability",
    "statutory notice",
    "criminal breach of trust",
)


def classify_query(query: str) -> dict[str, str]:
    text = (query or "").strip()
    lowered = text.lower()
    words = re.findall(r"\b[\w'-]+\b", text)

    if _SECTION_PATTERN.search(text):
        query_type = "exact_section"
    elif len(words) >= 18 and sum(lowered.count(term) for term in (" and ", " or ", " with ")) >= 1:
        query_type = "multi_concept"
    elif any(term in lowered for term in _LEGAL_TERMS):
        query_type = "legal_terminology"
    elif any(term in lowered for term in ("facts", "evidence", "who", "when", "what happened")):
        query_type = "case_factual"
    else:
        query_type = "semantic_paraphrase"

    difficulty = "hard" if len(words) >= 24 or query_type == "multi_concept" else (
        "easy" if len(words) <= 8 else "medium"
    )
    return {"query_type": query_type, "difficulty": difficulty}


class AdaptiveQueryRouter:
    """Select a retrieval strategy using query shape and available components."""

    def route(
        self,
        query: str,
        *,
        reranker_available: bool,
        dense_available: bool,
    ) -> dict[str, Any]:
        classification = classify_query(query)
        if not dense_available or classification["query_type"] == "exact_section":
            strategy = "bm25"
        elif reranker_available and classification["difficulty"] == "hard":
            strategy = "hybrid_reranked"
        else:
            strategy = "hybrid_rrf"
        return {
            **classification,
            "selected_strategy": strategy,
            "reason": f"{classification['query_type']} query classified as {classification['difficulty']}",
        }


def detect_device() -> str:
    try:
        import torch
    except ImportError:
        return "CPU"
    return "CUDA" if torch.cuda.is_available() else "CPU"
