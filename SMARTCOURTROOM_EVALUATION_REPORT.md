# SMARTCOURTROOM EVALUATION REPORT

- **Experiment ID:** `exp_df2b664551`
- **Timestamp (UTC):** `2026-12-02T18:07:55.095034+00:00`
- **Git Commit:** `916b838`
- **Corpus Documents:** 50 (Dev: 10, Test: 40)
- **Total Chunks:** 3807
- **Evaluated Queries:** 200

## 1. Retrieval Leaderboard (Test Split)

| Method | Precision@1 | Precision@5 | Recall@5 | Recall@10 | MRR | MAP | nDCG@10 | Avg Latency (ms) | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `bm25` | 0.0500 | 0.0490 | 0.2450 | 0.3500 | 0.1323 | 0.1323 | 0.1837 | 17.05 | 26.57 |
| `faiss` | 0.0000 | 0.0010 | 0.0050 | 0.0150 | 0.0037 | 0.0037 | 0.0063 | 0.19 | 0.31 |
| `hybrid_rrf` | 0.0150 | 0.0200 | 0.1000 | 0.2200 | 0.0631 | 0.0631 | 0.0992 | 17.09 | 27.72 |
| `hybrid_reranked` | NOT EXECUTED | — | — | — | — | — | — | — | — |

## 2. Statistical Significance (Paired Bootstrap)

- **Comparison:** `hybrid_rrf vs bm25`
- **Mean MRR Diff:** 0.0000
- **p-value:** 0.0000
- **Significant (p < 0.05):** `False`

## 3. Dev-Set Alpha Tuning

- **Best Alpha (BM25 weight):** `0.0`

## 4. End-to-End RAG & Citation Quality

- **Mode:** `extractive_baseline`
- **Evaluated Queries:** 25
- **Avg Faithfulness:** 0.9944
- **Avg Answer Correctness:** 0.0000
- **Avg Citation Validity:** 0.9944
- **Avg Hallucination Rate:** 0.0056

## 5. Scalability Experiment

| Corpus Docs | Chunks | Index Build (ms) | BM25 Avg (ms) | Hybrid RRF Avg (ms) | Hybrid RRF MRR |
|---:|---:|---:|---:|---:|---:|

## 6. Automatic Failure Analysis

- **BM25 Win / FAISS Loss:** 19
- **FAISS Win / BM25 Loss:** 0
- **Hybrid Win / Both Loss:** 2
- **Reranker Improved:** 0
- **Reranker Hurt:** 44
- **High Latency (>250ms):** 0

## 7. Composite Evaluation Score

- **Overall Score:** 0.0000
