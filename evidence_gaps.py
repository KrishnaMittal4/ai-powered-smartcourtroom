"""Deterministic Evidence Gap Analyzer (Phase 2).

Derives evidentiary weaknesses directly from Canonical Case Intelligence
and uploaded document metadata — ZERO extra LLM calls.
Never converts an evidence gap into a legal conclusion.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional

from provenance import make_provenance, resolve_doc_id

REFERENCED_MATERIAL_PATTERNS = [
    ("Annexure", r"\bannexure[-\s]*[a-z0-9]+\b"),
    ("Exhibit", r"\bexhibit[-\s]*[a-z0-9]+\b"),
    ("CCTV", r"\bcctv(?:\s+footage|\s+recording|\s+video)?\b"),
    ("Medical Report", r"\b(?:medical\s+report|mlc|post[- ]?mortem|injury\s+report|discharge\s+summary)\b"),
    ("Bank Statement", r"\b(?:bank\s+statement|cheque\s+return\s+memo|passbook|ledger\s+account)\b"),
    ("Notice", r"\b(?:statutory\s+notice|demand\s+notice|legal\s+notice|postal\s+receipt)\b"),
    ("Agreement", r"\b(?:agreement|contract|mou|deed|lease)\b"),
    ("FIR", r"\b(?:fir|first\s+information\s+report)\b"),
    ("Certificate", r"\b(?:65b\s+certificate|section\s+63\s+certificate|forensic\s+certificate)\b"),
    ("Photograph", r"\b(?:photograph|photo|site\s+plan)\b"),
    ("Electronic Record", r"\b(?:whatsapp|call\s+detail\s+record|cdr|email\s+record|electronic\s+record)\b"),
]


def _gap_id(*parts: str) -> str:
    return "gap_" + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:12]


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if w not in {"the", "and", "for", "with", "that", "this", "from", "was", "were"}}


def _deterministic_severity(
    *,
    supporting_count: int,
    independent_sources: int,
    contradiction_count: int,
    has_provenance: bool,
    base_type: str,
) -> str:
    if contradiction_count > 0:
        return "high"
    if base_type in {"unsupported_claim", "missing_referenced_material"} and supporting_count == 0:
        return "high"
    if base_type in {"uncorroborated_witness", "single_source_dependency"} and independent_sources <= 1:
        return "medium"
    if not has_provenance or supporting_count <= 1:
        return "medium"
    return "low"


def analyze_evidence_gaps(
    intelligence: Dict[str, Any],
    docs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Deterministically identify evidentiary gaps from canonical Case Intelligence."""
    if not isinstance(intelligence, dict) or not intelligence:
        return {
            "gaps": [],
            "summary": {"total": 0, "high": 0, "medium": 0, "low": 0},
        }

    docs = docs or []
    doc_names_low = " ".join(str(d.get("name") or "").lower() for d in docs)

    claims = list(intelligence.get("claims") or [])
    issues = list(intelligence.get("legal_issues") or [])
    evidence_items = list(intelligence.get("evidence") or [])
    facts = list(intelligence.get("important_facts") or [])
    contradictions = list(intelligence.get("contradictions") or [])
    timeline = list(intelligence.get("timeline") or [])
    unresolved = list(intelligence.get("unresolved_questions") or [])

    gaps: List[Dict[str, Any]] = []
    seen_keys: set[str] = set()

    def add_gap(g: Dict[str, Any]) -> None:
        if g["gap_id"] in seen_keys:
            return
        seen_keys.add(g["gap_id"])
        gaps.append(g)

    # Combine claims and legal issues as assertions to audit
    assertions: List[Dict[str, Any]] = []
    for idx, c in enumerate(claims):
        if isinstance(c, dict):
            txt = str(c.get("claim") or c.get("topic") or "").strip()
            if txt:
                assertions.append({
                    "id": f"claim_{idx + 1}",
                    "title": txt,
                    "source_file": c.get("source_file"),
                    "page": c.get("page"),
                })
    for idx, iss in enumerate(issues):
        if isinstance(iss, dict):
            txt = str(iss.get("issue") or "").strip()
            if txt:
                assertions.append({
                    "id": f"issue_{idx + 1}",
                    "title": txt,
                    "source_file": iss.get("source_file"),
                    "page": iss.get("page"),
                })

    # 1. Audit Claims / Issues for Unsupported, Weak, Single-Source, or Conflicting Evidence
    for a in assertions:
        a_tokens = _tokenize(a["title"])
        supporting = []
        for ev in evidence_items:
            if not isinstance(ev, dict):
                continue
            ev_text = f"{ev.get('label', '')} {ev.get('summary', '')}"
            if a_tokens & _tokenize(ev_text):
                supporting.append(ev)

        matching_facts = [
            f for f in facts
            if isinstance(f, dict) and (a_tokens & _tokenize(str(f.get("fact") or "")))
        ]
        conflicting = [
            c for c in contradictions
            if isinstance(c, dict) and (a_tokens & _tokenize(f"{c.get('issue', '')} {c.get('statement_a', '')} {c.get('statement_b', '')}"))
        ]

        supp_sources = []
        unique_docs = set()
        for item in supporting + matching_facts:
            sf = item.get("source_file")
            if sf:
                unique_docs.add(str(sf).lower())
            supp_sources.append(
                make_provenance(
                    document_id=resolve_doc_id(sf, docs),
                    document_name=sf,
                    page_number=item.get("page"),
                    passage=item.get("summary") or item.get("fact") or item.get("label"),
                    confidence=0.85,
                )
            )
        if a.get("source_file"):
            unique_docs.add(str(a["source_file"]).lower())

        claim_prov = make_provenance(
            document_id=resolve_doc_id(a.get("source_file"), docs),
            document_name=a.get("source_file"),
            page_number=a.get("page"),
            passage=a["title"],
            confidence=0.85,
        )

        if conflicting:
            conf_sources = []
            for c in conflicting:
                if c.get("source_a"):
                    conf_sources.append(make_provenance(document_id=resolve_doc_id(c.get("source_a"), docs), document_name=c.get("source_a"), page_number=c.get("page_a"), passage=c.get("statement_a"), confidence=0.88))
                if c.get("source_b"):
                    conf_sources.append(make_provenance(document_id=resolve_doc_id(c.get("source_b"), docs), document_name=c.get("source_b"), page_number=c.get("page_b"), passage=c.get("statement_b"), confidence=0.88))
            add_gap({
                "gap_id": _gap_id("evidence_conflict", a["id"], a["title"][:40]),
                "type": "evidence_conflict",
                "severity": "high",
                "claim_id": a["id"],
                "title": a["title"][:120],
                "explanation": "This statement or claim conflicts with another uploaded source and requires evidentiary reconciliation.",
                "supporting_sources": supp_sources,
                "conflicting_sources": conf_sources,
                "missing_reference": None,
                "confidence": 0.9,
                "provenance": [claim_prov] + conf_sources[:2],
            })
        elif not supporting and not matching_facts:
            add_gap({
                "gap_id": _gap_id("unsupported_claim", a["id"], a["title"][:40]),
                "type": "unsupported_claim",
                "severity": _deterministic_severity(supporting_count=0, independent_sources=0, contradiction_count=0, has_provenance=bool(a.get("source_file")), base_type="unsupported_claim"),
                "claim_id": a["id"],
                "title": a["title"][:120],
                "explanation": "No supporting material for this claim was identified among the currently uploaded documents.",
                "supporting_sources": [],
                "conflicting_sources": [],
                "missing_reference": None,
                "confidence": 0.84,
                "provenance": [claim_prov] if claim_prov.get("document_name") else [],
            })
        elif len(unique_docs) <= 1 and len(docs) > 1:
            add_gap({
                "gap_id": _gap_id("single_source_dependency", a["id"], a["title"][:40]),
                "type": "single_source_dependency",
                "severity": _deterministic_severity(supporting_count=len(supporting), independent_sources=1, contradiction_count=0, has_provenance=bool(supp_sources), base_type="single_source_dependency"),
                "claim_id": a["id"],
                "title": a["title"][:120],
                "explanation": "This claim currently relies entirely on a single uploaded source document without independent corroboration.",
                "supporting_sources": supp_sources,
                "conflicting_sources": [],
                "missing_reference": None,
                "confidence": 0.82,
                "provenance": supp_sources[:2] or ([claim_prov] if claim_prov.get("document_name") else []),
            })
        elif any(str(ev.get("caveat") or "").strip() for ev in supporting):
            add_gap({
                "gap_id": _gap_id("weakly_supported_claim", a["id"], a["title"][:40]),
                "type": "weakly_supported_claim",
                "severity": "medium",
                "claim_id": a["id"],
                "title": a["title"][:120],
                "explanation": "Supporting evidence exists but carries a caveat or limited provenance and may need corroboration.",
                "supporting_sources": supp_sources,
                "conflicting_sources": [],
                "missing_reference": None,
                "confidence": 0.78,
                "provenance": supp_sources[:2],
            })

    # 2. Uncorroborated Witness Statements
    for idx, ev in enumerate(evidence_items):
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "testimonial":
            ev_tokens = _tokenize(f"{ev.get('label', '')} {ev.get('summary', '')}")
            corroborated = any(
                other is not ev
                and isinstance(other, dict)
                and other.get("source_file") != ev.get("source_file")
                and (ev_tokens & _tokenize(f"{other.get('label', '')} {other.get('summary', '')}"))
                for other in evidence_items
            )
            if not corroborated:
                prov = make_provenance(
                    document_id=resolve_doc_id(ev.get("source_file"), docs),
                    document_name=ev.get("source_file"),
                    page_number=ev.get("page"),
                    passage=ev.get("summary") or ev.get("label"),
                    confidence=0.83,
                )
                add_gap({
                    "gap_id": _gap_id("uncorroborated_witness", str(idx), str(ev.get("label", ""))[:40]),
                    "type": "uncorroborated_witness",
                    "severity": "medium",
                    "claim_id": None,
                    "title": str(ev.get("label") or "Witness Assertion")[:120],
                    "explanation": "This witness assertion has no identified independent corroboration in the other uploaded material.",
                    "supporting_sources": [prov] if prov.get("document_name") else [],
                    "conflicting_sources": [],
                    "missing_reference": None,
                    "confidence": 0.83,
                    "provenance": [prov] if prov.get("document_name") else [],
                })

    # 3. Missing Referenced Material (scan summary, facts, unresolved questions, evidence)
    corpus_blobs: List[tuple[str, Optional[str], Any]] = [
        (str(intelligence.get("summary") or ""), None, None),
        *[(str(u), None, None) for u in unresolved],
        *[(str(f.get("fact") or ""), f.get("source_file"), f.get("page")) for f in facts if isinstance(f, dict)],
    ]
    ev_names_low = " ".join(f"{e.get('label', '')} {e.get('summary', '')}".lower() for e in evidence_items if isinstance(e, dict))
    for mat_label, pattern in REFERENCED_MATERIAL_PATTERNS:
        for text_blob, sf, pg in corpus_blobs:
            m = re.search(pattern, text_blob, re.IGNORECASE)
            if not m:
                continue
            ref_phrase = m.group(0).strip()
            # Check if an uploaded document filename or extracted evidence label already covers it
            if mat_label.lower() in doc_names_low or ref_phrase.lower() in doc_names_low:
                continue
            if mat_label.lower() in ev_names_low and len(evidence_items) > 0:
                continue
            prov = make_provenance(document_id=resolve_doc_id(sf, docs), document_name=sf, page_number=pg, passage=text_blob[:240], confidence=0.76)
            add_gap({
                "gap_id": _gap_id("missing_referenced_material", mat_label, ref_phrase.lower()),
                "type": "missing_referenced_material",
                "severity": "high",
                "claim_id": None,
                "title": f"Referenced {mat_label}: {ref_phrase}",
                "explanation": "Referenced material was not identified among the currently uploaded documents.",
                "supporting_sources": [],
                "conflicting_sources": [],
                "missing_reference": ref_phrase,
                "confidence": 0.76,
                "provenance": [prov] if prov.get("document_name") else [],
            })
            break

    # 4. Timeline Gaps (undated milestones or timeline conflicts)
    for idx, ev in enumerate(timeline):
        if not isinstance(ev, dict):
            continue
        dt = str(ev.get("date") or "").strip()
        if not dt or dt.lower() in {"unknown", "unknown date", "date not specified"}:
            prov = make_provenance(document_id=resolve_doc_id(ev.get("source_file"), docs), document_name=ev.get("source_file"), page_number=ev.get("page"), passage=ev.get("event"), confidence=0.75)
            add_gap({
                "gap_id": _gap_id("timeline_gap", str(idx), str(ev.get("event", ""))[:40]),
                "type": "timeline_gap",
                "severity": "low",
                "claim_id": None,
                "title": str(ev.get("event") or "Undated Milestone")[:120],
                "explanation": "This chronological milestone lacks a specific date in the analyzed record.",
                "supporting_sources": [prov] if prov.get("document_name") else [],
                "conflicting_sources": [],
                "missing_reference": None,
                "confidence": 0.75,
                "provenance": [prov] if prov.get("document_name") else [],
            })

    # 5. Low-Confidence Extraction Warning
    if intelligence.get("_incomplete_structured_analysis"):
        add_gap({
            "gap_id": _gap_id("low_confidence_finding", "incomplete_analysis"),
            "type": "low_confidence_finding",
            "severity": "medium",
            "claim_id": None,
            "title": "Partial Structured Extraction",
            "explanation": "This finding has limited source support because one or more structured sections could not be fully extracted from the uploaded PDFs.",
            "supporting_sources": [],
            "conflicting_sources": [],
            "missing_reference": None,
            "confidence": 0.65,
            "provenance": [],
        })

    sev_order = {"high": 0, "medium": 1, "low": 2}
    gaps.sort(key=lambda g: (sev_order.get(g["severity"], 9), g["type"]))

    return {
        "gaps": gaps,
        "summary": {
            "total": len(gaps),
            "high": sum(1 for g in gaps if g["severity"] == "high"),
            "medium": sum(1 for g in gaps if g["severity"] == "medium"),
            "low": sum(1 for g in gaps if g["severity"] == "low"),
        },
    }
