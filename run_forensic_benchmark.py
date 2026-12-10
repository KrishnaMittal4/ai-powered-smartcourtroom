"""Real-World Public Forensic Benchmark Runner."""
from __future__ import annotations

import csv
import json
import math
import os
import time
from pathlib import Path
from typing import Any, Dict, List

os.environ["ENABLE_ADVANCED_FORENSIC_MODE"] = "true"
os.environ["PRETRAINED_DETECTOR_ONNX_PATH"] = "models/smogy_detector/detector.onnx"
os.environ["PRETRAINED_DETECTOR_MODEL_ID"] = "onnx-community/SMOGY-Ai-images-detector-ONNX"

from evidence_authenticity import analyze_evidence_file


def wilson_ci(k: int, n: int, z: float = 1.96) -> List[float]:
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def compute_binary_metrics(preds: List[str], labels: List[str]) -> Dict[str, Any]:
    tp = sum(1 for p, y in zip(preds, labels) if p == "AI" and y == "AI")
    tn = sum(1 for p, y in zip(preds, labels) if p == "REAL" and y == "REAL")
    fp = sum(1 for p, y in zip(preds, labels) if p == "AI" and y == "REAL")
    fn = sum(1 for p, y in zip(preds, labels) if p == "REAL" and y == "AI")
    inc = sum(1 for p in preds if p == "INCONCLUSIVE")
    eval_n = max(1, tp + tn + fp + fn)
    acc = (tp + tn) / eval_n
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    spec = tn / max(1, tn + fp)
    f1 = (2 * prec * rec) / max(1e-9, prec + rec)
    return {
        "tp": tp, "tn": tn, "fp": fp, "fn": fn, "inconclusive": inc,
        "coverage": round((len(preds) - inc) / max(1, len(preds)), 4),
        "accuracy": round(acc, 4),
        "accuracy_ci95": wilson_ci(tp + tn, eval_n),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "recall_ci95": wilson_ci(tp, tp + fn),
        "specificity": round(spec, 4),
        "fpr": round(fp / max(1, fp + tn), 4),
        "fpr_ci95": wilson_ci(fp, fp + tn),
        "fnr": round(fn / max(1, fn + tp), 4),
        "f1": round(f1, 4),
    }


def main() -> None:
    manifest = Path("evaluation_data/forensic_benchmark/manifests/benchmark.csv")
    res_dir = Path("evaluation_data/forensic_benchmark/results")
    res_dir.mkdir(parents=True, exist_ok=True)

    with open(manifest, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    per_sample: List[Dict[str, Any]] = []
    labels, sp_preds, ml_preds, comb_preds = [], [], [], []
    sp_lats, ml_lats = [], []
    fps, fns = [], []

    for r in rows:
        p = Path(r["relative_path"])
        gt = r["ground_truth"]
        try:
            out = analyze_evidence_file(
                evidence_id=r["sample_id"],
                case_id="benchmark",
                user_id="bench_user",
                filename=p.name,
                file_path=p,
                original_sha256=r["sha256"],
            )
            sp = out["pixel_synthetic_signal"]
            ml = out["pretrained_ml_signal"]
            sp_lats.append(sp.get("latency_ms", 0.0))
            ml_lats.append(ml.get("latency_ms", 0.0))

            sp_p = "AI" if sp.get("signal") in {"MODERATE", "ELEVATED"} else "REAL"
            ml_p = "AI" if ml.get("signal") in {"MODERATE", "ELEVATED"} else "REAL"
            ov = out["overall_review_status"]
            comb_p = "INCONCLUSIVE" if ov == "INCONCLUSIVE" else ("AI" if ov in {"REVIEW_SUGGESTED", "HIGH_PRIORITY_REVIEW"} else "REAL")

            labels.append(gt)
            sp_preds.append(sp_p)
            ml_preds.append(ml_p)
            comb_preds.append(comb_p)

            rec = {
                "sample_id": r["sample_id"],
                "dataset": r["dataset"],
                "ground_truth": gt,
                "spectral_score": sp.get("raw_score"),
                "spectral_signal": sp.get("signal"),
                "onnx_score": ml.get("raw_score"),
                "onnx_signal": ml.get("signal"),
                "agreement": out["detector_agreement"]["status"],
                "overall_status": ov,
            }
            per_sample.append(rec)
            if gt == "REAL" and comb_p == "AI":
                fps.append(rec)
            if gt == "AI" and comb_p == "REAL":
                fns.append(rec)
        except Exception as exc:
            per_sample.append({"sample_id": r["sample_id"], "status": "FAILED_SAMPLE", "error": str(exc)})

    summary = {
        "total_samples": len(rows),
        "spectral_only": compute_binary_metrics(sp_preds, labels),
        "onnx_only": compute_binary_metrics(ml_preds, labels),
        "combined_smartcourtroom": compute_binary_metrics(comb_preds, labels),
        "avg_spectral_latency_ms": round(sum(sp_lats) / max(1, len(sp_lats)), 2),
        "avg_onnx_latency_ms": round(sum(ml_lats) / max(1, len(ml_lats)), 2),
    }

    (res_dir / "benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for fname, data in [
        ("per_sample_results.csv", per_sample),
        ("false_positives.csv", fps),
        ("false_negatives.csv", fns),
    ]:
        if data:
            with open(res_dir / fname, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
                w.writeheader()
                w.writerows(data)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
