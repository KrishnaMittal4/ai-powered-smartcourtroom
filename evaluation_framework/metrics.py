"""Retrieval, Statistical, and Composite Evaluation Metrics (Phases 17, 26, 33).

All metrics are computed deterministically from actual experiment results:
- Precision@1, @3, @5, @10
- Recall@1, @3, @5, @10
- Hit Rate@1, @3, @5, @10
- MRR, MAP, nDCG@1, @3, @5, @10
- Average, Median, P50, P95 latency (ms)
- Mean, StdDev, and 95% Bootstrap Confidence Intervals + Paired Bootstrap p-value
- SmartCourtroom Composite Evaluation Score (explicitly labeled custom metric)
"""
from __future__ import annotations

import math
import random
import statistics
from typing import Any, Dict, List, Sequence, Tuple


def precision_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = list(retrieved_ids[:k])
    if not top:
        return 0.0
    hits = sum(1 for doc_id in top if doc_id in relevant_ids)
    return hits / k


def recall_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    top = set(retrieved_ids[:k])
    return len(top & relevant_ids) / len(relevant_ids)


def hit_rate_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    return 1.0 if any(doc_id in relevant_ids for doc_id in retrieved_ids[:k]) else 0.0


def reciprocal_rank(retrieved_ids: Sequence[str], relevant_ids: set[str]) -> float:
    for rank, doc_id in enumerate(retrieved_ids, start=1):
        if doc_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def average_precision(retrieved_ids: Sequence[str], relevant_ids: set[str]) -> float:
    if not relevant_ids:
        return 0.0
    hits = 0
    sum_prec = 0.0
    seen = set()
    for rank, doc_id in enumerate(retrieved_ids, start=1):
        if doc_id in relevant_ids and doc_id not in seen:
            seen.add(doc_id)
            hits += 1
            sum_prec += hits / rank
    return min(1.0, sum_prec / len(relevant_ids))


def ndcg_at_k(retrieved_ids: Sequence[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids or k <= 0:
        return 0.0
    dcg = 0.0
    seen = set()
    for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in relevant_ids and doc_id not in seen:
            seen.add(doc_id)
            dcg += 1.0 / math.log2(rank + 1)
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(r + 1) for r in range(1, ideal_hits + 1))
    return min(1.0, (dcg / idcg)) if idcg > 0 else 0.0


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * (p / 100.0)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return float(ordered[lo])
    return float(ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo))


def aggregate_retrieval_metrics(query_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate per-query retrieval results into full P@K, R@K, HR@K, MRR, MAP, nDCG@K, and latency."""
    n = len(query_results)
    if n == 0:
        return {"query_count": 0}

    ks = (1, 3, 5, 10)
    normalized = []
    for r in query_results:
        if "precision" in r:
            normalized.append(r)
        else:
            ret = r.get("retrieved_ids", [])
            rel = set(r.get("relevant_ids", []))
            normalized.append({
                "precision": {k: precision_at_k(ret, rel, k) for k in ks},
                "recall": {k: recall_at_k(ret, rel, k) for k in ks},
                "hit_rate": {k: hit_rate_at_k(ret, rel, k) for k in ks},
                "ndcg": {k: ndcg_at_k(ret, rel, k) for k in ks},
                "rr": reciprocal_rank(ret, rel),
                "ap": average_precision(ret, rel),
                "latency_ms": r.get("latency_ms", 0.0),
            })
    query_results = normalized
    out: Dict[str, Any] = {"query_count": n}

    for k in ks:
        out[f"precision_at_{k}"] = round(sum(r["precision"][k] for r in query_results) / n, 4)
        out[f"recall_at_{k}"] = round(sum(r["recall"][k] for r in query_results) / n, 4)
        out[f"hit_rate_at_{k}"] = round(sum(r["hit_rate"][k] for r in query_results) / n, 4)
        out[f"ndcg_at_{k}"] = round(sum(r["ndcg"][k] for r in query_results) / n, 4)

    out["mrr"] = round(sum(r["rr"] for r in query_results) / n, 4)
    out["map"] = round(sum(r["ap"] for r in query_results) / n, 4)

    latencies = [float(r["latency_ms"]) for r in query_results if r.get("latency_ms") is not None]
    if latencies:
        out["avg_latency_ms"] = round(sum(latencies) / len(latencies), 2)
        out["median_latency_ms"] = round(statistics.median(latencies), 2)
        out["p50_latency_ms"] = round(percentile(latencies, 50), 2)
        out["p95_latency_ms"] = round(percentile(latencies, 95), 2)
    else:
        out["avg_latency_ms"] = 0.0
        out["median_latency_ms"] = 0.0
        out["p50_latency_ms"] = 0.0
        out["p95_latency_ms"] = 0.0

    return out


def bootstrap_ci(values: Sequence[float], n_boot: int = 500, seed: int = 42) -> Dict[str, float]:
    """Compute mean, median, std_dev, and 95% bootstrap confidence interval."""
    if not values:
        return {"mean": 0.0, "median": 0.0, "std_dev": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(n_boot):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    return {
        "mean": round(sum(values) / n, 4),
        "median": round(statistics.median(values), 4),
        "std_dev": round(statistics.stdev(values), 4) if n > 1 else 0.0,
        "ci_low": round(means[int(0.025 * n_boot)], 4),
        "ci_high": round(means[int(0.975 * n_boot)], 4),
    }


def paired_bootstrap_test(
    scores_a: Sequence[float],
    scores_b: Sequence[float],
    n_boot: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Paired bootstrap significance test comparing method B against baseline A."""
    n = min(len(scores_a), len(scores_b))
    if n == 0:
        return {"diff_mean": 0.0, "p_value": 1.0, "significant_at_05": False}
    diffs = [scores_b[i] - scores_a[i] for i in range(n)]
    observed = sum(diffs) / n
    rng = random.Random(seed)
    # Centered bootstrap under null hypothesis
    centered = [d - observed for d in diffs]
    extreme = 0
    for _ in range(n_boot):
        sample_mean = sum(centered[rng.randrange(n)] for _ in range(n)) / n
        if abs(sample_mean) >= abs(observed):
            extreme += 1
    p_val = extreme / n_boot
    return {
        "diff_mean": round(observed, 4),
        "p_value": round(p_val, 4),
        "significant_at_05": p_val < 0.05,
    }


def composite_evaluation_score(
    *,
    retrieval_quality: float,
    faithfulness: float = 0.0,
    citation_quality: float = 0.0,
    answer_correctness: float = 0.0,
    reliability: float = 1.0,
    performance: float = 1.0,
) -> Dict[str, Any]:
    """SmartCourtroom Composite Evaluation Score (custom project metric, NOT an academic standard)."""
    score = (
        0.25 * max(0.0, min(1.0, retrieval_quality))
        + 0.25 * max(0.0, min(1.0, faithfulness))
        + 0.20 * max(0.0, min(1.0, citation_quality))
        + 0.15 * max(0.0, min(1.0, answer_correctness))
        + 0.10 * max(0.0, min(1.0, reliability))
        + 0.05 * max(0.0, min(1.0, performance))
    )
    return {
        "label": "SmartCourtroom Composite Evaluation Score",
        "score": round(score, 4),
        "note": "Custom weighted project metric; always inspect individual metrics alongside this score.",
    }
