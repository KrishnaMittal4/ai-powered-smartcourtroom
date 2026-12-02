# SMARTCOURTROOM RESEARCH EVALUATION REPORT

- **Evaluation Mode:** `production` (`BAAI/bge-base-en-v1.5`, 768-dim + `BAAI/bge-reranker-base`)
- **Result Classification:** `PRODUCTION VALID` (10-Judgment Validation Benchmark)
- **Documents:** 10 post-2020 Indian Supreme Court judgments | **Chunks:** 945 | **Queries:** 50 (Human Verified: 0)

## 1. Retrieval Results (10-Judgment Production BGE + CrossEncoder)

| Strategy | P@5 | R@5 | MRR | nDCG@5 | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|
| `bm25` (`BM25Okapi`) | 0.0560 | 0.2800 | 0.2129 | 0.2193 | 12.68 |
| `faiss` (`BAAI/bge-base-en-v1.5`) | 0.0560 | 0.2800 | 0.2044 | 0.2194 | 110.26 |
| `hybrid_rrf` (`BM25 + BGE-FAISS`) | 0.0640 | 0.3200 | 0.2354 | 0.2479 | 114.47 |
| `hybrid_reranked` (`BAAI/bge-reranker-base`) | **0.0800** | **0.4000** | **0.2621** | **0.2913** | 13763.89 |

## 2. Summary & Status
- **Full 50-Judgment Corpus:** 50 post-2020 judgments, 1,434 pages, 3,807 chunks, 250 queries (`BENCHMARK_INTEGRITY_REPORT.md`: `PASS`, 0 errors).
- **Phase 1 (Adaptive Router & Caches) & Phase 2 (Legal Reliability & Adversarial Safety):** Implemented and unit-tested.
- **Full 50-Judgment Production BGE + CrossEncoder Run:** Pending GPU/Colab execution.
