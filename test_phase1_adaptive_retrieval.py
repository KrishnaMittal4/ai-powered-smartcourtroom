"""
Phase 1 Tests: Adaptive Query Router, Conditional Reranking, ID Standardization,
Persistent Embedding/FAISS/Reranker Caches, and BM25-FAISS Agreement.
"""

import tempfile
import unittest
from pathlib import Path

import faiss
import numpy as np

from evaluation_framework.cache import (
    PersistentEmbeddingAndFaissCache,
    RerankerScoreCache,
    compute_corpus_hash,
    make_embedding_cache_key,
)
from evaluation_framework.id_schema import get_document_id, normalize_chunk, normalize_query, normalize_result
from evaluation_framework.retrievers import BenchmarkRetrievalEngine
from evaluation_framework.router import (
    AdaptiveQueryRouter,
    classify_query,
    compute_bm25_faiss_agreement,
    detect_device,
    should_rerank,
)


class TestIdSchema(unittest.TestCase):
    def test_canonical_id_adapters(self):
        self.assertEqual(get_document_id({"doc_id": "D1"}), "D1")
        self.assertEqual(get_document_id({"source_document_id": "D2"}), "D2")
        ch = normalize_chunk({"chunk_id": "c1", "doc_id": "D1", "text": "hello"})
        self.assertEqual(ch["benchmark_document_id"], "D1")
        q = normalize_query({"query_id": "q1", "source_document_id": "D2"})
        self.assertEqual(q["relevant_document_ids"], ["D2"])
        r = normalize_result({"chunk_id": "c1", "document_id": "D3"})
        self.assertEqual(r["benchmark_document_id"], "D3")


class TestRouterAndAgreement(unittest.TestCase):
    def test_query_classification_and_difficulty(self):
        c1 = classify_query("What is Section 138 of NI Act?")
        self.assertEqual(c1["query_type"], "exact_section")
        self.assertEqual(c1["difficulty"], "EASY")

        c2 = classify_query(
            "Compare the principles of res judicata and estoppel in civil appeals, and explain when limitation applies"
        )
        self.assertEqual(c2["query_type"], "multi_concept")
        self.assertEqual(c2["difficulty"], "HARD")

    def test_router_decisions(self):
        router = AdaptiveQueryRouter()
        d1 = router.route("What is Section 138?", reranker_available=True, dense_available=True)
        self.assertEqual(d1["selected_strategy"], "hybrid_rrf")
        self.assertFalse(d1["reranking_required"])

        d2 = router.route("Explain Section 138 and Section 141 liability", reranker_available=True, dense_available=True)
        self.assertEqual(d2["selected_strategy"], "hybrid_reranked")
        self.assertTrue(d2["reranking_required"])

        d3 = router.route("What is Section 138?", reranker_available=False, dense_available=False)
        self.assertEqual(d3["selected_strategy"], "bm25")

    def test_bm25_faiss_agreement_and_conditional_rerank(self):
        bm25_res = [{"chunk_id": "c1", "benchmark_document_id": "d1"}, {"chunk_id": "c2", "benchmark_document_id": "d2"}]
        faiss_res = [{"chunk_id": "c1", "benchmark_document_id": "d1"}, {"chunk_id": "c3", "benchmark_document_id": "d3"}]
        ag = compute_bm25_faiss_agreement(bm25_res, faiss_res, top_k=2)
        self.assertEqual(ag["top_k_overlap"], 0.5)
        self.assertEqual(ag["rank_agreement"], 0.5)

        rr, _ = should_rerank(
            {"difficulty": "EASY"},
            {"top_k_overlap": 0.6},
            [{"score": 0.05}, {"score": 0.01}],
            reranker_available=True,
        )
        self.assertFalse(rr)

        rr_hard, _ = should_rerank(
            {"difficulty": "HARD"},
            {"top_k_overlap": 0.8},
            [{"score": 0.05}, {"score": 0.01}],
            reranker_available=True,
        )
        self.assertTrue(rr_hard)


class TestPersistentCaches(unittest.TestCase):
    def test_embedding_and_faiss_cache_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = PersistentEmbeddingAndFaissCache(cache_root=Path(tmp))
            chunks = [{"chunk_id": "c1", "text": "hello"}, {"chunk_id": "c2", "text": "world"}]
            chash = compute_corpus_hash(chunks)
            key = make_embedding_cache_key(chash, "BAAI/bge-base-en-v1.5")

            vecs = np.eye(2, 4, dtype="float32")
            idx = faiss.IndexFlatIP(4)
            idx.add(vecs)
            cache.save(key, vecs, idx, ["c1", "c2"], {"model": "BAAI/bge-base-en-v1.5"})

            loaded = cache.load(key, ["c1", "c2"])
            self.assertIsNotNone(loaded)
            # Invalidation on chunk ID mismatch
            self.assertIsNone(cache.load(key, ["c1", "c3"]))

    def test_reranker_score_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = RerankerScoreCache("BAAI/bge-reranker-base", cache_root=Path(tmp))
            rc.put_many("Section 138 cheque", [("c1", 0.91), ("c2", 0.12)])
            rc.flush()

            rc2 = RerankerScoreCache("BAAI/bge-reranker-base", cache_root=Path(tmp))
            self.assertAlmostEqual(rc2.get("Section 138 cheque", "c1"), 0.91)
            self.assertIsNone(rc2.get("Section 138 cheque", "c999"))

    def test_device_and_conditional_retrieval_fallback(self):
        self.assertIn(detect_device(), ("cpu", "cuda"))
        chunks = [
            {"chunk_id": "c1", "benchmark_document_id": "d1", "source_file": "a.pdf", "page": 1, "text": "Section 138 NI Act"},
            {"chunk_id": "c2", "benchmark_document_id": "d2", "source_file": "b.pdf", "page": 1, "text": "Contract breach Section 73"},
        ]
        engine = BenchmarkRetrievalEngine(chunks, embed_model=None, reranker_model=None)
        res, lat, obs = engine.retrieve_conditional_rerank("What is Section 138?", top_k=2)
        self.assertEqual(len(res), 2)
        self.assertFalse(obs["reranker_executed"])


if __name__ == "__main__":
    unittest.main()
