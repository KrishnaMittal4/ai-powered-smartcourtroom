"""Versioned Local Source Fingerprint Knowledge Registry."""
from __future__ import annotations

from typing import Dict

REGISTRY_VERSION = "1.0.0"

# Validation statuses: VERIFIED_STANDARD | DOCUMENTED | EXPERIMENTALLY_OBSERVED | UNVALIDATED
FINGERPRINT_REGISTRY: Dict[str, Dict[str, str]] = {
    "c2pa_verified": {
        "marker": "C2PA Content Credentials",
        "category": "PROVENANCE",
        "source": "C2PA",
        "confidence_level": "HIGH",
        "validation_status": "VERIFIED_STANDARD",
        "notes": "Cryptographically signed provenance manifest.",
    },
    "comfyui_workflow": {
        "marker": r"\bcomfyui\b",
        "category": "WORKFLOW",
        "source": "ComfyUI",
        "family": "SDXL",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "ComfyUI node-graph workflow metadata.",
    },
    "a1111_parameters": {
        "marker": r"\bautomatic1111\b|\ba1111\b|negative prompt:",
        "category": "WORKFLOW",
        "source": "Automatic1111",
        "family": "STABLE_DIFFUSION",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "Automatic1111 WebUI generation parameters.",
    },
    "sdxl_marker": {
        "marker": r"\bsdxl\b|stable\s*diffusion\s*xl",
        "category": "GENERATOR",
        "source": "SDXL",
        "family": "SDXL",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "Embedded SDXL model identifier.",
    },
    "openai_marker": {
        "marker": r"\bopenai\b|\bdall[- ]?e\b",
        "category": "GENERATOR",
        "source": "OPENAI",
        "family": "OPENAI",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "Embedded OpenAI/DALL-E string (modifiable).",
    },
    "midjourney_marker": {
        "marker": r"\bmidjourney\b",
        "category": "GENERATOR",
        "source": "MIDJOURNEY",
        "family": "MIDJOURNEY",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "Embedded Midjourney string (modifiable).",
    },
    "flux_marker": {
        "marker": r"\bflux(?:\.1)?\b",
        "category": "GENERATOR",
        "source": "FLUX",
        "family": "FLUX",
        "confidence_level": "MODERATE",
        "validation_status": "DOCUMENTED",
        "notes": "Embedded Flux identifier (modifiable).",
    },
    "photoshop_editor": {
        "marker": r"adobe\s*photoshop",
        "category": "EDITOR",
        "source": "Adobe Photoshop",
        "confidence_level": "MODERATE",
        "validation_status": "VERIFIED_STANDARD",
        "notes": "Editing/processing software trace.",
    },
    "lightroom_editor": {
        "marker": r"adobe\s*lightroom",
        "category": "EDITOR",
        "source": "Adobe Lightroom",
        "confidence_level": "MODERATE",
        "validation_status": "VERIFIED_STANDARD",
        "notes": "Photo processing software trace.",
    },
}
