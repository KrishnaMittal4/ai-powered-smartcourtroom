"""AI Multi-Document Review Matrix Engine (Inspired by Harvey Vault & Legora).

Provides side-by-side cross-document comparison across automatic document
classifications, standard + custom parameters, contradiction highlighting,
missing information detection, and clickable source provenance.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from provenance import make_provenance, resolve_doc_id

DEFAULT_PARAMETERS = [
    "Incident Date",
    "Incident Time",
    "Location",
    "Injury / Harm",
    "Key Parties",
    "Weapon / Instrument",
]

_DOC_TYPE_RULES = [
    ("FIR", [r"\bfir\b", r"first information report", r"police station", r"informant"]),
    ("Witness Statement", [r"witness", r"statement of", r"deponent", r"161 crpc", r"164 crpc"]),
    ("Medical Report", [r"medical", r"mlc", r"medico[- ]legal", r"injury report", r"doctor", r"hospital", r"post[- ]mortem"]),
    ("Charge Sheet", [r"charge\s*sheet", r"challan", r"173 crpc", r"accused"]),
    ("Forensic Report", [r"forensic", r"fsl", r"ballistic", r"dna", r"toxicology"]),
    ("Court Order", [r"order", r"judgment", r"hon'ble", r"court of", r"magistrate", r"sessions judge"]),
    ("Contract / Agreement", [r"agreement", r"contract", r"hereby", r"party of the first part", r"indemnity"]),
]

_PARAM_PATTERNS: Dict[str, List[str]] = {
    "Incident Date": [
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?:\s+\d{2,4})?\b",
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b",
    ],
    "Incident Time": [
        r"\b\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?|hours?|hrs)\b",
        r"\b(?:morning|afternoon|evening|night|midnight|noon)\b",
    ],
    "Location": [
        r"\b(?:at|near|in)\s+([A-Z][a-zA-Z0-9\s,]{2,35}(?:Road|Street|Nagar|Colony|Station|Market|Delhi|Mumbai|Gate|Entrance|House|Village))\b",
        r"\b(?:Delhi|Mumbai|Kolkata|Chennai|Bengaluru|Hyderabad|Pune|Jaipur|Lucknow)\b",
    ],
    "Injury / Harm": [
        r"\b(?:injury|injuries|fracture|wound|laceration|bruise|bleeding|assault|hurt|grievous|confirmed|fatal|death)\b",
    ],
    "Key Parties": [
        r"\b(?:complainant|accused|victim|witness|appellant|respondent|petitioner)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b",
    ],
    "Weapon / Instrument": [
        r"\b(?:knife|rod|stick|lathi|pistol|gun|revolver|blade|stone|hammer|axe|weapon)\b",
    ],
}


def classify_document(doc_name: str, text_sample: str = "") -> str:
    """Automatically classify a legal document from its filename and content."""
    combined = f"{doc_name or ''} {(text_sample or '')[:1500]}".lower()
    for label, patterns in _DOC_TYPE_RULES:
        for pat in patterns:
            if re.search(pat, combined, re.IGNORECASE):
                return label
    return "General Exhibit"


def _extract_param_from_text(param: str, text: str) -> Optional[str]:
    """Extract a concise value for a parameter from text using regex/keywords."""
    if not text:
        return None
    patterns = _PARAM_PATTERNS.get(param)
    if patterns:
        for pat in patterns:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                val = m.group(1) if m.lastindex else m.group(0)
                return val.strip()[:60]
        return None

    # Generic custom parameter: look for sentence containing parameter keywords
    words = [w for w in re.findall(r"[a-z0-9]{3,}", param.lower()) if w not in {"the", "and", "for", "with"}]
    if not words:
        return None
    for sent in re.split(r"(?<=[.!?])\s+", text):
        low = sent.lower()
        if any(w in low for w in words):
            cleaned = sent.strip()
            return (cleaned[:77] + "...") if len(cleaned) > 80 else cleaned
    return None


def build_review_matrix(
    docs: List[Dict[str, Any]],
    chunks_by_doc: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    intelligence: Optional[Dict[str, Any]] = None,
    custom_parameters: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build a side-by-side Multi-Document Review Matrix."""
    docs = docs or []
    chunks_by_doc = chunks_by_doc or {}
    intelligence = intelligence or {}

    params: List[str] = list(DEFAULT_PARAMETERS)
    for cp in (custom_parameters or []):
        cp_clean = str(cp).strip()
        if cp_clean and cp_clean not in params:
            params.append(cp_clean)

    doc_columns: List[Dict[str, Any]] = []
    for d in docs:
        doc_id = str(d.get("id") or d.get("name") or "")
        doc_name = str(d.get("name") or "Document")
        doc_chunks = chunks_by_doc.get(doc_id) or chunks_by_doc.get(doc_name) or []
        sample_text = " ".join(str(c.get("text") or "") for c in doc_chunks[:3])
        doc_type = classify_document(doc_name, sample_text)
        doc_columns.append({
            "document_id": doc_id,
            "document_name": doc_name,
            "doc_type": doc_type,
            "chunks": doc_chunks,
        })

    rows: List[Dict[str, Any]] = []
    contradicted_params = 0
    missing_cells = 0

    for param in params:
        cells: Dict[str, Dict[str, Any]] = {}
        distinct_values: Dict[str, List[str]] = {}

        for col in doc_columns:
            doc_id = col["document_id"]
            doc_name = col["document_name"]
            matched_val: Optional[str] = None
            matched_page: Optional[int] = None
            matched_passage: str = ""

            for ch in col["chunks"]:
                txt = str(ch.get("text") or "")
                val = _extract_param_from_text(param, txt)
                if val:
                    matched_val = val
                    matched_page = ch.get("page") or ch.get("page_number")
                    matched_passage = txt[:280].strip()
                    break

            if matched_val:
                norm = matched_val.lower().strip()
                distinct_values.setdefault(norm, []).append(col["doc_type"])
                cells[doc_id] = {
                    "value": matched_val,
                    "status": "present",
                    "source": make_provenance(
                        document_id=resolve_doc_id(doc_name, docs) or doc_id,
                        document_name=doc_name,
                        page_number=matched_page,
                        passage=matched_passage,
                        confidence=0.86,
                    ),
                }
            else:
                missing_cells += 1
                cells[doc_id] = {
                    "value": "—",
                    "status": "missing",
                    "source": None,
                }

        has_contradiction = len(distinct_values) > 1
        contradiction_note = ""
        if has_contradiction:
            contradicted_params += 1
            parts = [f"{val} ({', '.join(types)})" for val, types in list(distinct_values.items())[:3]]
            contradiction_note = f"Values differ across documents: {' vs '.join(parts)}"
            for cell in cells.values():
                if cell["status"] == "present":
                    cell["status"] = "contradicted"

        rows.append({
            "parameter": param,
            "is_custom": param not in DEFAULT_PARAMETERS,
            "has_contradiction": has_contradiction,
            "contradiction_note": contradiction_note,
            "cells": cells,
        })

    return {
        "documents": [
            {
                "document_id": c["document_id"],
                "document_name": c["document_name"],
                "doc_type": c["doc_type"],
            }
            for c in doc_columns
        ],
        "parameters": params,
        "rows": rows,
        "summary": {
            "total_documents": len(doc_columns),
            "total_parameters": len(params),
            "contradicted_parameters": contradicted_params,
            "missing_cells": missing_cells,
        },
    }
