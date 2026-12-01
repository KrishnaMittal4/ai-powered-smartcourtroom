"""Shared Source Traceability & Provenance Model for LEXAI.

Normalizes source references across Case Intelligence, Evidence Graph,
Timeline, Contradictions, Evidence Matrix, Evidence Gaps, and Statutory
Transitions without ever fabricating missing page numbers or passages.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def make_provenance(
    *,
    document_id: Optional[str] = None,
    document_name: Optional[str] = None,
    source_file: Optional[str] = None,
    page_number: Any = None,
    chunk_id: Optional[str] = None,
    passage: Optional[str] = None,
    citation_id: Optional[str] = None,
    confidence: Optional[float] = None,
) -> Dict[str, Any]:
    """Create a normalized provenance record preserving only genuinely known fields."""
    doc_name = str(document_name or source_file or "").strip() or None
    try:
        pg = int(page_number) if page_number not in (None, "", "?") else None
        if pg is not None and pg < 1:
            pg = None
    except (TypeError, ValueError):
        pg = None

    clean_passage = str(passage or "").strip()
    if len(clean_passage) > 500:
        clean_passage = clean_passage[:500] + "..."

    conf: Optional[float] = None
    if confidence is not None:
        try:
            conf = round(max(0.0, min(1.0, float(confidence))), 3)
        except (TypeError, ValueError):
            conf = None

    return {
        "document_id": str(document_id) if document_id else None,
        "document_name": doc_name,
        "source_file": doc_name,
        "page_number": pg,
        "page": pg,
        "chunk_id": str(chunk_id) if chunk_id else None,
        "passage": clean_passage or None,
        "citation_id": str(citation_id) if citation_id else None,
        "confidence": conf,
    }


def resolve_doc_id(doc_name: Optional[str], docs: Optional[List[Dict[str, Any]]]) -> Optional[str]:
    """Match a source filename to an owned document_id in the case."""
    if not doc_name or not docs:
        return None
    target = doc_name.strip().lower()
    for d in docs:
        name = str(d.get("name") or "").strip().lower()
        if name == target or target in name or name in target:
            return str(d.get("id"))
    return None


def enrich_provenance(
    raw: Dict[str, Any],
    docs: Optional[List[Dict[str, Any]]] = None,
    *,
    default_passage_keys: tuple[str, ...] = ("passage", "source_text", "summary", "fact", "event", "explanation"),
) -> Dict[str, Any]:
    """Extract normalized provenance from any intelligence/graph/timeline item."""
    doc_name = raw.get("document_name") or raw.get("source_document") or raw.get("source_file")
    doc_id = raw.get("document_id") or resolve_doc_id(doc_name, docs)
    pg = raw.get("page_number") if raw.get("page_number") is not None else raw.get("page")
    passage = None
    for k in default_passage_keys:
        if raw.get(k):
            passage = str(raw[k])
            break
    return make_provenance(
        document_id=doc_id,
        document_name=doc_name,
        page_number=pg,
        chunk_id=raw.get("chunk_id"),
        passage=passage,
        citation_id=raw.get("citation_id"),
        confidence=raw.get("confidence"),
    )
