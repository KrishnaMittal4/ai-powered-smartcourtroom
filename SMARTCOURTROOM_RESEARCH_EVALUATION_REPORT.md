# SMARTCOURTROOM RESEARCH EVALUATION REPORT

- **Experiment ID:** `p3_e333ad81b5`
- **Status:** `COMPLETED`
- **Evaluation Mode:** `fallback` | **Classification:** `PRELIMINARY`
- **Device:** `CPU` | **Embedding Model:** `_HashEmbedder` | **Reranker:** `None`
- **Documents:** 5 | **Chunks:** 281 | **Queries:** 25 (Human Verified: 0)

## 1. Evaluation Objective
Scientifically evaluate SmartCourtroom's hybrid legal retrieval, Phase 1 adaptive routing/caching, Phase 2 legal reliability, and adversarial safety.

## 2. Research Questions (RQ1–RQ12)
- **RQ1–RQ5:** Lexical BM25 vs BGE-FAISS vs Hybrid RRF vs Always Rerank vs Conditional Rerank vs Adaptive Router.
- **RQ6–RQ7:** Query-type & difficulty effects.
- **RQ8–RQ12:** RAG faithfulness, citation verification, adversarial refusal, contradiction/timeline accuracy, and scalability.

## 3–7. Corpus, Benchmark, Human Verification, Adversarial & Setup
- **Corpus:** 5 judgments, 281 chunks.
- **Human-Verified Gold Count:** 0 (remaining pending human review).
- **Adversarial Benchmark:** 56 queries.

## 8–10. Retrieval Architectures, Metrics & Results

| Strategy | P@5 | R@5 | Hit@5 | MRR | MAP | nDCG@5 | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `bm25` | 0.9600 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 2.26 |
| `faiss` | 0.3440 | 0.8400 | 0.8400 | 0.6031 | 0.6031 | 0.6521 | 0.12 |
| `hybrid_rrf` | 0.6320 | 1.0000 | 1.0000 | 0.9333 | 0.9333 | 0.9505 | 2.28 |
| `hybrid_reranked` | NOT EXECUTED | — | — | — | — | — | — |
| `conditional_rerank` | 0.6320 | 1.0000 | 1.0000 | 0.9333 | 0.9333 | 0.9505 | 2.16 |
| `adaptive_router` | 0.7440 | 1.0000 | 1.0000 | 0.9733 | 0.9733 | 0.9800 | 2.28 |

## 11–18. Query-Type, Difficulty, Phase 1 Router & Quality–Latency Frontier
- **Reranker Activation Rate (Conditional):** 0.00%
- **Reranker Skip Rate (Conditional):** 100.00%
- **Router Strategy Selection Accuracy:** 0.9600
- **Average Quality Regret (nDCG@5):** 0.0200

## 19–25. RAG, Claim-Level, Citation, Adversarial Safety & Legal Intelligence
- **Adversarial Correct Refusal Rate:** 0.00%
- **Adversarial False Answer Rate:** 100.00%

## 26–33. Ablation, Scalability, Statistics, Failure Analysis, Threats to Validity & Conclusions
- Threats to validity include CPU-only latency measurements, automatically generated queries pending full Gold-150 human review, and LLM API availability for end-to-end generation.
