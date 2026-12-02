"""
SmartCourtroom CI Gold: 25-query deterministic Mini AI Regression Benchmark & Gate.
Does NOT require live LLM APIs or GPU.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from evaluation_framework.phase3_runner import run_phase3_experiment

BASELINE_PATH = Path("evaluation_data/ci_gold_baseline.json")
TOLERANCE = 0.05


def run_ci_regression() -> int:
    summary = run_phase3_experiment(max_docs=5)
    bm25 = summary["retrieval"]["bm25"]
    current = {
        "queries": summary["manifest"]["query_count"],
        "recall_at_5": bm25["recall_at_5"],
        "mrr": bm25["mrr"],
        "ndcg_at_5": bm25["ndcg_at_5"],
    }

    if not BASELINE_PATH.exists():
        BASELINE_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
        baseline = current
    else:
        baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))

    delta_ndcg = round(current["ndcg_at_5"] - baseline["ndcg_at_5"], 4)
    status = "FAIL" if delta_ndcg < -TOLERANCE else "PASS"

    print("SMARTCOURTROOM AI REGRESSION")
    print(f"Queries: {current['queries']}")
    print(f"Recall@5: Baseline={baseline['recall_at_5']} Current={current['recall_at_5']} Delta={current['recall_at_5'] - baseline['recall_at_5']:+.4f}")
    print(f"MRR:      Baseline={baseline['mrr']} Current={current['mrr']} Delta={current['mrr'] - baseline['mrr']:+.4f}")
    print(f"nDCG@5:   Baseline={baseline['ndcg_at_5']} Current={current['ndcg_at_5']} Delta={delta_ndcg:+.4f}")
    print(f"Status:   {status}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(run_ci_regression())
