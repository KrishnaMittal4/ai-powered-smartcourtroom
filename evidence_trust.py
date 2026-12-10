"""Trust-Aware Multimodal Legal Evidence Intelligence (Stages 1 & 3).

Implements:
- EvidenceTrustProfile (11 independent dimensions, uncertainty-first)
- Detection Stability (ORIGINAL, JPEG, RESIZED, 85% CROP)
- Regional Synthetic-Signal Map (3x3 tile-level explainability)
- Evidence Corroboration Engine (with duplicate-source deduplication)
- PrecedentTreatmentAnalyzer (Stage 3: Authority Trust)
"""
from __future__ import annotations

import io
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageOps

from pixel_image_detector import SyntheticImageDetector


@dataclass
class EvidenceTrustProfile:
    integrity_status: str = "UNAVAILABLE"
    provenance_status: str = "NOT_PRESENT"
    metadata_status: str = "UNAVAILABLE"
    spectral_synthetic_signal: str = "INCONCLUSIVE"
    pretrained_ml_signal: str = "INCONCLUSIVE"
    manipulation_signal: str = "INCONCLUSIVE"
    detection_stability: str = "INCONCLUSIVE"
    corroboration_status: str = "UNRESOLVED"
    contradiction_count: int = 0
    timeline_consistency: str = "CONSISTENT"
    human_review_status: str = "PENDING"
    overall_review_status: str = "INCONCLUSIVE"
    detector_disagreement: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def resolve_uncertainty_first(
    spectral_signal: str,
    pretrained_signal: str,
    stability: str,
) -> Dict[str, Any]:
    """Prefer INCONCLUSIVE when detectors disagree or stability is LOW."""
    disagreement = (
        spectral_signal in {"LOW", "ELEVATED"}
        and pretrained_signal in {"LOW", "ELEVATED"}
        and spectral_signal != pretrained_signal
    )
    if disagreement or stability == "LOW":
        return {
            "disagreement": disagreement,
            "recommended_status": "INCONCLUSIVE",
            "reason": "Detectors disagree or transformation stability is LOW; human review recommended.",
        }
    return {"disagreement": False, "recommended_status": None, "reason": ""}


def compute_detector_agreement(
    spectral_signal: str,
    pretrained_signal: str,
    stability: str = "INCONCLUSIVE",
) -> Dict[str, Any]:
    """Classify agreement across independent forensic detectors."""
    valid = [s for s in (spectral_signal, pretrained_signal) if s in {"LOW", "MODERATE", "ELEVATED"}]
    if len(valid) < 2:
        return {
            "status": "INSUFFICIENT_SIGNALS",
            "reason": "Only one detector executed; agreement requires at least two independent detectors.",
        }
    if spectral_signal == pretrained_signal and stability in {"HIGH", "MODERATE"}:
        return {"status": "HIGH_AGREEMENT", "reason": f"Both detectors report {spectral_signal} with {stability} stability."}
    if spectral_signal == pretrained_signal:
        return {"status": "PARTIAL_AGREEMENT", "reason": f"Both detectors report {spectral_signal}, but stability is {stability}."}
    if {spectral_signal, pretrained_signal} == {"LOW", "ELEVATED"}:
        return {"status": "DISAGREEMENT", "reason": f"Spectral ({spectral_signal}) and Pretrained ({pretrained_signal}) disagree."}
    return {"status": "PARTIAL_AGREEMENT", "reason": f"Spectral ({spectral_signal}) vs Pretrained ({pretrained_signal})."}


def evaluate_synthetic_content_policy(
    spectral_signal: str,
    pretrained_signal: str,
    agreement_status: str,
    stability: str = "INCONCLUSIVE",
    pretrained_executed: bool = True,
    c2pa_verified: bool = False,
    camera_origin_support: str = "INCONCLUSIVE",
) -> Dict[str, Any]:
    """Pretrained-Primary Forensic Fusion Policy.

    - Pretrained ONNX = PRIMARY_SYNTHETIC_CLASSIFIER
    - Spectral = SECONDARY_FORENSIC_HEURISTIC
    - Keeps classification separate from reliability and detector agreement.
    """
    sp = spectral_signal if spectral_signal in {"LOW", "MODERATE", "ELEVATED"} else "INCONCLUSIVE"
    ml = pretrained_signal if pretrained_signal in {"LOW", "MODERATE", "ELEVATED"} else "INCONCLUSIVE"

    # Standard Mode / Model Failure: Pretrained ML did not execute
    if not pretrained_executed or ml == "INCONCLUSIVE":
        return {
            "primary_detector": "PRETRAINED_ML",
            "primary_detector_status": "UNAVAILABLE",
            "secondary_detector": "SPECTRAL_HEURISTIC",
            "synthetic_content_assessment": "LIMITED_FORENSIC_SCREENING",
            "synthetic_assessment_reliability": "LOW",
            "recommended_overall_status": "INCONCLUSIVE",
            "reason": "Learned synthetic-content classifier was not executed in this mode; limited spectral screening only.",
        }

    # Conflicting verified provenance or strong camera-origin
    has_strong_conflict = c2pa_verified or (camera_origin_support == "STRONG" and sp == "LOW")

    if ml == "ELEVATED":
        if has_strong_conflict:
            rel = "LOW"
            reason = "Primary pretrained detector produced ELEVATED, but verified provenance or strong camera-origin indicators conflict."
        elif sp == "ELEVATED" and stability != "LOW":
            rel = "HIGH"
            reason = "Primary pretrained detector and secondary spectral heuristic both produced ELEVATED signals."
        elif sp == "LOW":
            rel = "MODERATE"
            reason = "Primary pretrained detector produced ELEVATED; secondary spectral heuristic produced LOW (disagreement preserved)."
        else:
            rel = "MODERATE"
            reason = f"Primary pretrained detector produced ELEVATED (spectral={sp})."
        return {
            "primary_detector": "PRETRAINED_ML",
            "primary_detector_status": "EXECUTED",
            "secondary_detector": "SPECTRAL_HEURISTIC",
            "synthetic_content_assessment": "ELEVATED_SYNTHETIC_SIGNAL",
            "synthetic_assessment_reliability": rel,
            "recommended_overall_status": "REVIEW_SUGGESTED",
            "reason": reason,
        }

    if ml == "MODERATE":
        rel = "MODERATE" if sp in {"MODERATE", "ELEVATED"} else "LOW"
        return {
            "primary_detector": "PRETRAINED_ML",
            "primary_detector_status": "EXECUTED",
            "secondary_detector": "SPECTRAL_HEURISTIC",
            "synthetic_content_assessment": "POSSIBLE_SYNTHETIC_CONTENT",
            "synthetic_assessment_reliability": rel,
            "recommended_overall_status": "REVIEW_SUGGESTED",
            "reason": f"Primary pretrained detector produced MODERATE signal (spectral={sp}).",
        }

    # ml == "LOW"
    rel = "HIGH" if sp == "LOW" else "MODERATE"
    return {
        "primary_detector": "PRETRAINED_ML",
        "primary_detector_status": "EXECUTED",
        "secondary_detector": "SPECTRAL_HEURISTIC",
        "synthetic_content_assessment": "NO_SIGNIFICANT_SIGNAL",
        "synthetic_assessment_reliability": rel,
        "recommended_overall_status": "NO_SIGNIFICANT_INDICATORS",
        "reason": "",
    }


def compute_detection_stability(image_path: Path) -> Dict[str, Any]:
    """Run enabled detector on ORIGINAL, JPEG, RESIZED, and 85% CROP derived variants."""
    detector = SyntheticImageDetector.get_instance()
    if not detector.is_available():
        return {"executed": False, "stability": "INCONCLUSIVE", "variants": {}}

    variants: Dict[str, str] = {}
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert("RGB")
                w, h = rgb.size

                p_orig = tmp / "orig.png"
                rgb.save(p_orig)
                variants["ORIGINAL"] = detector.analyze(p_orig).get("signal", "INCONCLUSIVE")

                p_jpeg = tmp / "recomp.jpg"
                rgb.save(p_jpeg, format="JPEG", quality=75)
                variants["JPEG_RECOMPRESSED"] = detector.analyze(p_jpeg).get("signal", "INCONCLUSIVE")

                p_res = tmp / "resized.png"
                rgb.resize((max(32, w // 2), max(32, h // 2)), Image.Resampling.BILINEAR).save(p_res)
                variants["RESIZED"] = detector.analyze(p_res).get("signal", "INCONCLUSIVE")

                cw, ch = max(32, int(w * 0.85)), max(32, int(h * 0.85))
                left, top = (w - cw) // 2, (h - ch) // 2
                p_crop = tmp / "crop85.png"
                rgb.crop((left, top, left + cw, top + ch)).save(p_crop)
                variants["CROP_85"] = detector.analyze(p_crop).get("signal", "INCONCLUSIVE")

        unique = set(variants.values()) - {"INCONCLUSIVE"}
        if len(unique) <= 1 and unique:
            stability = "HIGH"
        elif len(unique) == 2 and "LOW" not in unique:
            stability = "MODERATE"
        else:
            stability = "LOW"
        return {"executed": True, "stability": stability, "variants": variants}
    except Exception as exc:
        return {"executed": False, "stability": "INCONCLUSIVE", "variants": variants, "error": str(exc)}


def compute_regional_synthetic_map(image_path: Path) -> Dict[str, Any]:
    """3x3 tile-level explainability ('Regional Synthetic-Signal Map', not 'Fake Region Map')."""
    detector = SyntheticImageDetector.get_instance()
    if not detector.is_available():
        return {"executed": False, "title": "Regional Synthetic-Signal Map", "tiles": []}

    tiles: List[Dict[str, Any]] = []
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with Image.open(image_path) as raw:
                rgb = ImageOps.exif_transpose(raw).convert("RGB")
                w, h = rgb.size
                tw, th = max(16, w // 3), max(16, h // 3)
                for r in range(3):
                    for c in range(3):
                        box = (c * tw, r * th, (c + 1) * tw if c < 2 else w, (r + 1) * th if r < 2 else h)
                        tile_path = tmp / f"tile_{r}_{c}.png"
                        rgb.crop(box).save(tile_path)
                        res = detector.analyze(tile_path)
                        tiles.append({
                            "row": r,
                            "col": c,
                            "raw_score": res.get("raw_score"),
                            "signal": res.get("signal", "INCONCLUSIVE"),
                        })
        return {
            "executed": True,
            "title": "Regional Synthetic-Signal Map",
            "tiles": tiles,
            "limitation": "Indicates where detector signals are strongest; does not prove manipulation.",
        }
    except Exception as exc:
        return {"executed": False, "title": "Regional Synthetic-Signal Map", "tiles": [], "error": str(exc)}


def evaluate_evidence_corroboration(sources: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare sources and deduplicate identical underlying hashes/copies."""
    seen_hashes: set[str] = set()
    seen_names: set[str] = set()
    corroborating: List[Dict[str, Any]] = []
    contradicting: List[Dict[str, Any]] = []
    unresolved: List[Dict[str, Any]] = []
    notes: List[str] = []

    for s in (sources or []):
        h = s.get("sha256") or s.get("file_hash")
        name = str(s.get("document_name") or s.get("filename") or "").strip().lower()
        normalized_name = name
        for suffix in (" copy", "-copy", "_copy", "(1)", "(2)", "-1", "_1"):
            normalized_name = normalized_name.replace(suffix, "")
        stem = normalized_name.rsplit(".", 1)[0] if "." in normalized_name else normalized_name
        if h and h in seen_hashes:
            notes.append(f"Duplicate copy of {s.get('document_name', 'document')} (sha256={h[:8]}…) excluded from independent corroboration count.")
            continue
        if not h and stem and stem in seen_names:
            notes.append(f"Possible derived copy of {s.get('document_name', 'document')} excluded until independent provenance is established.")
            continue
        if h:
            seen_hashes.add(h)
        if stem:
            seen_names.add(stem)
        rel = str(s.get("relationship") or "UNRESOLVED").upper()
        if rel in {"SUPPORTS", "CORROBORATES"}:
            corroborating.append(s)
        elif rel == "CONTRADICTS":
            contradicting.append(s)
        else:
            unresolved.append(s)

    status = "STRONG" if len(corroborating) >= 2 and not contradicting else "PARTIAL" if corroborating else "UNRESOLVED"
    independent_count = len(corroborating) + len(contradicting) + len(unresolved)
    return {
        "corroboration_status": status,
        "source_independence_status": "INDEPENDENT" if independent_count >= 2 else "SINGLE_SOURCE",
        "independent_source_count": independent_count,
        "corroborating_sources": corroborating,
        "contradicting_sources": contradicting,
        "unresolved_sources": unresolved,
        "source_independence_notes": notes,
    }


class PrecedentTreatmentAnalyzer:
    """Stage 3: Authority Trust — Precedent Treatment Analyzer (non-fabricating)."""

    ALLOWED_TREATMENTS = {"FOLLOWED", "RELIED_ON", "DISTINGUISHED", "CRITICIZED", "OVERRULED", "UNKNOWN"}

    def classify(self, citation_snippets: List[str]) -> str:
        text = " ".join(citation_snippets or []).lower()
        if not text.strip():
            return "UNKNOWN"
        if "overruled" in text:
            return "OVERRULED"
        if "distinguished" in text:
            return "DISTINGUISHED"
        if "criticized" in text or "doubted" in text:
            return "CRITICIZED"
        if "followed" in text:
            return "FOLLOWED"
        if "relied on" in text or "relied upon" in text:
            return "RELIED_ON"
        return "UNKNOWN"
