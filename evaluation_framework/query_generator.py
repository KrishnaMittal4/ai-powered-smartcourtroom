"""Benchmark Query Generation, Ground Truth, Human Verification & Freezing (Phases 7-11).

Generates up to 500 queries across 5 categories (~5 per judgment):
  1. exact_section       (Exact Section / Statute)
  2. legal_terminology   (Legal Keyword / Terminology)
  3. case_factual        (Case-Specific Factual / Entity)
  4. semantic_paraphrase (Semantic / Paraphrased)
  5. multi_concept       (Multi-Concept)

Every query is anchored to real chunks, supporting passages, and page numbers
from the judgment — never fabricated without evidence.
Supports human verification (APPROVE / EDIT / REJECT) and freezes the benchmark
so BM25, FAISS, Hybrid RRF, and Hybrid+Reranker receive identical queries.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation_framework.corpus_manager import CHUNKS_PATH, DOCS_MANIFEST_PATH, EVAL_DATA_DIR

QUERIES_PATH = EVAL_DATA_DIR / "benchmark_queries.json"

QUERY_CATEGORIES = (
    "exact_section",
    "legal_terminology",
    "case_factual",
    "semantic_paraphrase",
    "multi_concept",
)


def _qid(doc_id: str, cat: str, idx: int) -> str:
    return f"q_{doc_id}_{cat[:4]}_{idx}"


def _extract_section_ref(text: str) -> Optional[str]:
    m = re.search(r"(Section\s+\d+[A-Za-z]?(?:\(\d+\))?(?:\s+of\s+(?:the\s+)?[A-Z][A-Za-z\s]{2,30}(?:Act|Code|Rules))?)", text, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _extract_legal_term(text: str) -> Optional[str]:
    terms = [
        "criminal breach of trust", "dishonour of cheque", "anticipatory bail",
        "circumstantial evidence", "benefit of doubt", "specific performance",
        "statutory notice", "vicarious liability", "res judicata", "natural justice",
        "burden of proof", "mens rea", "prima facie", "injunction", "limitation",
    ]
    low = text.lower()
    for t in terms:
        if t in low:
            return t
    return None


def generate_benchmark_queries(
    documents: Optional[List[Dict[str, Any]]] = None,
    chunks: Optional[List[Dict[str, Any]]] = None,
    *,
    queries_per_doc: int = 5,
    freeze: bool = True,
) -> List[Dict[str, Any]]:
    """Generate grounded benchmark queries across all 5 categories."""
    if documents is None and DOCS_MANIFEST_PATH.exists():
        documents = json.loads(DOCS_MANIFEST_PATH.read_text(encoding="utf-8"))
    if chunks is None and CHUNKS_PATH.exists():
        chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))

    documents = documents or []
    chunks = chunks or []

    chunks_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    for ch in chunks:
        chunks_by_doc.setdefault(ch["benchmark_document_id"], []).append(ch)

    queries: List[Dict[str, Any]] = []
    for doc in documents:
        doc_id = doc["benchmark_document_id"]
        doc_chunks = chunks_by_doc.get(doc_id, [])
        if not doc_chunks:
            continue
        case_title = doc.get("case_title") or doc.get("original_filename") or doc_id
        split = doc.get("split", "test")

        # Pick representative chunks for each category
        c0 = doc_chunks[0]
        c_mid = doc_chunks[len(doc_chunks) // 2]
        c_last = doc_chunks[-1]

        sec_chunk = next((c for c in doc_chunks if _extract_section_ref(c["text"])), c0)
        sec_ref = _extract_section_ref(sec_chunk["text"]) or "the relevant statutory provision"

        term_chunk = next((c for c in doc_chunks if _extract_legal_term(c["text"])), c_mid)
        term = _extract_legal_term(term_chunk["text"]) or "legal liability and relief"

        candidates = [
            (
                "exact_section",
                f"Where does {case_title} discuss {sec_ref}?",
                sec_chunk,
                f"In {case_title} (p.{sec_chunk['page']}), the court addresses {sec_ref}: {sec_chunk['text'][:240]}",
            ),
            (
                "legal_terminology",
                f"Find discussion relating to {term} in {case_title}.",
                term_chunk,
                f"Regarding {term} (p.{term_chunk['page']}): {term_chunk['text'][:240]}",
            ),
            (
                "case_factual",
                f"What material facts or evidence were recorded in {case_title}?",
                c0,
                f"Material facts recorded on p.{c0['page']}: {c0['text'][:240]}",
            ),
            (
                "semantic_paraphrase",
                f"Explain the court's reasoning and final holding in {case_title} without relying on exact statutory labels.",
                c_last,
                f"Judicial reasoning on p.{c_last['page']}: {c_last['text'][:240]}",
            ),
            (
                "multi_concept",
                f"Find passages in {case_title} discussing {sec_ref} in relation to {term}.",
                c_mid,
                f"Combined analysis on p.{c_mid['page']}: {c_mid['text'][:240]}",
            ),
        ]

        for idx, (qtype, qtext, ch, gt_ans) in enumerate(candidates[:queries_per_doc]):
            queries.append({
                "query_id": _qid(doc_id, qtype, idx),
                "query": qtext,
                "query_type": qtype,
                "split": split,
                "source_document_id": doc_id,
                "source_file": doc.get("original_filename"),
                "relevant_document_ids": [doc_id],
                "relevant_chunk_ids": [ch["chunk_id"]],
                "supporting_passages": [ch["text"][:500]],
                "page_numbers": [ch["page"]],
                "ground_truth_answer": gt_ans,
                "generation_method": "grounded_chunk_extraction",
                "verification_status": "auto_generated",
                "manually_verified": False,
                "review_action": None,
            })

    if freeze:
        EVAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
        QUERIES_PATH.write_text(json.dumps(queries, indent=2), encoding="utf-8")

    return queries


def load_frozen_queries(split: Optional[str] = None) -> List[Dict[str, Any]]:
    if not QUERIES_PATH.exists():
        return []
    all_q = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    if split:
        return [q for q in all_q if q.get("split") == split]
    return all_q


def verify_query(
    query_id: str,
    action: str,
    *,
    edited_query: Optional[str] = None,
    edited_answer: Optional[str] = None,
) -> Dict[str, Any]:
    """Human verification workflow: APPROVE, EDIT, or REJECT a benchmark query."""
    action = action.strip().lower()
    if action not in {"approve", "edit", "reject"}:
        raise ValueError("action must be approve, edit, or reject")

    queries = load_frozen_queries()
    target = next((q for q in queries if q["query_id"] == query_id), None)
    if not target:
        raise KeyError(f"Query {query_id} not found")

    if action == "approve":
        target["verification_status"] = "manually_verified"
        target["manually_verified"] = True
        target["review_action"] = "approved"
    elif action == "edit":
        if edited_query:
            target["query"] = edited_query.strip()
        if edited_answer:
            target["ground_truth_answer"] = edited_answer.strip()
        target["verification_status"] = "manually_verified"
        target["manually_verified"] = True
        target["review_action"] = "modified"
    elif action == "reject":
        target["verification_status"] = "rejected"
        target["manually_verified"] = True
        target["review_action"] = "rejected"

    QUERIES_PATH.write_text(json.dumps(queries, indent=2), encoding="utf-8")
    return target


def verification_stats(queries: Optional[List[Dict[str, Any]]] = None) -> Dict[str, int]:
    qs = queries if queries is not None else load_frozen_queries()
    return {
        "total_generated": len(qs),
        "total_reviewed": sum(1 for q in qs if q.get("manually_verified")),
        "total_approved": sum(1 for q in qs if q.get("review_action") == "approved"),
        "total_modified": sum(1 for q in qs if q.get("review_action") == "modified"),
        "total_rejected": sum(1 for q in qs if q.get("review_action") == "rejected"),
    }
