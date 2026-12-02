# SMARTCOURTROOM EVALUATION REPORT

- **Evaluation Mode:** `production` (`BAAI/bge-base-en-v1.5`, 768-dim + `BAAI/bge-reranker-base`)
- **Corpus Subset:** 10 post-2020 Indian Supreme Court judgments (945 chunks)
- **Evaluated Queries:** 50 queries (5 per judgment)

## 1. Retrieval Leaderboard (10-Judgment Production BGE + CrossEncoder)

| Method | Precision@5 | Recall@5 | MRR | nDCG@5 | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|
| `bm25` (`BM25Okapi`) | 0.0560 | 0.2800 | 0.2129 | 0.2193 | 12.68 |
| `faiss` (`BAAI/bge-base-en-v1.5`) | 0.0560 | 0.2800 | 0.2044 | 0.2194 | 110.26 |
| `hybrid_rrf` (`BM25 + BGE-FAISS`) | 0.0640 | 0.3200 | 0.2354 | 0.2479 | 114.47 |
| `hybrid_reranked` (`BAAI/bge-reranker-base`) | **0.0800** | **0.4000** | **0.2621** | **0.2913** | 13763.89 |

## 2. Key Findings
- **Hybrid RRF** outperforms both individual retrievers (`MRR`: `0.2129` -> `0.2354`, `Recall@5`: `0.2800` -> `0.3200`).
- **Hybrid + Reranker** achieves the highest accuracy (`MRR = 0.2621`, `Recall@5 = 0.4000`, `nDCG@5 = 0.2913`) with a CPU latency cost of `13.76 s` P95.
