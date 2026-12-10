"""Canonical benchmark identifier and query-field normalization."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


_DOCUMENT_ID_FIELDS = ("benchmark_document_id", "document_id", "doc_id", "id")


def get_document_id(record: Mapping[str, Any] | None) -> str:
    """Return a canonical document identifier from corpus or retrieval records."""
    if not record:
        return ""
    for field in _DOCUMENT_ID_FIELDS:
        value = record.get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _first_value(record: Mapping[str, Any], fields: tuple[str, ...]) -> Any:
    for field in fields:
        value = record.get(field)
        if value is not None and value != "":
            return value
    return None


def _as_list(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    return [str(item).strip() for item in values if item is not None and str(item).strip()]


def normalize_query(query: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy with the canonical evaluation query schema populated."""
    normalized = dict(query)
    document_id = _first_value(
        query,
        ("benchmark_document_id", "source_document_id", "source_doc_id", "document_id", "doc_id"),
    )
    relevant_documents = _first_value(query, ("relevant_document_ids", "relevant_doc_ids"))
    if relevant_documents is None:
        relevant_documents = [document_id] if document_id is not None else []

    normalized["query_id"] = str(_first_value(query, ("query_id", "id")) or "")
    normalized["query"] = str(_first_value(query, ("query", "query_text", "question")) or "")
    normalized["query_type"] = str(_first_value(query, ("query_type", "category")) or "unknown")
    normalized["benchmark_document_id"] = str(document_id or "")
    normalized["relevant_document_ids"] = _as_list(relevant_documents)
    normalized["relevant_chunk_ids"] = _as_list(
        _first_value(query, ("relevant_chunk_ids", "relevant_chunks"))
    )
    pages = _first_value(query, ("page_numbers",))
    if pages is not None and not isinstance(pages, (list, tuple, set)):
        pages = [pages]
    normalized["page_numbers"] = [
        page for page in (pages or [])
        if isinstance(page, int) and not isinstance(page, bool)
    ]
    return normalized
