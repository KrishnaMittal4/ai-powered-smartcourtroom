"""Adaptive Forensic Router: Multi-Crop, Multi-Scale, and Reliability Profile."""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageOps

from pixel_image_detector import SyntheticImageDetector
from pretrained_image_detector import PretrainedImageDetector


def _consistency(signals: List[str]) -> str:
    valid = [s for s in signals if s in {"LOW", "MODERATE", "ELEVATED"}]
    if not valid:
        return "INCONCLUSIVE"
    uniq = set(valid)
    if len(uniq) == 1:
        return "HIGH"
    if len(uniq) == 2 and "LOW" not in uniq:
        return "MODERATE"
    return "LOW"


def run_multi_crop_analysis(image_path: Path) -> Dict[str, Any]:
    """Run enabled detector across FULL, CENTER, TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT."""
    pre = PretrainedImageDetector.get_instance()
    det = pre if pre.is_available() else SyntheticImageDetector.get_instance()
    if not det.is_available():
        return {"executed": False, "crop_consistency": "INCONCLUSIVE", "crops": []}

    crops_out: List[Dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert("RGB")
                w, h = rgb.size
                cw, ch = max(32, w // 2), max(32, h // 2)
                boxes = {
                    "FULL": (0, 0, w, h),
                    "CENTER": ((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2),
                    "TOP_LEFT": (0, 0, cw, ch),
                    "TOP_RIGHT": (w - cw, 0, w, ch),
                    "BOTTOM_LEFT": (0, h - ch, cw, h),
                    "BOTTOM_RIGHT": (w - cw, h - ch, w, h),
                }
                for name, box in boxes.items():
                    p = tmp / f"{name}.png"
                    rgb.crop(box).save(p)
                    res = det.analyze(p)
                    crops_out.append({
                        "crop": name,
                        "box": list(box),
                        "model": res.get("model"),
                        "raw_score": res.get("raw_score"),
                        "signal": res.get("signal", "INCONCLUSIVE"),
                    })
        return {
            "executed": True,
            "crop_consistency": _consistency([c["signal"] for c in crops_out]),
            "crops": crops_out,
        }
    except Exception as exc:
        return {"executed": False, "crop_consistency": "INCONCLUSIVE", "crops": [], "error": str(exc)}


def run_multi_scale_analysis(image_path: Path) -> Dict[str, Any]:
    """Analyze derived copies at 1024px, 512px, and 256px."""
    pre = PretrainedImageDetector.get_instance()
    det = pre if pre.is_available() else SyntheticImageDetector.get_instance()
    if not det.is_available():
        return {"executed": False, "scale_consistency": "INCONCLUSIVE", "scales": []}

    scales_out: List[Dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert("RGB")
                for target_dim in (1024, 512, 256):
                    w, h = rgb.size
                    scale = target_dim / float(max(w, h))
                    resized = rgb.resize((max(32, int(w * scale)), max(32, int(h * scale))), Image.Resampling.BILINEAR)
                    p = tmp / f"scale_{target_dim}.png"
                    resized.save(p)
                    res = det.analyze(p)
                    scales_out.append({
                        "scale_px": target_dim,
                        "signal": res.get("signal", "INCONCLUSIVE"),
                        "raw_score": res.get("raw_score"),
                    })
        return {
            "executed": True,
            "scale_consistency": _consistency([s["signal"] for s in scales_out]),
            "scales": scales_out,
        }
    except Exception as exc:
        return {"executed": False, "scale_consistency": "INCONCLUSIVE", "scales": [], "error": str(exc)}


def run_adaptive_forensic_router(
    image_path: Path,
    spectral_signal: str,
    pretrained_signal: str,
    agreement_status: str,
) -> Dict[str, Any]:
    """Bounded router: early-stop on clear low-risk agreement, else escalate to multi-crop & multi-scale."""
    stages = ["GLOBAL"]
    if spectral_signal == "LOW" and pretrained_signal in {"LOW", "INCONCLUSIVE"} and agreement_status != "DISAGREEMENT":
        return {
            "stages_executed": stages,
            "early_stopped": True,
            "multi_crop_analysis": {"executed": False, "crop_consistency": "INCONCLUSIVE", "reason": "Early-stopped on clear low-risk global agreement"},
            "multi_scale_analysis": {"executed": False, "scale_consistency": "INCONCLUSIVE", "reason": "Early-stopped on clear low-risk global agreement"},
        }

    stages.append("MULTI_CROP")
    mc = run_multi_crop_analysis(image_path)
    stages.append("MULTI_SCALE")
    ms = run_multi_scale_analysis(image_path)
    return {
        "stages_executed": stages,
        "early_stopped": False,
        "multi_crop_analysis": mc,
        "multi_scale_analysis": ms,
    }
