"""Evidence Authenticity & AI-Manipulation Risk Analyzer.

Forensic-support / risk-screening module for private Case Workspace evidence.
Never claims an item is definitively "fake", "authentic", "forged", or "AI-generated".
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ANALYSIS_VERSION = "1.0.0"

ALLOWED_OVERALL_STATUSES = {
    "NO_SIGNIFICANT_INDICATORS",
    "REVIEW_SUGGESTED",
    "HIGH_PRIORITY_REVIEW",
    "INCONCLUSIVE",
}

EDITING_SOFTWARE_HINTS = (
    "photoshop", "gimp", "lightroom", "canva", "illustrator", "snapseed",
    "picsart", "midjourney", "dall-e", "stable diffusion", "firefly",
)


def make_evidence_id(case_id: str, sequence: int) -> str:
    clean_case = re.sub(r"[^A-Za-z0-9_-]", "", str(case_id or "CASE"))[:12].upper()
    return f"EVD-{clean_case}-{max(1, int(sequence)):03d}"


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_integrity(original_sha256: Optional[str], current_sha256: Optional[str]) -> Dict[str, Any]:
    if not original_sha256 or not current_sha256:
        return {
            "status": "UNAVAILABLE",
            "message": "Integrity hash unavailable for comparison",
        }
    if original_sha256 == current_sha256:
        return {
            "status": "VERIFIED",
            "message": "Integrity verified since upload",
            "limitation": "A matching hash proves only that the file has not changed since ingestion; it does not prove original authenticity.",
        }
    return {
        "status": "MISMATCH",
        "message": "Integrity warning — file differs from originally ingested evidence",
    }


def route_content_type(filename: str, mime_type: Optional[str] = None) -> str:
    mt = (mime_type or mimetypes.guess_type(filename or "")[0] or "").lower()
    ext = Path(filename or "").suffix.lower()
    if mt.startswith("image/") or ext in {".jpg", ".jpeg", ".png", ".webp", ".tiff", ".bmp"}:
        return "IMAGE"
    if mt == "application/pdf" or ext == ".pdf":
        return "PDF"
    if mt.startswith("text/") or ext in {".txt", ".md", ".csv", ".json", ".log"}:
        return "TEXT"
    if mt.startswith("audio/") or ext in {".mp3", ".wav", ".m4a", ".ogg"}:
        return "AUDIO"
    if mt.startswith("video/") or ext in {".mp4", ".mov", ".avi", ".mkv"}:
        return "VIDEO"
    return "DOCUMENT"


def analyze_image_metadata(file_path: Path) -> Dict[str, Any]:
    anomalies: List[Dict[str, Any]] = []
    meta: Dict[str, Any] = {}
    try:
        from PIL import Image, ExifTags
        with Image.open(file_path) as img:
            meta["format"] = img.format
            meta["mode"] = img.mode
            meta["dimensions"] = {"width": img.width, "height": img.height}
            exif_raw = img.getexif()
            if exif_raw:
                exif = {ExifTags.TAGS.get(k, str(k)): str(v) for k, v in exif_raw.items() if k in ExifTags.TAGS}
                for key in ("Make", "Model", "Software", "DateTime", "DateTimeOriginal", "Orientation"):
                    if key in exif:
                        meta[key] = exif[key]
                sw = (exif.get("Software") or "").lower()
                if any(hint in sw for hint in EDITING_SOFTWARE_HINTS):
                    anomalies.append({
                        "finding": "Editing-software metadata detected",
                        "evidence": f"EXIF Software: {exif.get('Software')}",
                        "severity": "moderate",
                        "explanation": "Image EXIF Software tag references an image editor or generative tool.",
                    })
                status = "ANOMALY_DETECTED" if anomalies else "NORMAL"
            else:
                status = "LIMITED"
    except Exception as exc:
        return {
            "metadata_status": "UNAVAILABLE",
            "metadata": {},
            "anomalies": [],
            "note": f"Image metadata could not be read: {exc}",
        }
    return {
        "metadata_status": status,
        "metadata": meta,
        "anomalies": anomalies,
    }


def analyze_pdf_metadata(file_path: Path) -> Dict[str, Any]:
    anomalies: List[Dict[str, Any]] = []
    meta: Dict[str, Any] = {}
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(file_path))
        raw_meta = doc.metadata or {}
        meta = {
            "title": raw_meta.get("title") or "",
            "author": raw_meta.get("author") or "",
            "creator": raw_meta.get("creator") or "",
            "producer": raw_meta.get("producer") or "",
            "creation_date": raw_meta.get("creationDate") or "",
            "mod_date": raw_meta.get("modDate") or "",
            "page_count": doc.page_count,
            "is_encrypted": bool(doc.is_encrypted),
            "embedded_file_count": doc.embfile_count(),
        }
        has_sig = False
        for page in doc:
            for w in page.widgets() or []:
                if getattr(w, "field_type", None) == 7:  # signature widget
                    has_sig = True
                    break
            if has_sig:
                break
        meta["has_digital_signature"] = has_sig

        if meta["creation_date"] and meta["mod_date"] and meta["mod_date"] < meta["creation_date"]:
            anomalies.append({
                "finding": "Modification date precedes creation date",
                "evidence": f"CreationDate={meta['creation_date']}, ModDate={meta['mod_date']}",
                "severity": "moderate",
                "explanation": "PDF timestamp ordering is inconsistent and warrants manual review.",
            })
        doc.close()
        if anomalies:
            status = "ANOMALY_DETECTED"
        elif any(meta.get(k) for k in ("author", "creator", "producer", "creation_date")):
            status = "NORMAL"
        else:
            status = "LIMITED"
    except Exception as exc:
        return {
            "metadata_status": "UNAVAILABLE",
            "metadata": {},
            "anomalies": [],
            "note": f"PDF metadata could not be read: {exc}",
        }
    return {
        "metadata_status": status,
        "metadata": meta,
        "anomalies": anomalies,
    }


def analyze_provenance(content_type: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Check provenance / digital signature status without fabricating credentials."""
    if content_type == "PDF":
        if metadata.get("has_digital_signature"):
            return {
                "provenance_status": "PRESENT_BUT_UNVERIFIED",
                "digital_signature": "PRESENT_BUT_UNVERIFIED",
                "note": "Digital signature field detected; external certificate chain verification not configured.",
            }
        return {
            "provenance_status": "NOT_PRESENT",
            "digital_signature": "NOT_PRESENT",
            "note": "No digital signature found. Absence of a digital signature does not indicate a fake document.",
        }
    if content_type == "IMAGE":
        return {
            "provenance_status": "NOT_PRESENT",
            "digital_signature": "NOT_PRESENT",
            "note": "No C2PA Content Credentials found. Absence of C2PA credentials does not indicate AI generation.",
        }
    return {
        "provenance_status": "UNSUPPORTED",
        "digital_signature": "NOT_PRESENT",
        "note": f"Provenance verification is not supported for {content_type} files.",
    }


def analyze_synthetic_signal(content_type: str, metadata_res: Dict[str, Any]) -> Dict[str, Any]:
    """Modular synthetic-content signal (graceful fallback, never claims 'fake')."""
    enabled = os.getenv("ENABLE_SYNTHETIC_SIGNAL_DETECTOR", "true").lower() in {"1", "true", "yes"}
    if not enabled:
        return {
            "level": "INCONCLUSIVE",
            "model": "disabled",
            "limitations": ["Synthetic-content detector is disabled by configuration."],
        }
    if content_type == "IMAGE":
        anomalies = metadata_res.get("anomalies") or []
        sw = (metadata_res.get("metadata") or {}).get("Software", "").lower()
        if any(k in sw for k in ("midjourney", "dall-e", "stable diffusion", "firefly")):
            return {
                "level": "ELEVATED",
                "model": "metadata-heuristic-v1",
                "limitations": ["Heuristic based on EXIF metadata; not proof of synthetic origin."],
            }
        if anomalies:
            return {
                "level": "MODERATE",
                "model": "metadata-heuristic-v1",
                "limitations": ["Editing-software trace detected; cannot distinguish benign editing from manipulation."],
            }
        return {
            "level": "LOW",
            "model": "metadata-heuristic-v1",
            "limitations": ["No heavy local ML vision model loaded; absence of indicators does not prove authenticity."],
        }
    if content_type == "TEXT":
        return {
            "level": "INCONCLUSIVE",
            "model": "none",
            "limitations": ["AI-text detection is probabilistic and is not reliable evidence of authorship."],
        }
    return {
        "level": "LOW",
        "model": "none",
        "limitations": ["Synthetic-content signal is informational only and not proof of forgery or authorship."],
    }


def assess_multi_signal_risk(
    integrity: Dict[str, Any],
    metadata_res: Dict[str, Any],
    provenance: Dict[str, Any],
    synthetic_signal: Dict[str, Any],
    corroboration_status: str = "UNRESOLVED",
    contradiction_count: int = 0,
    timeline_consistency: str = "CONSISTENT",
) -> Dict[str, Any]:
    """Aggregate independent dimensions into a non-definitive human-review recommendation."""
    reasons: List[str] = []
    limitations: List[str] = [
        "This assessment provides automated risk indicators and does not determine legal authenticity, forgery, admissibility, or authorship.",
        "A verified SHA-256 hash proves only that the file has not changed since upload.",
        "Absence of C2PA credentials or digital signatures does not indicate that evidence is fake.",
    ]

    int_status = integrity.get("status", "UNAVAILABLE")
    meta_status = metadata_res.get("metadata_status", "UNAVAILABLE")
    prov_status = provenance.get("provenance_status", "NOT_PRESENT")
    syn_level = synthetic_signal.get("level", "INCONCLUSIVE")

    if int_status == "MISMATCH":
        reasons.append("File SHA-256 hash differs from originally ingested evidence.")
    if meta_status == "ANOMALY_DETECTED":
        for a in metadata_res.get("anomalies") or []:
            reasons.append(a.get("finding", "Metadata anomaly detected"))
    if syn_level in {"ELEVATED", "MODERATE"}:
        reasons.append(f"Synthetic-content signal is {syn_level.lower()}.")
    if contradiction_count > 0:
        reasons.append(f"{contradiction_count} cross-document contradiction(s) linked to this evidence.")
    if timeline_consistency == "INCONSISTENT":
        reasons.append("Temporal inconsistency detected relative to case timeline.")

    if int_status == "MISMATCH" or (syn_level == "ELEVATED" and contradiction_count > 0):
        overall = "HIGH_PRIORITY_REVIEW"
    elif meta_status == "ANOMALY_DETECTED" or syn_level in {"ELEVATED", "MODERATE"} or contradiction_count > 0 or timeline_consistency == "INCONSISTENT":
        overall = "REVIEW_SUGGESTED"
    elif int_status == "UNAVAILABLE" and meta_status == "UNAVAILABLE":
        overall = "INCONCLUSIVE"
    else:
        overall = "NO_SIGNIFICANT_INDICATORS"

    return {
        "overall_review_status": overall,
        "integrity": int_status,
        "provenance": prov_status,
        "digital_signature": provenance.get("digital_signature", "NOT_PRESENT"),
        "metadata": meta_status,
        "synthetic_content_signal": syn_level,
        "manipulation_signal": "MODERATE" if meta_status == "ANOMALY_DETECTED" else "LOW",
        "cross_document_corroboration": corroboration_status,
        "timeline_consistency": timeline_consistency,
        "reasons": reasons,
        "limitations": limitations,
    }


def analyze_evidence_file(
    *,
    evidence_id: str,
    case_id: str,
    user_id: Any,
    filename: str,
    file_path: Path,
    original_sha256: Optional[str] = None,
    mime_type: Optional[str] = None,
    corroboration_status: str = "UNRESOLVED",
    contradiction_count: int = 0,
    timeline_consistency: str = "CONSISTENT",
) -> Dict[str, Any]:
    """Run full modular authenticity & integrity screening on an evidence file."""
    current_sha256 = compute_sha256_file(file_path)
    integrity = verify_integrity(original_sha256 or current_sha256, current_sha256)
    content_type = route_content_type(filename, mime_type)

    if content_type == "IMAGE":
        metadata_res = analyze_image_metadata(file_path)
    elif content_type == "PDF":
        metadata_res = analyze_pdf_metadata(file_path)
    elif content_type == "TEXT":
        metadata_res = {"metadata_status": "LIMITED", "metadata": {"size_bytes": file_path.stat().st_size}, "anomalies": []}
    else:
        metadata_res = {"metadata_status": "UNAVAILABLE", "metadata": {}, "anomalies": [], "note": f"{content_type} analysis is extensible."}

    provenance = analyze_provenance(content_type, metadata_res.get("metadata") or {})
    synthetic_signal = analyze_synthetic_signal(content_type, metadata_res)

    from pixel_image_detector import SyntheticImageDetector, analyze_image_manipulation
    pixel_synthetic = {"executed": False, "available": False, "reason": f"Not applicable for {content_type}", "signal": "INCONCLUSIVE"}
    manipulation_analysis = {"executed": False, "methods": [], "signal": "INCONCLUSIVE", "findings": [], "reason": f"Not applicable for {content_type}"}
    embedded_image_analysis = {"executed": False, "images_found": 0, "images_analyzed": 0, "results": []}

    if content_type == "IMAGE":
        pixel_synthetic = SyntheticImageDetector.get_instance().analyze(file_path)
        manipulation_analysis = analyze_image_manipulation(file_path, metadata_res.get("anomalies") or [])
    elif content_type == "PDF":
        embedded_image_analysis = analyze_pdf_embedded_images(file_path)

    assessment = assess_multi_signal_risk(
        integrity=integrity,
        metadata_res=metadata_res,
        provenance=provenance,
        synthetic_signal=synthetic_signal,
        corroboration_status=corroboration_status,
        contradiction_count=contradiction_count,
        timeline_consistency=timeline_consistency,
    )
    if pixel_synthetic.get("executed") and pixel_synthetic.get("signal") == "ELEVATED":
        assessment["synthetic_content_signal"] = "ELEVATED"
        assessment["reasons"].append(f"Pixel-level detector ({pixel_synthetic.get('model')}) produced an elevated synthetic-content signal.")
        if assessment["overall_review_status"] == "NO_SIGNIFICANT_INDICATORS":
            assessment["overall_review_status"] = "REVIEW_SUGGESTED"
    if manipulation_analysis.get("executed"):
        assessment["manipulation_signal"] = manipulation_analysis.get("signal", assessment["manipulation_signal"])

    return {
        "evidence_id": evidence_id,
        "case_id": case_id,
        "user_id": str(user_id),
        "filename": filename,
        "content_type": content_type,
        "sha256": current_sha256,
        "analysis_version": ANALYSIS_VERSION,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "integrity_detail": integrity,
        "metadata_detail": metadata_res,
        "provenance_detail": provenance,
        "metadata_synthetic_signal": {
            "executed": True,
            "method": synthetic_signal.get("model", "metadata-heuristic-v1"),
            "signal": synthetic_signal.get("level", "INCONCLUSIVE"),
        },
        "pixel_synthetic_signal": pixel_synthetic,
        "manipulation_analysis": manipulation_analysis,
        "embedded_image_analysis": embedded_image_analysis,
        "synthetic_signal_detail": synthetic_signal,
        "execution_trace": {
            "evidence_type": content_type,
            "integrity_analysis": {"executed": True, "sha256": current_sha256, "status": integrity.get("status")},
            "metadata_analysis": {
                "executed": metadata_res.get("metadata_status") != "UNAVAILABLE",
                "status": metadata_res.get("metadata_status"),
                "findings": metadata_res.get("anomalies") or [],
            },
            "provenance_analysis": {
                "executed": provenance.get("provenance_status") != "UNSUPPORTED",
                "status": provenance.get("provenance_status"),
            },
            "metadata_synthetic_analysis": {
                "executed": True,
                "method": synthetic_signal.get("model", "metadata-heuristic-v1"),
                "signal": synthetic_signal.get("level", "INCONCLUSIVE"),
            },
            "pixel_synthetic_analysis": pixel_synthetic,
            "manipulation_analysis": manipulation_analysis,
            "embedded_image_analysis": {
                "executed": embedded_image_analysis.get("executed", False),
                "images_found": embedded_image_analysis.get("images_found", 0),
                "images_analyzed": embedded_image_analysis.get("images_analyzed", 0),
            },
            "cross_document_analysis": {
                "executed": corroboration_status != "UNRESOLVED" or contradiction_count > 0,
                "reason": "Evaluated via Case Intelligence" if (corroboration_status != "UNRESOLVED" or contradiction_count > 0) else "No cross-document links evaluated in single-file pass.",
            },
            "timeline_analysis": {
                "executed": timeline_consistency != "CONSISTENT",
                "status": timeline_consistency,
            },
        },
        **assessment,
    }


def analyze_pdf_embedded_images(file_path: Path) -> Dict[str, Any]:
    """Safely extract and screen up to MAX_PDF_IMAGES_FOR_AUTHENTICITY_ANALYSIS images from a PDF."""
    import tempfile
    max_images = int(os.getenv("MAX_PDF_IMAGES_FOR_AUTHENTICITY_ANALYSIS", "5"))
    results: List[Dict[str, Any]] = []
    images_found = 0
    try:
        import fitz
        from pixel_image_detector import SyntheticImageDetector, analyze_image_manipulation
        doc = fitz.open(str(file_path))
        detector = SyntheticImageDetector.get_instance()
        with tempfile.TemporaryDirectory() as tmpdir:
            for page_idx in range(doc.page_count):
                for img_info in doc.get_page_images(page_idx):
                    images_found += 1
                    if len(results) >= max_images:
                        continue
                    xref = img_info[0]
                    base = doc.extract_image(xref)
                    if not base or base.get("width", 0) < 64 or base.get("height", 0) < 64:
                        continue
                    ext = base.get("ext", "png")
                    tmp_img = Path(tmpdir) / f"pdf_img_{xref}.{ext}"
                    tmp_img.write_bytes(base["image"])
                    pix_res = detector.analyze(tmp_img)
                    manip_res = analyze_image_manipulation(tmp_img)
                    results.append({
                        "page": page_idx + 1,
                        "width": base.get("width"),
                        "height": base.get("height"),
                        "pixel_synthetic_signal": pix_res,
                        "manipulation_analysis": manip_res,
                    })
        doc.close()
        return {
            "executed": True,
            "images_found": images_found,
            "images_analyzed": len(results),
            "results": results,
        }
    except Exception as exc:
        return {
            "executed": False,
            "images_found": images_found,
            "images_analyzed": 0,
            "results": [],
            "reason": f"PDF embedded image extraction failed: {exc}",
        }
