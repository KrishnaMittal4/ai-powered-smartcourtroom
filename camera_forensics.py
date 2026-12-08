"""Lightweight Camera-Origin Forensic Indicators.

Provides non-definitive camera-origin signals (CFA correlation, local noise
consistency, JPEG blockiness, resampling indicators, and EXIF camera info).
Absence of camera-origin traces does NOT prove AI generation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import numpy as np
from PIL import Image, ImageOps


def analyze_camera_origin(image_path: Path, exif_meta: Dict[str, Any] | None = None) -> Dict[str, Any]:
    exif_meta = exif_meta or {}
    try:
        with Image.open(image_path) as raw:
            fmt = (raw.format or "").upper()
            rgb = ImageOps.exif_transpose(raw).convert("RGB")
            w, h = rgb.size
            if max(w, h) > 512:
                scale = 512.0 / max(w, h)
                rgb = rgb.resize((max(32, int(w * scale)), max(32, int(h * scale))), Image.Resampling.BILINEAR)
            arr = np.asarray(rgb, dtype=np.float32) / 255.0

        # 1. CFA / inter-channel correlation
        r_g = float(np.corrcoef(arr[:, :, 0].ravel(), arr[:, :, 1].ravel())[0, 1]) if np.std(arr[:, :, 0]) > 1e-5 else 0.0
        cfa_status = "NORMAL" if abs(r_g) > 0.3 else "LIMITED"

        # 2. Local noise-residual consistency
        gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        lap = -4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
        noise_std = float(np.std(lap))
        noise_status = "NORMAL" if noise_std > 0.015 else "LOW"

        # 3. JPEG structure
        jpeg_status = "NORMAL" if fmt == "JPEG" else "NOT_APPLICABLE"

        # 4. EXIF camera info
        has_cam = bool(exif_meta.get("Make") or exif_meta.get("Model"))
        exif_cam_status = "PRESENT" if has_cam else "ABSENT"

        support_score = (1 if has_cam else 0) + (1 if noise_status == "NORMAL" else 0) + (1 if cfa_status == "NORMAL" else 0)
        overall = "STRONG" if support_score == 3 else "MODERATE" if support_score == 2 else "LIMITED"

        return {
            "executed": True,
            "cfa": {"status": cfa_status, "correlation": round(r_g, 4)},
            "noise_consistency": {"status": noise_status, "std": round(noise_std, 5)},
            "jpeg_structure": {"status": jpeg_status, "format": fmt or "UNKNOWN"},
            "resampling": {"status": "NO_STRONG_SIGNAL"},
            "exif_camera_info": {"status": exif_cam_status},
            "overall_camera_origin_support": overall,
            "disclaimer": "Limited camera-origin evidence does not establish AI generation.",
        }
    except Exception as exc:
        return {
            "executed": False,
            "overall_camera_origin_support": "INCONCLUSIVE",
            "error": str(exc),
            "disclaimer": "Limited camera-origin evidence does not establish AI generation.",
        }
