"""
Canonical Identifier Schema & Compatibility Adapters for SmartCourtroom Evaluation.

Canonical keys:
  - benchmark_document_id
  - chunk_id
  - query_id
  - relevant_document_ids
  - relevant_chunk_ids
"""

from __future__ import annotations

from typing import Any, Dict, List


def get_document_id(obj: Dict[str, Any]) -> str:
    """Extract canonical benchmark_document_id from any document, chunk, or result dict."""
    return str(
        obj.get("benchmark_document_id")
        or obj.get("source_document_id")
        or obj.get("source_doc_id")
        or obj.get("document_id")
        or obj.get("doc_id")
        or ""
    )


def normalize_chunk(chunk: Dict[str, Any]) -> Dict[str, Any]:
    doc_id = get_document_id(chunk)
    out = dict(chunk)
    out["benchmark_document_id"] = doc_id
    out["chunk_id"] = str(chunk.get("chunk_id", ""))
    return out


def normalize_query(query: Dict[str, Any]) -> Dict[str, Any]:
    doc_id = get_document_id(query)
    rel_docs = query.get("relevant_document_ids") or query.get("relevant_doc_ids") or ([doc_id] if doc_id else [])
    rel_chunks = query.get("relevant_chunk_ids") or []
    out = dict(query)
    out["query_id"] = str(query.get("query_id", ""))
    out["benchmark_document_id"] = doc_id
    out["relevant_document_ids"] = [str(x) for x in rel_docs if x]
    out["relevant_chunk_ids"] = [str(x) for x in rel_chunks if x]
    return out


def normalize_result(res: Dict[str, Any]) -> Dict[str, Any]:
    doc_id = get_document_id(res)
    out = dict(res)
    out["benchmark_document_id"] = doc_id
    out["chunk_id"] = str(res.get("chunk_id", ""))
    return out
