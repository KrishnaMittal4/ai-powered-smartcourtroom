"""SMOGY Enhancement Experiment: Validation Sweep -> Freeze Policy -> Untouched Test."""
from __future__ import annotations

import csv
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageOps

os.environ["ENABLE_ADVANCED_FORENSIC_MODE"] = "true"
os.environ["PRETRAINED_DETECTOR_ONNX_PATH"] = "models/smogy_detector/detector.onnx"
os.environ["PRETRAINED_DETECTOR_MODEL_ID"] = "onnx-community/SMOGY-Ai-images-detector-ONNX"

from pretrained_image_detector import PretrainedImageDetector
from run_forensic_benchmark import compute_binary_metrics


def infer_tta(det: PretrainedImageDetector, path: Path) -> Dict[str, Any]:
    t0 = time.perf_counter()
    s_orig = float(det.analyze(path).get("raw_score") or 0.0)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        with Image.open(path) as raw:
            rgb = ImageOps.exif_transpose(raw).convert("RGB")
            w, h = rgb.size
            p_flip = tmp_p / "flip.jpg"
            ImageOps.mirror(rgb).save(p_flip, quality=92)
            s_flip = float(det.analyze(p_flip).get("raw_score") or 0.0)

            cw, ch = max(32, int(w * 0.85)), max(32, int(h * 0.85))
            left, top = (w - cw) // 2, (h - ch) // 2
            p_crop = tmp_p / "crop.jpg"
            rgb.crop((left, top, left + cw, top + ch)).save(p_crop, quality=92)
            s_crop = float(det.analyze(p_crop).get("raw_score") or 0.0)
    mean_s = (s_orig + s_flip + s_crop) / 3.0
    spread = max(s_orig, s_flip, s_crop) - min(s_orig, s_flip, s_crop)
    stability = "HIGH" if spread < 0.15 else "MODERATE" if spread < 0.35 else "LOW"
    return {
        "single": s_orig,
        "tta_mean": round(mean_s, 4),
        "stability": stability,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def eval_split(det: PretrainedImageDetector, manifest_path: Path) -> List[Dict[str, Any]]:
    with open(manifest_path, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        res = infer_tta(det, Path(r["relative_path"]))
        out.append({"sample_id": r["sample_id"], "gt": r["ground_truth"], **res})
    return out


def score_at_thresh(records: List[Dict[str, Any]], key: str, thresh: float) -> Dict[str, Any]:
    preds = ["AI" if r[key] >= thresh else "REAL" for r in records]
    labels = [r["gt"] for r in records]
    return compute_binary_metrics(preds, labels)


def main() -> None:
    det = PretrainedImageDetector.get_instance()
    res_dir = Path("evaluation_data/smogy_enhancement/results")

    val_recs = eval_split(det, res_dir / "validation_manifest.csv")
    val_base = score_at_thresh(val_recs, "single", 0.55)

    # Sweep thresholds on TTA mean on VALIDATION ONLY
    sweep = {}
    best_th, best_f1 = 0.55, -1.0
    for th in (0.40, 0.50, 0.55, 0.65, 0.75, 0.85):
        m = score_at_thresh(val_recs, "tta_mean", th)
        sweep[str(th)] = m
        if m["f1"] > best_f1:
            best_f1 = m["f1"]
            best_th = th

    # Freeze policy and evaluate on untouched TEST
    test_recs = eval_split(det, res_dir / "test_manifest.csv")
    test_base = score_at_thresh(test_recs, "single", 0.55)
    test_enh = score_at_thresh(test_recs, "tta_mean", best_th)

    summary = {
        "policy_version": "SMOGY_ENHANCED_V1",
        "frozen_threshold": best_th,
        "validation_baseline": val_base,
        "validation_tta_sweep": sweep,
        "test_baseline": test_base,
        "test_enhanced": test_enh,
        "avg_tta_latency_ms": round(sum(r["latency_ms"] for r in test_recs) / max(1, len(test_recs)), 2),
    }
    (res_dir / "final_comparison.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
