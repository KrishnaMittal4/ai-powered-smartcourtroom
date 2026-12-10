"""AI Source & Provenance Attribution Module.

Separates:
- Generation Source (OPENAI, MIDJOURNEY, STABLE_DIFFUSION, SDXL, FLUX, ADOBE_GENERATIVE_AI, OTHER_AI, REAL_CAMERA, UNKNOWN)
- Editing / Processing Software (Adobe Photoshop, Lightroom, GIMP, Canva, etc.)

Attribution Hierarchy:
1. VERIFIED (cryptographic C2PA provenance)
2. METADATA_BASED (embedded EXIF/XMP/PNG/workflow markers; never cryptographic proof)
3. INFERRED (optional multiclass ML attribution)
4. UNKNOWN (insufficient evidence, unseen generator, or conflict)
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

GENERATOR_FAMILIES = {
    "OPENAI", "MIDJOURNEY", "STABLE_DIFFUSION", "SDXL", "FLUX",
    "ADOBE_GENERATIVE_AI", "OTHER_AI", "REAL_CAMERA", "UNKNOWN",
}

ATTRIBUTION_LEVELS = {"VERIFIED", "METADATA_BASED", "INFERRED", "UNKNOWN"}

SOURCE_MARKERS: Dict[str, Dict[str, str]] = {
    "comfyui": {"pattern": r"\bcomfyui\b", "family": "STABLE_DIFFUSION", "type": "GENERATOR", "notes": "ComfyUI workflow metadata"},
    "automatic1111": {"pattern": r"\bautomatic1111\b|\ba1111\b", "family": "STABLE_DIFFUSION", "type": "GENERATOR", "notes": "Automatic1111 WebUI metadata"},
    "sdxl": {"pattern": r"\bsdxl\b|stable\s*diffusion\s*xl", "family": "SDXL", "type": "GENERATOR", "notes": "SDXL parameter marker"},
    "stable_diffusion": {"pattern": r"stable\s*diffusion", "family": "STABLE_DIFFUSION", "type": "GENERATOR", "notes": "Stable Diffusion marker"},
    "midjourney": {"pattern": r"\bmidjourney\b", "family": "MIDJOURNEY", "type": "GENERATOR", "notes": "Midjourney metadata marker"},
    "openai": {"pattern": r"\bopenai\b|\bdall[- ]?e\b", "family": "OPENAI", "type": "GENERATOR", "notes": "OpenAI / DALL-E marker"},
    "flux": {"pattern": r"\bflux(?:\.1)?\b", "family": "FLUX", "type": "GENERATOR", "notes": "Flux generator marker"},
    "firefly": {"pattern": r"adobe\s*firefly", "family": "ADOBE_GENERATIVE_AI", "type": "GENERATOR", "notes": "Adobe Firefly marker"},
    "photoshop": {"pattern": r"adobe\s*photoshop", "family": "Adobe Photoshop", "type": "EDITOR", "notes": "Image editing software"},
    "lightroom": {"pattern": r"adobe\s*lightroom", "family": "Adobe Lightroom", "type": "EDITOR", "notes": "Photo processing software"},
    "gimp": {"pattern": r"\bgimp\b", "family": "GIMP", "type": "EDITOR", "notes": "Image editing software"},
    "canva": {"pattern": r"\bcanva\b", "family": "Canva", "type": "EDITOR", "notes": "Design/editing software"},
}


@dataclass
class SourceAttributionProfile:
    source_category: str = "UNKNOWN"
    attribution_level: str = "UNKNOWN"
    generator_family: str = "UNKNOWN"
    generator_model: Optional[str] = None
    editing_software: Optional[str] = None
    confidence_band: str = "INCONCLUSIVE"
    reliability: str = "LOW"
    provenance_basis: str = "NONE"
    metadata_evidence: List[str] = field(default_factory=list)
    c2pa_evidence: Dict[str, Any] = field(default_factory=dict)
    ml_evidence: Dict[str, Any] = field(default_factory=lambda: {"status": "NOT_CONFIGURED"})
    conflicting_evidence: List[str] = field(default_factory=list)
    unknown_reason: str = ""
    limitations: List[str] = field(default_factory=lambda: [
        "Embedded metadata can be modified and is not cryptographic proof of origin.",
        "ML source attribution is probabilistic and cannot identify unseen generators.",
    ])

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def attribute_image_source(
    *,
    metadata: Dict[str, Any],
    c2pa_result: Dict[str, Any],
    ml_prediction: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run provenance-first source & editing-software attribution."""
    meta_blob = " ".join(str(v) for v in (metadata or {}).values() if v).lower()
    gen_family = "UNKNOWN"
    gen_evidence: List[str] = []
    editor: Optional[str] = None
    conflicts: List[str] = []

    for rule in SOURCE_MARKERS.values():
        if re.search(rule["pattern"], meta_blob, re.IGNORECASE):
            if rule["type"] == "GENERATOR" and gen_family == "UNKNOWN":
                gen_family = rule["family"]
                gen_evidence.append(rule["notes"])
            elif rule["type"] == "EDITOR" and editor is None:
                editor = rule["family"]
                gen_evidence.append(f"Editing software: {rule['family']}")

    # 1. Cryptographic C2PA provenance (highest priority)
    if (c2pa_result or {}).get("provenance_status") == "VERIFIED":
        c2pa_family = (c2pa_result or {}).get("generator_family") or gen_family
        if c2pa_family == "UNKNOWN":
            c2pa_family = "OTHER_AI"
        if ml_prediction and ml_prediction.get("generator_family") and ml_prediction["generator_family"] != c2pa_family:
            conflicts.append(f"ML attribution ({ml_prediction['generator_family']}) disagreed with cryptographically verified C2PA provenance ({c2pa_family}).")
        return SourceAttributionProfile(
            source_category="AI_GENERATED" if c2pa_family != "REAL_CAMERA" else "CAMERA",
            attribution_level="VERIFIED",
            generator_family=c2pa_family,
            editing_software=editor,
            confidence_band="HIGH",
            reliability="HIGH",
            provenance_basis="C2PA",
            metadata_evidence=gen_evidence,
            c2pa_evidence=c2pa_result,
            ml_evidence=ml_prediction or {"status": "NOT_CONFIGURED"},
            conflicting_evidence=conflicts,
        ).to_dict()

    # 2. Metadata-based attribution (never upgraded to VERIFIED)
    if gen_family != "UNKNOWN":
        return SourceAttributionProfile(
            source_category="AI_GENERATED",
            attribution_level="METADATA_BASED",
            generator_family=gen_family,
            editing_software=editor,
            confidence_band="MODERATE",
            reliability="MODERATE",
            provenance_basis="METADATA",
            metadata_evidence=gen_evidence,
            c2pa_evidence=c2pa_result or {},
            ml_evidence=ml_prediction or {"status": "NOT_CONFIGURED"},
            conflicting_evidence=conflicts,
        ).to_dict()

    # 3. Optional ML attribution (Advanced Mode only)
    ml_enabled = os.getenv("ENABLE_ML_SOURCE_ATTRIBUTION", "false").lower() in {"1", "true", "yes"}
    if ml_enabled and ml_prediction and ml_prediction.get("executed") and ml_prediction.get("generator_family") not in {None, "UNKNOWN"}:
        return SourceAttributionProfile(
            source_category="AI_GENERATED",
            attribution_level="INFERRED",
            generator_family=ml_prediction["generator_family"],
            editing_software=editor,
            confidence_band=ml_prediction.get("confidence_band", "MODERATE"),
            reliability="MODERATE",
            provenance_basis="ML_ATTRIBUTION",
            metadata_evidence=gen_evidence,
            c2pa_evidence=c2pa_result or {},
            ml_evidence=ml_prediction,
        ).to_dict()

    # 4. UNKNOWN (default when evidence is insufficient)
    return SourceAttributionProfile(
        source_category="UNKNOWN",
        attribution_level="UNKNOWN",
        generator_family="UNKNOWN",
        editing_software=editor,
        confidence_band="INCONCLUSIVE",
        reliability="LOW",
        provenance_basis="NONE",
        metadata_evidence=gen_evidence,
        c2pa_evidence=c2pa_result or {},
        ml_evidence=ml_prediction or {"status": "NOT_CONFIGURED"},
        unknown_reason="Insufficient provenance, metadata, or ML attribution evidence to identify a generator family.",
    ).to_dict()


@dataclass
class FileEncodingFingerprint:
    format: str = "UNKNOWN"
    dimensions: str = ""
    color_mode: str = ""
    icc_profile_present: bool = False
    png_chunk_keys: List[str] = field(default_factory=list)
    generation_params_present: bool = False
    jpeg_subsampling: Optional[str] = None
    metadata_presence: str = "LIMITED"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def extract_file_encoding_fingerprint(file_path: Path) -> Dict[str, Any]:
    """Extract container/encoding fingerprint without exposing private prompt text."""
    try:
        from PIL import Image
        with Image.open(file_path) as img:
            fmt = (img.format or "UNKNOWN").upper()
            info = img.info or {}
            icc = bool(info.get("icc_profile"))
            png_keys = [k for k in info.keys() if k not in {"icc_profile", "exif"}] if fmt == "PNG" else []
            has_gen_params = any(k.lower() in {"parameters", "prompt", "workflow"} for k in png_keys)
            subsampling = str(info.get("subsampling")) if fmt == "JPEG" and "subsampling" in info else None
            return FileEncodingFingerprint(
                format=fmt,
                dimensions=f"{img.width}x{img.height}",
                color_mode=img.mode,
                icc_profile_present=icc,
                png_chunk_keys=png_keys[:12],
                generation_params_present=has_gen_params,
                jpeg_subsampling=subsampling,
                metadata_presence="PRESENT" if (icc or png_keys or info.get("exif")) else "LIMITED",
            ).to_dict()
    except Exception:
        return FileEncodingFingerprint().to_dict()


def compute_source_consistency(
    declared_generator: str,
    workflow_tool: Optional[str],
    synthetic_signal: str,
    camera_origin_support: str,
) -> Dict[str, Any]:
    """Evaluate consistency between declared/workflow markers, synthetic signal, and camera-origin."""
    conflicts: List[str] = []
    if declared_generator != "UNKNOWN" or workflow_tool:
        if camera_origin_support == "STRONG":
            conflicts.append(f"Declared/workflow marker ({declared_generator or workflow_tool}) conflicts with STRONG camera-origin indicators.")
        if synthetic_signal == "LOW":
            conflicts.append(f"Declared/workflow marker ({declared_generator or workflow_tool}) conflicts with LOW synthetic-content signal.")
        if conflicts:
            return {"source_consistency": "CONFLICTING", "conflicting_signals": conflicts}
        if synthetic_signal in {"MODERATE", "ELEVATED"} and camera_origin_support in {"LIMITED", "INCONCLUSIVE"}:
            return {"source_consistency": "HIGH", "conflicting_signals": []}
        return {"source_consistency": "MODERATE", "conflicting_signals": []}
    return {"source_consistency": "INCONCLUSIVE", "conflicting_signals": []}


def build_source_fingerprint_profile(
    *,
    file_path: Path,
    metadata: Dict[str, Any],
    c2pa_result: Dict[str, Any],
    synthetic_signal: str = "INCONCLUSIVE",
    camera_origin_support: str = "INCONCLUSIVE",
) -> Dict[str, Any]:
    """Build multi-signal SourceFingerprintProfile separating generator, workflow, and editor."""
    from source_fingerprint_registry import FINGERPRINT_REGISTRY

    enc = extract_file_encoding_fingerprint(file_path)
    meta_blob = " ".join(str(v) for v in (metadata or {}).values() if v)
    # Also scan PNG chunk keys/values safely for workflow markers without storing raw prompts
    if enc.get("generation_params_present"):
        meta_blob += " parameters"

    declared_gen = "UNKNOWN"
    workflow_tool: Optional[str] = None
    editor: Optional[str] = None
    markers_found: List[str] = []

    for rule in FINGERPRINT_REGISTRY.values():
        if rule["category"] == "PROVENANCE":
            continue
        if re.search(rule["marker"], meta_blob, re.IGNORECASE):
            markers_found.append(rule["source"])
            if rule["category"] == "WORKFLOW" and workflow_tool is None:
                workflow_tool = rule["source"]
                if declared_gen == "UNKNOWN" and rule.get("family"):
                    declared_gen = rule["family"]
            elif rule["category"] == "GENERATOR" and declared_gen == "UNKNOWN":
                declared_gen = rule["source"]
            elif rule["category"] == "EDITOR" and editor is None:
                editor = rule["source"]

    verified_src = (c2pa_result or {}).get("generator_family") if (c2pa_result or {}).get("provenance_status") == "VERIFIED" else None
    cons = compute_source_consistency(declared_gen, workflow_tool, synthetic_signal, camera_origin_support)

    if verified_src:
        level = "VERIFIED"
        possible_family = verified_src
        reliability = "HIGH"
    elif declared_gen != "UNKNOWN" and cons["source_consistency"] == "CONFLICTING":
        level = "UNKNOWN"
        possible_family = "UNKNOWN"
        reliability = "LOW"
    elif workflow_tool and synthetic_signal in {"MODERATE", "ELEVATED"}:
        level = "POSSIBLE_FAMILY"
        possible_family = declared_gen
        reliability = "MODERATE"
    elif declared_gen != "UNKNOWN":
        level = "METADATA_BASED"
        possible_family = declared_gen
        reliability = "MODERATE"
    else:
        level = "UNKNOWN"
        possible_family = "UNKNOWN"
        reliability = "LOW"

    return {
        "verified_source": verified_src,
        "declared_generator": declared_gen,
        "possible_generator_family": possible_family,
        "workflow_tool": workflow_tool,
        "editing_software": editor,
        "encoding_profile": enc,
        "metadata_markers": markers_found,
        "synthetic_signal": synthetic_signal,
        "camera_origin_support": camera_origin_support,
        "source_consistency": cons["source_consistency"],
        "conflicting_signals": cons["conflicting_signals"],
        "attribution_level": level,
        "reliability": reliability,
        "unknown_reason": "" if level != "UNKNOWN" else "Insufficient or conflicting source signals.",
    }
