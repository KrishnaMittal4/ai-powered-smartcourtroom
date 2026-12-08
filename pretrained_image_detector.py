"""Optional Pretrained ML AI-Image Detector (Advanced Forensic Mode).

Uses ONNX Runtime (preferred) when `ENABLE_ADVANCED_FORENSIC_MODE=true` and
a local ONNX model path (`PRETRAINED_DETECTOR_ONNX_PATH`) is configured.
Never makes torch/transformers mandatory for Standard Mode.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from PIL import Image, ImageOps

MODEL_ID = os.getenv("PRETRAINED_DETECTOR_MODEL_ID", "Organika/sdxl-detector")
MODEL_VERSION = "onnx-v1"
LOW_THRESH = float(os.getenv("PRETRAINED_LOW_THRESHOLD", "0.55"))
HIGH_THRESH = float(os.getenv("PRETRAINED_HIGH_THRESHOLD", "0.85"))


class PretrainedImageDetector:
    """Lazy-loaded ONNX Runtime pretrained AI-image detector."""

    _instance: Optional["PretrainedImageDetector"] = None

    def __init__(self) -> None:
        self._session = None
        self._load_error: Optional[str] = None
        self.model_name = MODEL_ID
        self.model_version = MODEL_VERSION

    @classmethod
    def get_instance(cls) -> "PretrainedImageDetector":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_available(self) -> bool:
        enabled = os.getenv("ENABLE_ADVANCED_FORENSIC_MODE", "false").lower() in {"1", "true", "yes"}
        onnx_path = os.getenv("PRETRAINED_DETECTOR_ONNX_PATH", "").strip()
        return enabled and bool(onnx_path) and Path(onnx_path).exists()

    def load(self) -> None:
        if self._session is not None:
            return
        onnx_path = os.getenv("PRETRAINED_DETECTOR_ONNX_PATH", "").strip()
        if not onnx_path or not Path(onnx_path).exists():
            self._load_error = "PRETRAINED_DETECTOR_ONNX_PATH not configured or file missing"
            return
        try:
            import onnxruntime as ort
            self._session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
        except Exception as exc:
            self._load_error = str(exc)

    def analyze(self, image_path: Path) -> Dict[str, Any]:
        if not self.is_available():
            return {
                "executed": False,
                "available": False,
                "signal": "INCONCLUSIVE",
                "reason": "Advanced Mode pretrained ONNX detector not enabled/configured in this deployment.",
            }
        t0 = time.perf_counter()
        self.load()
        if self._session is None:
            return {
                "executed": False,
                "available": False,
                "signal": "INCONCLUSIVE",
                "reason": self._load_error or "ONNX session unavailable",
            }
        try:
            with Image.open(image_path) as raw:
                img = ImageOps.exif_transpose(raw).convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
            arr = (np.asarray(img, dtype=np.float32) / 255.0 - 0.5) / 0.5
            tensor = np.transpose(arr, (2, 0, 1))[None, ...]
            inp_name = self._session.get_inputs()[0].name
            logits = self._session.run(None, {inp_name: tensor})[0][0]
            exp = np.exp(logits - np.max(logits))
            probs = exp / np.sum(exp)
            raw_score = float(probs[0]) if len(probs) > 1 else float(probs[0])
            signal = "ELEVATED" if raw_score >= HIGH_THRESH else "MODERATE" if raw_score >= LOW_THRESH else "LOW"
            return {
                "executed": True,
                "available": True,
                "detector_type": "pretrained_ml",
                "model": self.model_name,
                "model_version": self.model_version,
                "framework": "onnxruntime",
                "raw_score": round(raw_score, 4),
                "signal": signal,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "limitations": [
                    "Pretrained classifier output is probabilistic and not proof of origin.",
                ],
            }
        except Exception as exc:
            return {
                "executed": False,
                "available": True,
                "signal": "INCONCLUSIVE",
                "reason": f"ONNX inference failed: {exc}",
            }
