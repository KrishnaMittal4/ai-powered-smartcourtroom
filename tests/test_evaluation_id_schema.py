from evaluation_framework.id_schema import get_document_id, normalize_query


def test_get_document_id_supports_corpus_and_retriever_records():
    assert get_document_id({"benchmark_document_id": "doc-1"}) == "doc-1"
    assert get_document_id({"document_id": "doc-2"}) == "doc-2"
    assert get_document_id({"doc_id": "doc-3"}) == "doc-3"
    assert get_document_id({}) == ""


def test_normalize_query_maps_legacy_fields_without_mutating_input():
    raw = {
        "id": "q-1",
        "question": "Find the holding",
        "category": "case_factual",
        "source_doc_id": "doc-1",
        "relevant_doc_ids": ["doc-1"],
        "relevant_chunk_ids": ["chunk-1"],
        "page_numbers": [2],
    }

    normalized = normalize_query(raw)

    assert normalized["query_id"] == "q-1"
    assert normalized["query"] == "Find the holding"
    assert normalized["query_type"] == "case_factual"
    assert normalized["benchmark_document_id"] == "doc-1"
    assert normalized["relevant_document_ids"] == ["doc-1"]
    assert normalized["relevant_chunk_ids"] == ["chunk-1"]
    assert normalized["page_numbers"] == [2]
    assert "benchmark_document_id" not in raw
