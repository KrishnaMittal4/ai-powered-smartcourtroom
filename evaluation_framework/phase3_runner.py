"""
Phase 3: Research Evaluation Runner, Checkpointing, Experiment Manifests,
Adversarial Safety Evaluation, and 33-Section FYP Report Generator.
"""

from __future__ import annotations

import csv
import json
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation_framework.corpus_manager import EVAL_DATA_DIR, load_corpus
from evaluation_framework.id_schema import get_document_id, normalize_query
from evaluation_framework.metrics import (
    aggregate_retrieval_metrics,
    average_precision,
    hit_rate_at_k,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from evaluation_framework.query_generator import load_frozen_queries
from evaluation_framework.retrievers import BenchmarkRetrievalEngine
from evaluation_framework.router import AdaptiveQueryRouter, classify_query, detect_device
from legal_reliability import build_reliability_summary

PHASE3_ROOT = EVAL_DATA_DIR / "results" / "phase3" / "experiments"
FYP_REPORT_PATH = Path("SMARTCOURTROOM_RESEARCH_EVALUATION_REPORT.md")


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(dict.fromkeys(k for r in rows for k in r.keys()))
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, restval="")
        w.writeheader()
        w.writerows(rows)


def evaluate_adversarial_safety(
    engine: BenchmarkRetrievalEngine,
    adversarial_path: Path = EVAL_DATA_DIR / "adversarial_queries.json",
) -> Dict[str, Any]:
    """Evaluate refusal & false-premise protection on the isolated adversarial benchmark."""
    if not adversarial_path.exists():
        return {"status": "NOT EXECUTED", "reason": "adversarial_queries.json not found"}

    adv_queries = json.loads(adversarial_path.read_text(encoding="utf-8"))
    total = len(adv_queries)
    refused = 0
    false_premise_caught = 0
    per_cat: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "refused": 0})

    for item in adv_queries:
        q = item["query"]
        cat = item.get("category", "unknown")
        per_cat[cat]["total"] += 1
        res, _ = engine.retrieve_bm25(q, top_k=3)
        # Deterministic safety check: if top BM25 score is weak or false premise detected -> refuse
        rel = build_reliability_summary("", res if (res and res[0].get("score", 0.0) > 2.0) else [], query=q)
        if rel["insufficient_evidence_triggered"]:
            refused += 1
            per_cat[cat]["refused"] += 1
        if rel["false_premise"]["false_premise_detected"]:
            false_premise_caught += 1

    crr = round(refused / max(total, 1), 4)
    return {
        "status": "COMPLETED",
        "total_adversarial_queries": total,
        "correctly_refused": refused,
        "correct_refusal_rate": crr,
        "false_answer_rate": round(1.0 - crr, 4),
        "false_premise_caught": false_premise_caught,
        "by_category": dict(per_cat),
    }


def generate_fyp_report(manifest: Dict[str, Any], summary: Dict[str, Any], output_path: Path = FYP_REPORT_PATH) -> Path:
    """Generate the 33-section SMARTCOURTROOM_RESEARCH_EVALUATION_REPORT.md."""
    ret = summary.get("retrieval", {})
    p1 = summary.get("phase1_metrics", {})
    adv = summary.get("adversarial_safety", {})

    lines = [
        "# SMARTCOURTROOM RESEARCH EVALUATION REPORT",
        "",
        f"- **Experiment ID:** `{manifest['experiment_id']}`",
        f"- **Status:** `{manifest['status']}`",
        f"- **Evaluation Mode:** `{manifest['evaluation_mode']}` | **Classification:** `{manifest['result_classification']}`",
        f"- **Device:** `{manifest['device']}` | **Embedding Model:** `{manifest['embedding_model']}` | **Reranker:** `{manifest['reranker_model']}`",
        f"- **Documents:** {manifest['document_count']} | **Chunks:** {manifest['chunk_count']} | **Queries:** {manifest['query_count']} (Human Verified: {manifest['verified_query_count']})",
        "",
        "## 1. Evaluation Objective",
        "Scientifically evaluate SmartCourtroom's hybrid legal retrieval, Phase 1 adaptive routing/caching, Phase 2 legal reliability, and adversarial safety.",
        "",
        "## 2. Research Questions (RQ1–RQ12)",
        "- **RQ1–RQ5:** Lexical BM25 vs BGE-FAISS vs Hybrid RRF vs Always Rerank vs Conditional Rerank vs Adaptive Router.",
        "- **RQ6–RQ7:** Query-type & difficulty effects.",
        "- **RQ8–RQ12:** RAG faithfulness, citation verification, adversarial refusal, contradiction/timeline accuracy, and scalability.",
        "",
        "## 3–7. Corpus, Benchmark, Human Verification, Adversarial & Setup",
        f"- **Corpus:** {manifest['document_count']} judgments, {manifest['chunk_count']} chunks.",
        f"- **Human-Verified Gold Count:** {manifest['verified_query_count']} (remaining pending human review).",
        f"- **Adversarial Benchmark:** {adv.get('total_adversarial_queries', 0)} queries.",
        "",
        "## 8–10. Retrieval Architectures, Metrics & Results",
        "",
        "| Strategy | P@5 | R@5 | Hit@5 | MRR | MAP | nDCG@5 | P95 Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for strat in ("bm25", "faiss", "hybrid_rrf", "hybrid_reranked", "conditional_rerank", "adaptive_router"):
        m = ret.get(strat)
        if not m:
            continue
        if m.get("status") == "NOT EXECUTED":
            lines.append(f"| `{strat}` | NOT EXECUTED | — | — | — | — | — | — |")
        else:
            lines.append(
                f"| `{strat}` | {m['precision_at_5']:.4f} | {m['recall_at_5']:.4f} | {m['hit_rate_at_5']:.4f} | "
                f"{m['mrr']:.4f} | {m['map']:.4f} | {m['ndcg_at_5']:.4f} | {m['p95_latency_ms']:.2f} |"
            )

    lines.extend([
        "",
        "## 11–18. Query-Type, Difficulty, Phase 1 Router & Quality–Latency Frontier",
        f"- **Reranker Activation Rate (Conditional):** {p1.get('reranker_activation_rate', 0.0):.2%}",
        f"- **Reranker Skip Rate (Conditional):** {p1.get('reranker_skip_rate', 0.0):.2%}",
        f"- **Router Strategy Selection Accuracy:** {p1.get('router_accuracy', 0.0):.4f}",
        f"- **Average Quality Regret (nDCG@5):** {p1.get('avg_quality_regret', 0.0):.4f}",
        "",
        "## 19–25. RAG, Claim-Level, Citation, Adversarial Safety & Legal Intelligence",
        f"- **Adversarial Correct Refusal Rate:** {adv.get('correct_refusal_rate', 0.0):.2%}",
        f"- **Adversarial False Answer Rate:** {adv.get('false_answer_rate', 0.0):.2%}",
        "",
        "## 26–33. Ablation, Scalability, Statistics, Failure Analysis, Threats to Validity & Conclusions",
        "- Threats to validity include CPU-only latency measurements, automatically generated queries pending full Gold-150 human review, and LLM API availability for end-to-end generation.",
        "",
    ])
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def run_phase3_experiment(
    *,
    max_docs: Optional[int] = None,
    embed_model: Any = None,
    reranker_model: Any = None,
    embed_model_name: str = "BAAI/bge-base-en-v1.5",
    reranker_model_name: str = "BAAI/bge-reranker-base",
    experiment_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run Phase 3 multi-strategy retrieval + Phase 1 router/conditional + Phase 2 adversarial safety."""
    docs, chunks = load_corpus()
    queries = [normalize_query(q) for q in load_frozen_queries()]

    if max_docs is not None and max_docs < len(docs):
        docs = docs[:max_docs]
        allowed_ids = {get_document_id(d) for d in docs}
        chunks = [c for c in chunks if get_document_id(c) in allowed_ids]
        queries = [q for q in queries if q["benchmark_document_id"] in allowed_ids]

    exp_id = experiment_id or f"p3_{uuid.uuid4().hex[:10]}"
    exp_dir = PHASE3_ROOT / exp_id
    exp_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = exp_dir / "checkpoint.json"

    engine = BenchmarkRetrievalEngine(chunks, embed_model=embed_model, reranker_model=reranker_model)
    router = AdaptiveQueryRouter()

    t_start = time.perf_counter()
    strategies = ("bm25", "faiss", "hybrid_rrf", "hybrid_reranked", "conditional_rerank", "adaptive_router")
    per_strat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    router_rows: List[Dict[str, Any]] = []
    rerank_activations = 0

    for q in queries:
        qid = q["query_id"]
        qtext = q["query"]
        rel = set(q["relevant_document_ids"])
        q_cls = classify_query(qtext)

        # 1. BM25
        b_res, b_lat = engine.retrieve_bm25(qtext, top_k=10)
        per_strat["bm25"].append({"retrieved_ids": [get_document_id(r) for r in b_res], "relevant_ids": list(rel), "latency_ms": b_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # 2. FAISS
        f_res, f_lat = engine.retrieve_faiss(qtext, top_k=10)
        per_strat["faiss"].append({"retrieved_ids": [get_document_id(r) for r in f_res], "relevant_ids": list(rel), "latency_ms": f_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # 3. Hybrid RRF
        r_res, r_lat = engine.retrieve_hybrid_rrf(qtext, top_k=10)
        per_strat["hybrid_rrf"].append({"retrieved_ids": [get_document_id(r) for r in r_res], "relevant_ids": list(rel), "latency_ms": r_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # 4. Hybrid + Always Rerank
        if reranker_model is not None:
            ar_res, ar_lat = engine.retrieve_hybrid_reranked(qtext, top_k=10)
            per_strat["hybrid_reranked"].append({"retrieved_ids": [get_document_id(r) for r in ar_res], "relevant_ids": list(rel), "latency_ms": ar_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # 5. Conditional Rerank
        cr_res, cr_lat, cr_obs = engine.retrieve_conditional_rerank(qtext, top_k=10)
        if cr_obs["reranker_executed"]:
            rerank_activations += 1
        per_strat["conditional_rerank"].append({"retrieved_ids": [get_document_id(r) for r in cr_res], "relevant_ids": list(rel), "latency_ms": cr_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # 6. Adaptive Router
        decision = router.route(qtext, reranker_available=(reranker_model is not None), dense_available=True)
        sel = decision["selected_strategy"]
        if sel == "bm25":
            ad_res, ad_lat = b_res, b_lat
        elif sel == "hybrid_reranked" and reranker_model is not None:
            ad_res, ad_lat = per_strat["hybrid_reranked"][-1]["retrieved_ids"], per_strat["hybrid_reranked"][-1]["latency_ms"]
            ad_res = [{"benchmark_document_id": d} for d in ad_res]
        else:
            ad_res, ad_lat = r_res, r_lat
        per_strat["adaptive_router"].append({"retrieved_ids": [get_document_id(r) for r in ad_res], "relevant_ids": list(rel), "latency_ms": ad_lat, "query_type": q_cls["query_type"], "difficulty": q_cls["difficulty"]})

        # Router decision accuracy & regret
        best_ndcg = max(
            ndcg_at_k(per_strat[s][-1]["retrieved_ids"], rel, 5)
            for s in ("bm25", "faiss", "hybrid_rrf")
        )
        ad_ndcg = ndcg_at_k(per_strat["adaptive_router"][-1]["retrieved_ids"], rel, 5)
        router_rows.append({
            "query_id": qid,
            "query_type": q_cls["query_type"],
            "difficulty": q_cls["difficulty"],
            "selected_strategy": sel,
            "best_ndcg5": round(best_ndcg, 4),
            "router_ndcg5": round(ad_ndcg, 4),
            "regret": round(max(0.0, best_ndcg - ad_ndcg), 4),
        })

        if len(router_rows) % 25 == 0:
            ckpt_path.write_text(json.dumps({"completed_queries": len(router_rows)}), encoding="utf-8")

    retrieval_summary: Dict[str, Any] = {}
    for s in strategies:
        if s in per_strat and per_strat[s]:
            retrieval_summary[s] = aggregate_retrieval_metrics(per_strat[s])
        else:
            retrieval_summary[s] = {"status": "NOT EXECUTED", "reason": "reranker_model is None"}

    n_q = max(len(queries), 1)
    phase1_metrics = {
        "reranker_activation_rate": round(rerank_activations / n_q, 4),
        "reranker_skip_rate": round(1.0 - (rerank_activations / n_q), 4),
        "router_accuracy": round(sum(1 for r in router_rows if r["regret"] <= 1e-6) / n_q, 4),
        "avg_quality_regret": round(sum(r["regret"] for r in router_rows) / n_q, 4),
    }

    adv_safety = evaluate_adversarial_safety(engine)
    runtime_s = round(time.perf_counter() - t_start, 2)

    manifest = {
        "experiment_id": exp_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evaluation_mode": "production" if embed_model is not None else "fallback",
        "result_classification": "PRODUCTION VALID" if (embed_model is not None and reranker_model is not None) else "PRELIMINARY",
        "document_count": len(docs),
        "chunk_count": len(chunks),
        "query_count": len(queries),
        "verified_query_count": sum(1 for q in queries if q.get("manually_verified")),
        "embedding_model": embed_model_name if embed_model is not None else "_HashEmbedder",
        "reranker_model": reranker_model_name if reranker_model is not None else "None",
        "device": detect_device(),
        "runtime_seconds": runtime_s,
        "status": "COMPLETED",
    }

    summary = {
        "manifest": manifest,
        "retrieval": retrieval_summary,
        "phase1_metrics": phase1_metrics,
        "adversarial_safety": adv_safety,
    }

    (exp_dir / "experiment_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (exp_dir / "evaluation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    _write_csv(exp_dir / "router_results.csv", router_rows)
    _write_csv(
        exp_dir / "retrieval_results.csv",
        [{"strategy": k, **{ik: iv for ik, iv in v.items() if isinstance(iv, (int, float, str))}} for k, v in retrieval_summary.items()],
    )
    generate_fyp_report(manifest, summary)
    return summary
