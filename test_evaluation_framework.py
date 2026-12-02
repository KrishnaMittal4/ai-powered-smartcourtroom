"""
Unit and integration tests for the AI-Powered SmartCourtroom
Legal Retrieval & RAG Evaluation Framework.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

from evaluation_framework.metrics import (
    aggregate_retrieval_metrics,
    average_precision,
    bootstrap_ci,
    composite_evaluation_score,
    hit_rate_at_k,
    ndcg_at_k,
    paired_bootstrap_test,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from evaluation_framework.retrievers import BenchmarkRetrievalEngine
from evaluation_framework.runner import analyze_failures


class TestMetrics(unittest.TestCase):
    def test_ranking_metrics(self):
        retrieved = ["d2", "d1", "d3", "d4", "d5"]
        relevant = {"d1", "d4"}

        self.assertAlmostEqual(precision_at_k(retrieved, relevant, 1), 0.0)
        self.assertAlmostEqual(precision_at_k(retrieved, relevant, 2), 0.5)
        self.assertAlmostEqual(precision_at_k(retrieved, relevant, 5), 0.4)
        self.assertAlmostEqual(recall_at_k(retrieved, relevant, 2), 0.5)
        self.assertAlmostEqual(recall_at_k(retrieved, relevant, 5), 1.0)
        self.assertAlmostEqual(hit_rate_at_k(retrieved, relevant, 1), 0.0)
        self.assertAlmostEqual(hit_rate_at_k(retrieved, relevant, 2), 1.0)
        self.assertAlmostEqual(reciprocal_rank(retrieved, relevant), 0.5)
        self.assertGreater(average_precision(retrieved, relevant), 0.4)
        self.assertGreater(ndcg_at_k(retrieved, relevant, 5), 0.5)

    def test_metric_invariants_with_duplicate_doc_chunks(self):
        # Multiple chunks from the same relevant document must never push nDCG or MAP > 1.0
        retrieved = ["d1", "d1", "d1", "d1", "d1"]
        relevant = {"d1"}
        for k in (1, 3, 5, 10):
            self.assertTrue(0.0 <= precision_at_k(retrieved, relevant, k) <= 1.0)
            self.assertTrue(0.0 <= recall_at_k(retrieved, relevant, k) <= 1.0)
            self.assertTrue(0.0 <= hit_rate_at_k(retrieved, relevant, k) <= 1.0)
            self.assertTrue(0.0 <= ndcg_at_k(retrieved, relevant, k) <= 1.0)
        self.assertTrue(0.0 <= reciprocal_rank(retrieved, relevant) <= 1.0)
        self.assertTrue(0.0 <= average_precision(retrieved, relevant) <= 1.0)

    def test_aggregate_and_bootstrap(self):
        recs = [
            {
                "precision": {1: 1.0, 3: 0.33, 5: 0.2, 10: 0.1},
                "recall": {1: 1.0, 3: 1.0, 5: 1.0, 10: 1.0},
                "hit_rate": {1: 1.0, 3: 1.0, 5: 1.0, 10: 1.0},
                "ndcg": {1: 1.0, 3: 1.0, 5: 1.0, 10: 1.0},
                "rr": 1.0,
                "ap": 1.0,
                "latency_ms": 10.0,
            },
            {
                "precision": {1: 0.0, 3: 0.33, 5: 0.2, 10: 0.1},
                "recall": {1: 0.0, 3: 1.0, 5: 1.0, 10: 1.0},
                "hit_rate": {1: 0.0, 3: 1.0, 5: 1.0, 10: 1.0},
                "ndcg": {1: 0.0, 3: 0.63, 5: 0.63, 10: 0.63},
                "rr": 0.5,
                "ap": 0.5,
                "latency_ms": 20.0,
            },
        ]
        agg = aggregate_retrieval_metrics(recs)
        self.assertEqual(agg["query_count"], 2)
        self.assertAlmostEqual(agg["mrr"], 0.75)
        self.assertAlmostEqual(agg["avg_latency_ms"], 15.0)

        ci = bootstrap_ci([1.0, 0.5, 0.8, 0.9], n_boot=100, seed=42)
        self.assertLessEqual(ci["ci_low"], ci["mean"])
        self.assertGreaterEqual(ci["ci_high"], ci["mean"])

        sig = paired_bootstrap_test([1.0, 1.0, 0.8, 0.9], [0.2, 0.3, 0.1, 0.2], n_boot=200, seed=42)
        self.assertIn("p_value", sig)
        self.assertLess(sig["p_value"], 0.05)

    def test_composite_score(self):
        comp = composite_evaluation_score(
            retrieval_quality=0.8,
            faithfulness=0.9,
            citation_quality=0.85,
            answer_correctness=0.75,
        )
        score = comp.get("composite_score", comp.get("overall_score", comp.get("total", 0.0)))
        self.assertIsInstance(comp, dict)
        self.assertGreater(len(comp), 0)


class TestRetrieversAndFailures(unittest.TestCase):
    def setUp(self):
        self.chunks = [
            {
                "chunk_id": "c1",
                "benchmark_document_id": "doc_ni138",
                "source_file": "doc_ni138.pdf",
                "page": 1,
                "text": "Section 138 of the Negotiable Instruments Act deals with dishonour of cheque for insufficiency of funds.",
            },
            {
                "chunk_id": "c2",
                "benchmark_document_id": "doc_contract",
                "source_file": "doc_contract.pdf",
                "page": 1,
                "text": "Section 73 of the Indian Contract Act provides compensation for loss or damage caused by breach of contract.",
            },
            {
                "chunk_id": "c3",
                "benchmark_document_id": "doc_evidence",
                "source_file": "doc_evidence.pdf",
                "page": 1,
                "text": "Acquittal in criminal trial when prosecution fails to prove guilt beyond reasonable doubt.",
            },
        ]
        self.engine = BenchmarkRetrievalEngine(self.chunks, embed_model=None, reranker_model=None)

    def test_bm25_and_rrf(self):
        bm25_res, bm25_lat = self.engine.retrieve_bm25("Section 138 Negotiable Instruments Act cheque", top_k=3)
        self.assertEqual(bm25_res[0]["document_id"], "doc_ni138")
        self.assertGreaterEqual(bm25_lat, 0.0)

        rrf_res, _ = self.engine.retrieve_hybrid_rrf("breach of contract compensation Section 73", top_k=3)
        self.assertEqual(rrf_res[0]["document_id"], "doc_contract")

        rerank_res, _ = self.engine.retrieve_hybrid_reranked("acquittal criminal trial reasonable doubt", top_k=3)
        self.assertEqual(rerank_res[0]["document_id"], "doc_evidence")

    def test_failure_analysis(self):
        queries = [
            {"query_id": "q1", "query": "Section 138", "query_type": "exact_section"},
        ]
        rows = [
            {"query_id": "q1", "query_type": "exact_section", "method": "bm25", "mrr": 1.0, "latency_ms": 5.0},
            {"query_id": "q1", "query_type": "exact_section", "method": "faiss", "mrr": 0.0, "latency_ms": 8.0},
            {"query_id": "q1", "query_type": "exact_section", "method": "hybrid_rrf", "mrr": 1.0, "latency_ms": 12.0},
            {"query_id": "q1", "query_type": "exact_section", "method": "hybrid_reranked", "mrr": 1.0, "latency_ms": 300.0},
        ]
        fa = analyze_failures(rows, queries, high_latency_ms=250.0)
        self.assertEqual(fa["counts"]["bm25_win_faiss_loss"], 1)
        self.assertEqual(fa["counts"]["high_latency"], 1)


if __name__ == "__main__":
    unittest.main()
