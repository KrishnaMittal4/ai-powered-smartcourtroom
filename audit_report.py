"""Canonical forensic audit report generation for JSON and PDF exports."""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle


def build_canonical_audit_report(
    *,
    analysis: Dict[str, Any],
    custody_events: Iterable[Dict[str, Any]],
    case_id: Optional[str] = None,
    generated_by: Optional[str] = None,
) -> Dict[str, Any]:
    report_id = str(uuid.uuid4())
    generated_at = datetime.now(timezone.utc).isoformat()
    report = {
        "report_id": report_id,
        "report_type": "STANDALONE EVIDENCE FORENSIC AUDIT REPORT" if case_id in {None, "standalone"} else "EVIDENCE FORENSIC AUDIT REPORT",
        "evidence_id": analysis.get("evidence_id"),
        "analysis_id": analysis.get("analysis_id"),
        "case_id": None if case_id == "standalone" else case_id,
        "source_type": analysis.get("source_type", "STANDALONE" if case_id in {None, "standalone"} else "CASE_MANAGED"),
        "filename": analysis.get("filename"),
        "mime_type": analysis.get("mime_type"),
        "file_size": analysis.get("file_size"),
        "uploader_id": generated_by,
        "upload_timestamp": analysis.get("upload_timestamp"),
        "original_sha256": analysis.get("original_sha256") or analysis.get("sha256"),
        "current_sha256": analysis.get("sha256"),
        "integrity_status": analysis.get("integrity"),
        "custody_events": list(custody_events),
        "forensic_mode": analysis.get("forensic_mode"),
        "analysis_version": analysis.get("analysis_version"),
        "metadata": analysis.get("metadata_detail") or {},
        "pdf_signature": analysis.get("pdf_signature_detail"),
        "c2pa": analysis.get("c2pa_detail"),
        "spectral_detector": analysis.get("pixel_synthetic_signal"),
        "pretrained_detector": analysis.get("pretrained_ml_signal"),
        "detector_agreement": analysis.get("detector_agreement"),
        "manipulation": analysis.get("manipulation_analysis"),
        "detection_stability": analysis.get("detection_stability"),
        "regional_analysis": analysis.get("regional_synthetic_map"),
        "camera_origin": analysis.get("camera_origin_analysis"),
        "corroboration_status": analysis.get("cross_document_corroboration"),
        "contradictions": analysis.get("contradiction_summary") or [],
        "timeline_consistency": analysis.get("timeline_consistency"),
        "overall_review_status": analysis.get("overall_review_status"),
        "reasons": analysis.get("reasons") or [],
        "limitations": analysis.get("limitations") or [],
        "human_review_history": analysis.get("reviews") or [],
        "software_version": os.getenv("APP_VERSION", "development"),
        "generated_at": generated_at,
        "generated_by": generated_by,
        "signing_status": "UNSIGNED",
    }
    return report


def canonical_json_bytes(report: Dict[str, Any]) -> bytes:
    stable = {k: v for k, v in report.items() if k != "report_sha256"}
    return json.dumps(stable, sort_keys=True, indent=2, ensure_ascii=False).encode("utf-8")


def finalize_report_hash(report: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(report)
    result["report_sha256"] = hashlib.sha256(canonical_json_bytes(result)).hexdigest()
    return result


def render_audit_pdf(report: Dict[str, Any], output_path: Path) -> Dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    story = []
    story.append(Paragraph("SMARTCOURTROOM", styles["Title"]))
    story.append(Paragraph("DIGITAL EVIDENCE FORENSIC AUDIT REPORT", styles["Heading2"]))
    story.append(Spacer(1, 0.15 * inch))
    fields = [
            ("Report ID", report.get("report_id")),
            ("Evidence ID", report.get("evidence_id")),
            ("Case ID", report.get("case_id") or "STANDALONE"),
            ("Source Type", report.get("source_type")),
            ("Filename", report.get("filename")),
            ("MIME Type", report.get("mime_type")),
            ("File Size", report.get("file_size")),
            ("Uploader", report.get("uploader_id")),
            ("Upload Timestamp", report.get("upload_timestamp")),
            ("Original SHA-256", report.get("original_sha256")),
            ("Current SHA-256", report.get("current_sha256")),
            ("Integrity Status", report.get("integrity_status")),
            ("Forensic Mode", report.get("forensic_mode")),
            ("Analysis Version", report.get("analysis_version")),
            ("PDF Signature", json.dumps(report.get("pdf_signature"), ensure_ascii=False, sort_keys=True)),
            ("C2PA", json.dumps(report.get("c2pa"), ensure_ascii=False, sort_keys=True)),
            ("Spectral Detector", json.dumps(report.get("spectral_detector"), ensure_ascii=False, sort_keys=True)),
            ("Pretrained Detector", json.dumps(report.get("pretrained_detector"), ensure_ascii=False, sort_keys=True)),
            ("Detector Agreement", report.get("detector_agreement")),
            ("Manipulation", json.dumps(report.get("manipulation"), ensure_ascii=False, sort_keys=True)),
            ("Corroboration", report.get("corroboration_status")),
            ("Timeline Consistency", report.get("timeline_consistency")),
            ("Overall Review Status", report.get("overall_review_status")),
            ("Software Version", report.get("software_version")),
            ("Generated At", report.get("generated_at")),
            ("Signing Status", report.get("signing_status")),
            ("Report SHA-256", report.get("report_sha256")),
        ]
    table = Table([[Paragraph(str(k), styles["BodyText"]), Paragraph(str(v or ""), styles["BodyText"])] for k, v in fields], colWidths=[1.6 * inch, 5.2 * inch])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eeeeee")),
    ]))
    story.append(table)
    story.append(Spacer(1, 0.15 * inch))
    story.append(Paragraph("Reasons", styles["Heading3"]))
    for reason in report.get("reasons") or []:
        story.append(Paragraph(str(reason), styles["BodyText"]))
    story.append(Paragraph("Limitations", styles["Heading3"]))
    for limitation in report.get("limitations") or []:
        story.append(Paragraph(str(limitation), styles["BodyText"]))
    story.append(Paragraph("Human Review History", styles["Heading3"]))
    for review in report.get("human_review_history") or []:
        story.append(Paragraph(json.dumps(review, ensure_ascii=False, sort_keys=True), styles["BodyText"]))
    story.append(Paragraph("Chain of Custody", styles["Heading3"]))
    for event in report.get("custody_events") or []:
        story.append(Paragraph(
            f"{event.get('timestamp', '')} — {event.get('event_type', '')} — Actor: {event.get('actor_id', '')}",
            styles["BodyText"],
        ))
    doc.build(story)
    return report
