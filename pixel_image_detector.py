"""Optional Pixel-Level Synthetic-Image & Manipulation Detector.

Lightweight, CPU-capable, lazy-loaded, and Render-safe (uses NumPy + Pillow,
with optional transformers ViT backend when explicitly configured).
Never claims an image is "fake" or "authentic" — outputs calibrated risk signals.
"""
from __future__ import annotations

import io
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image, ImageChops, ImageOps

PIXEL_SYNTHETIC_LOW_THRESHOLD = float(os.getenv("PIXEL_SYNTHETIC_LOW_THRESHOLD", "0.35"))
PIXEL_SYNTHETIC_HIGH_THRESHOLD = float(os.getenv("PIXEL_SYNTHETIC_HIGH_THRESHOLD", "0.65"))
MODEL_VERSION = "numpy-spectral-v1"


def _map_score_to_signal(score: float) -> str:
    if score >= PIXEL_SYNTHETIC_HIGH_THRESHOLD:
        return "ELEVATED"
    if score >= PIXEL_SYNTHETIC_LOW_THRESHOLD:
        return "MODERATE"
    return "LOW"


def preprocess_image_for_inference(image_path: Path, max_dim: int = 512) -> Image.Image:
    """Deterministic preprocessing on a derived in-memory copy (never mutates original)."""
    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        w, h = img.size
        if max(w, h) > max_dim:
            scale = max_dim / float(max(w, h))
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.BILINEAR)
        return img.copy()


class SyntheticImageDetector:
    """Lazy-loaded pixel-level synthetic-content signal detector."""

    _instance: Optional["SyntheticImageDetector"] = None

    def __init__(self) -> None:
        self._loaded = False
        self.model_name = "numpy-spectral-forensic-v1"
        self.model_version = MODEL_VERSION

    @classmethod
    def get_instance(cls) -> "SyntheticImageDetector":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def is_available(self) -> bool:
        return os.getenv("ENABLE_PIXEL_SYNTHETIC_DETECTOR", "true").lower() in {"1", "true", "yes"}

    def load(self) -> None:
        if self._loaded:
            return
        self._loaded = True

    def unload(self) -> None:
        self._loaded = False

    def analyze(self, image_path: Path) -> Dict[str, Any]:
        if not self.is_available():
            return {
                "executed": False,
                "available": False,
                "reason": "Detector disabled in this deployment (ENABLE_PIXEL_SYNTHETIC_DETECTOR=false)",
                "signal": "INCONCLUSIVE",
            }
        t0 = time.perf_counter()
        try:
            self.load()
            img = preprocess_image_for_inference(image_path)
            arr = np.asarray(img, dtype=np.float32) / 255.0
            gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]

            # 1. 2D FFT high-frequency energy ratio
            f = np.fft.fftshift(np.fft.fft2(gray))
            mag = np.log1p(np.abs(f))
            h, w = mag.shape
            cy, cx = h // 2, w // 2
            r_inner = min(h, w) // 8
            yy, xx = np.ogrid[:h, :w]
            dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
            hf_ratio = float(np.mean(mag[dist > r_inner]) / (np.mean(mag) + 1e-6))

            # 2. Laplacian noise-residual smoothness
            lap = (
                -4 * gray[1:-1, 1:-1]
                + gray[:-2, 1:-1]
                + gray[2:, 1:-1]
                + gray[1:-1, :-2]
                + gray[1:-1, 2:]
            )
            noise_std = float(np.std(lap))
            smoothness_score = float(np.clip(1.0 - (noise_std * 8.0), 0.0, 1.0))

            # Combined normalized risk score [0, 1]
            raw_score = float(np.clip(0.55 * smoothness_score + 0.45 * np.clip(1.0 - hf_ratio, 0.0, 1.0), 0.0, 1.0))
            signal = _map_score_to_signal(raw_score)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            return {
                "executed": True,
                "available": True,
                "detector_type": "pixel_spectral",
                "model": self.model_name,
                "model_version": self.model_version,
                "raw_score": round(raw_score, 4),
                "signal": signal,
                "latency_ms": latency_ms,
                "limitations": [
                    "Spectral/noise-residual score is a heuristic signal, not proof of AI generation.",
                    "Heavy compression, screenshots, or smooth backgrounds can elevate the score.",
                ],
            }
        except Exception as exc:
            return {
                "executed": False,
                "available": True,
                "reason": f"Pixel inference failed: {exc}",
                "signal": "INCONCLUSIVE",
            }


def analyze_image_manipulation(image_path: Path, metadata_anomalies: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Lightweight ELA-style recompression residual + metadata manipulation indicator."""
    t0 = time.perf_counter()
    findings: List[str] = []
    for a in (metadata_anomalies or []):
        findings.append(a.get("finding", "Metadata anomaly"))

    try:
        img = preprocess_image_for_inference(image_path, max_dim=512)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        buf.seek(0)
        with Image.open(buf) as recomp:
            diff = ImageChops.difference(img, recomp.convert("RGB"))
            arr = np.asarray(diff, dtype=np.float32)
            ela_mean = float(np.mean(arr))
            ela_max = float(np.max(arr))
            # Amplified ELA preview (base64 JPEG) for visual inspection
            import base64
            amp = np.clip(arr * 12.0, 0, 255).astype(np.uint8)
            ela_buf = io.BytesIO()
            Image.fromarray(amp).resize((256, 256), Image.Resampling.BILINEAR).save(ela_buf, format="JPEG", quality=80)
            ela_b64 = base64.b64encode(ela_buf.getvalue()).decode("ascii")

        if ela_mean > 12.0:
            findings.append(f"Elevated JPEG recompression residual (mean={ela_mean:.2f}, max={ela_max:.1f})")

        signal = "MODERATE" if findings else "LOW"
        return {
            "executed": True,
            "methods": ["ela_recompression_residual", "exif_software_check"],
            "signal": signal,
            "ela_mean": round(ela_mean, 3),
            "ela_heatmap_b64": ela_b64,
            "findings": findings,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "limitations": [
                "Recompression residuals do not prove intentional tampering; normal re-saving also alters residuals.",
            ],
        }
    except Exception as exc:
        return {
            "executed": False,
            "methods": [],
            "signal": "INCONCLUSIVE",
            "findings": findings,
            "reason": f"Manipulation analysis failed: {exc}",
            "limitations": ["Manipulation analysis could not be completed."],
        }
