"""Visual Forensic Localization & Explainability.

Provides normalized regional forensic signals (3x3 default, 4x4 deep mode)
and derived in-memory image previews without mutating original evidence.
Highlighted regions indicate stronger forensic signals, NOT proof of AI editing.
"""
from __future__ import annotations

import base64
import io
import tempfile
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageOps

from pixel_image_detector import SyntheticImageDetector


@dataclass
class RegionalForensicSignal:
    region_id: str
    normalized_x: float
    normalized_y: float
    normalized_width: float
    normalized_height: float
    signal_type: str  # SPECTRAL | SYNTHETIC_ML | ELA | COMBINED_FORENSIC
    raw_score: float | None
    normalized_score: float | None
    signal_band: str  # LOW | MODERATE | ELEVATED | INCONCLUSIVE
    detector: str
    detector_version: str
    reliability: str
    reasons: List[str]
    executed: bool
    limitations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def generate_regional_forensic_map(
    image_path: Path,
    grid: str = "3x3",
    include_preview: bool = True,
) -> Dict[str, Any]:
    """Generate normalized regional forensic signals without mutating original file."""
    t0 = time.perf_counter()
    n = 4 if grid == "4x4" else 3
    detector = SyntheticImageDetector.get_instance()
    if not detector.is_available():
        return {
            "executed": False,
            "method": "REGIONAL_PATCH_ANALYSIS",
            "grid": f"{n}x{n}",
            "regions": [],
            "top_regions": [],
            "limitations": ["Regional spectral detector unavailable."],
        }

    regions: List[Dict[str, Any]] = []
    preview_b64 = None
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert("RGB")
                w, h = rgb.size
                if include_preview:
                    prev = rgb.copy()
                    prev.thumbnail((512, 512), Image.Resampling.BILINEAR)
                    buf = io.BytesIO()
                    prev.save(buf, format="JPEG", quality=82)
                    preview_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

                idx = 1
                for r in range(n):
                    for c in range(n):
                        x0 = int(round(c * w / n))
                        y0 = int(round(r * h / n))
                        x1 = int(round((c + 1) * w / n))
                        y1 = int(round((r + 1) * h / n))
                        tile_p = tmp / f"R{idx}.png"
                        rgb.crop((x0, y0, max(x0 + 16, x1), max(y0 + 16, y1))).save(tile_p)
                        res = detector.analyze(tile_p)
                        raw_s = res.get("raw_score")
                        band = res.get("signal", "INCONCLUSIVE")
                        regions.append(
                            RegionalForensicSignal(
                                region_id=f"R{idx}",
                                normalized_x=round(c / n, 4),
                                normalized_y=round(r / n, 4),
                                normalized_width=round(1.0 / n, 4),
                                normalized_height=round(1.0 / n, 4),
                                signal_type="SPECTRAL",
                                raw_score=raw_s,
                                normalized_score=raw_s,
                                signal_band=band,
                                detector=res.get("model", "numpy-spectral-forensic-v1"),
                                detector_version=res.get("model_version", "v1"),
                                reliability="MODERATE" if band != "INCONCLUSIVE" else "LOW",
                                reasons=[f"Spectral residual in R{idx} scored {raw_s} ({band})."] if raw_s is not None else [],
                                executed=bool(res.get("executed")),
                                limitations=["Highlighted regions indicate stronger forensic signals and do not by themselves prove that those pixels were AI-generated or manipulated."],
                            ).to_dict()
                        )
                        idx += 1

        top_regions = sorted(
            [rg for rg in regions if rg["normalized_score"] is not None],
            key=lambda x: x["normalized_score"],
            reverse=True,
        )[:4]

        return {
            "executed": True,
            "method": "REGIONAL_PATCH_ANALYSIS",
            "grid": f"{n}x{n}",
            "patch_count": len(regions),
            "detectors": ["numpy-spectral-forensic-v1"],
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "preview_b64": preview_b64,
            "regions": regions,
            "top_regions": [{"region_id": tr["region_id"], "signal_band": tr["signal_band"], "normalized_score": tr["normalized_score"]} for tr in top_regions],
            "limitations": ["Highlighted regions indicate stronger forensic signals and do not by themselves prove that those pixels were AI-generated or manipulated."],
        }
    except Exception as exc:
        return {
            "executed": False,
            "method": "REGIONAL_PATCH_ANALYSIS",
            "grid": f"{n}x{n}",
            "regions": [],
            "top_regions": [],
            "error": str(exc),
            "limitations": ["Regional analysis failed."],
        }
