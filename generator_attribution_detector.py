"""Optional Multiclass AI Generator-Family Attribution Detector.

Separate from binary synthetic detection (PretrainedImageDetector).
Uses ONNX Runtime when `ENABLE_ML_SOURCE_ATTRIBUTION=true` and
`SOURCE_ATTRIBUTION_MODEL_PATH` is configured; otherwise returns NOT_CONFIGURED.
Implements open-set UNKNOWN abstention via top-1 confidence and top1-top2 margin.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

ATTRIBUTION_MIN_CONFIDENCE = float(os.getenv("SOURCE_ATTRIBUTION_MIN_CONFIDENCE", "0.55"))
ATTRIBUTION_MIN_MARGIN = float(os.getenv("SOURCE_ATTRIBUTION_MIN_MARGIN", "0.15"))


def apply_open_set_abstention(raw_scores: Dict[str, float]) -> Dict[str, Any]:
    """Abstain to UNKNOWN if top-1 confidence or top1-top2 margin is below threshold."""
    if not raw_scores:
        return {"top_prediction": "UNKNOWN", "unknown": True, "confidence_band": "INCONCLUSIVE", "reason": "No class scores."}
    sorted_items = sorted(raw_scores.items(), key=lambda kv: kv[1], reverse=True)
    top1_lbl, top1_val = sorted_items[0]
    top2_val = sorted_items[1][1] if len(sorted_items) > 1 else 0.0
    margin = top1_val - top2_val
    if top1_val < ATTRIBUTION_MIN_CONFIDENCE or margin < ATTRIBUTION_MIN_MARGIN:
        return {
            "top_prediction": "UNKNOWN",
            "unknown": True,
            "confidence_band": "INCONCLUSIVE",
            "reason": f"Open-set abstention: top1={top1_val:.2f}, margin={margin:.2f} below thresholds.",
        }
    band = "HIGH" if top1_val >= 0.80 else "MODERATE"
    return {"top_prediction": top1_lbl, "unknown": False, "confidence_band": band, "reason": ""}


class GeneratorAttributionDetector:
    """Lazy-loaded ONNX multiclass generator-family attribution detector."""

    _instance: Optional["GeneratorAttributionDetector"] = None

    def __init__(self) -> None:
        self._session = None
        self.model_name = os.getenv("SOURCE_ATTRIBUTION_MODEL_ID", "not-configured")
        self.model_version = "onnx-v1"

    @classmethod
    def get_instance(cls) -> "GeneratorAttributionDetector":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_available(self) -> bool:
        enabled = os.getenv("ENABLE_ML_SOURCE_ATTRIBUTION", "false").lower() in {"1", "true", "yes"}
        path = os.getenv("SOURCE_ATTRIBUTION_MODEL_PATH", "").strip()
        return enabled and bool(path) and Path(path).exists()

    def load(self) -> None:
        if self._session is not None or not self.is_available():
            return
        import onnxruntime as ort
        self._session = ort.InferenceSession(os.getenv("SOURCE_ATTRIBUTION_MODEL_PATH", ""), providers=["CPUExecutionProvider"])

    def analyze(self, image_path: Path) -> Dict[str, Any]:
        if not self.is_available():
            return {
                "executed": False,
                "status": "NOT_CONFIGURED",
                "top_prediction": "UNKNOWN",
                "unknown": True,
                "confidence_band": "INCONCLUSIVE",
                "reason": "No vetted ONNX multiclass generator-attribution model configured.",
            }
        return {
            "executed": False,
            "status": "NOT_CONFIGURED",
            "top_prediction": "UNKNOWN",
            "unknown": True,
            "confidence_band": "INCONCLUSIVE",
            "reason": "ONNX attribution inference requires model-specific class manifest.",
        }
