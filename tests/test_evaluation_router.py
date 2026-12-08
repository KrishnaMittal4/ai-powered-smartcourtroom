from evaluation_framework.router import AdaptiveQueryRouter, classify_query
from evaluation_framework.retrievers import BenchmarkRetrievalEngine


def test_query_classifier_recognizes_exact_citation_and_complexity():
    assert classify_query("What does section 420 say?") == {
        "query_type": "exact_section",
        "difficulty": "easy",
    }

    complex_query = (
        "Compare the evidence, witness credibility, and procedural history across "
        "the cases, then explain how the burden of proof affects the final judgment."
    )
    classification = classify_query(complex_query)
    assert classification["query_type"] == "multi_concept"
    assert classification["difficulty"] == "hard"


def test_router_respects_component_availability():
    router = AdaptiveQueryRouter()

    assert router.route(
        "What does section 420 say?",
        reranker_available=False,
        dense_available=True,
    )["selected_strategy"] == "bm25"
    assert router.route(
        "Explain the legal principle",
        reranker_available=False,
        dense_available=True,
    )["selected_strategy"] == "hybrid_rrf"
    assert router.route(
        "Compare the evidence, witness credibility, and procedural history across "
        "the cases, then explain how the burden of proof affects the final judgment.",
        reranker_available=True,
        dense_available=False,
    )["selected_strategy"] == "bm25"
    assert router.route(
        "Compare the evidence, witness credibility, and procedural history across "
        "the cases, then explain how the burden of proof affects the final judgment.",
        reranker_available=True,
        dense_available=True,
    )["selected_strategy"] == "hybrid_reranked"


def test_conditional_reranker_runs_only_for_hard_queries(monkeypatch):
    engine = BenchmarkRetrievalEngine.__new__(BenchmarkRetrievalEngine)
    calls = []
    monkeypatch.setattr(engine, "retrieve_hybrid_rrf", lambda query, top_k: ([{"id": "rrf"}], 1.0))
    monkeypatch.setattr(
        engine,
        "retrieve_hybrid_reranked",
        lambda query, top_k: (calls.append(query) or [{"id": "reranked"}], 2.0),
    )

    engine.reranker_model = None
    results, _, observation = engine.retrieve_conditional_rerank("Brief legal question")
    assert results == [{"id": "rrf"}]
    assert observation["reranker_executed"] is False

    engine.reranker_model = object()
    query = (
        "Compare the evidence, witness credibility, and procedural history across "
        "the cases, then explain how the burden of proof affects the final judgment."
    )
    results, _, observation = engine.retrieve_conditional_rerank(query)
    assert results == [{"id": "reranked"}]
    assert observation["reranker_executed"] is True
    assert calls == [query]
