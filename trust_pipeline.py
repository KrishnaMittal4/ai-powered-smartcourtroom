"""End-to-End Trust-Aware Integration Bridge for SmartCourtroom.

Connects persisted EvidenceTrustProfile records to:
- Hybrid/Adaptive Retrieval (without altering BM25/FAISS/RRF relevance)
- Grounded RAG / Answer Generation
- Case Intelligence (Evidence Matrix, Graph, Timeline, Contradictions)
- Multi-Agent Moot Court (Petitioner, Respondent, Presiding Bench)
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional

import supabase_repository as sb
from case_workspace import DB_PATH
from evidence_authenticity_store import init_authenticity_db
from evidence_trust import EvidenceTrustProfile


def get_case_trust_index(user_id: Any, case_id: str) -> Dict[str, Dict[str, Any]]:
    """Load persisted EvidenceTrustProfile summaries for a case in one query (no forensic re-run)."""
    init_authenticity_db()
    index: Dict[str, Dict[str, Any]] = {}
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "evidence_authenticity_analysis",
            {"user_id": uid, "case_id": case_id},
            order="updated_at.desc",
        )
        for row in rows:
            evd_id = row["evidence_id"]
            if evd_id in index:
                continue
            findings = dict(row.get("findings") or {})
            prof = EvidenceTrustProfile(
                integrity_status=row.get("integrity_status", "UNAVAILABLE"),
                provenance_status=row.get("provenance_status", "NOT_PRESENT"),
                metadata_status=row.get("metadata_status", "UNAVAILABLE"),
                spectral_synthetic_signal=row.get("synthetic_signal", "INCONCLUSIVE"),
                manipulation_signal=row.get("manipulation_signal", "INCONCLUSIVE"),
                corroboration_status=row.get("corroboration_status", "UNRESOLVED"),
                timeline_consistency=row.get("timeline_status", "CONSISTENT"),
                overall_review_status=row.get("overall_review_status", "INCONCLUSIVE"),
            ).to_dict()
            prof["evidence_id"] = evd_id
            prof["filename"] = findings.get("filename", "")
            prof["reasons"] = findings.get("reasons", [])
            prof["limitations"] = findings.get("limitations", [])
            index[evd_id] = prof
            if prof["filename"]:
                index[prof["filename"].lower()] = prof
        return index
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT evidence_id, integrity_status, provenance_status, metadata_status,
                   synthetic_signal, manipulation_signal, corroboration_status,
                   timeline_status, overall_review_status, findings_json
            FROM evidence_authenticity_analysis
            WHERE user_id = ? AND case_id = ?
            ORDER BY updated_at DESC
            """,
            (str(user_id), case_id),
        ).fetchall()
    for r in rows:
        evd_id = r["evidence_id"]
        if evd_id in index:
            continue
        findings = json.loads(r["findings_json"] or "{}")
        prof = EvidenceTrustProfile(
            integrity_status=r["integrity_status"],
            provenance_status=r["provenance_status"],
            metadata_status=r["metadata_status"],
            spectral_synthetic_signal=r["synthetic_signal"],
            manipulation_signal=r["manipulation_signal"],
            corroboration_status=r["corroboration_status"],
            timeline_consistency=r["timeline_status"],
            overall_review_status=r["overall_review_status"],
        ).to_dict()
        prof["evidence_id"] = evd_id
        prof["filename"] = findings.get("filename", "")
        prof["reasons"] = findings.get("reasons", [])
        prof["limitations"] = findings.get("limitations", [])
        index[evd_id] = prof
        if prof["filename"]:
            index[prof["filename"].lower()] = prof
    return index


def enrich_retrieval_passages_with_trust(
    passages: List[Dict[str, Any]],
    user_id: Any,
    case_id: str,
) -> List[Dict[str, Any]]:
    """Attach EvidenceTrustProfile metadata to retrieved passages without altering relevance scores."""
    index = get_case_trust_index(user_id, case_id)
    enriched: List[Dict[str, Any]] = []
    for p in (passages or []):
        item = dict(p)
        doc_id = str(item.get("document_id") or "")
        fname = str(item.get("source_file") or item.get("document_name") or "").lower()
        trust = index.get(doc_id) or index.get(fname) or {
            "overall_review_status": "NOT_ANALYZED",
            "integrity_status": "NOT_ANALYZED",
            "provenance_status": "NOT_ANALYZED",
            "reasons": [],
        }
        item["evidence_trust"] = trust
        enriched.append(item)
    return enriched


def format_trust_context_for_llm(passages: List[Dict[str, Any]]) -> str:
    """Build compact trust-aware instructions for Grounded RAG when material trust concerns exist."""
    flagged = [
        p for p in (passages or [])
        if (p.get("evidence_trust") or {}).get("overall_review_status") in {"REVIEW_SUGGESTED", "HIGH_PRIORITY_REVIEW"}
    ]
    if not flagged:
        return ""
    lines = [
        "EVIDENCE TRUST CONTEXT (separate from retrieval relevance):",
        "Do NOT declare any evidence 'fake' or 'authentic'. If materially relying on flagged evidence below, note that automated screening recommended human review:",
    ]
    for p in flagged[:4]:
        t = p["evidence_trust"]
        src = p.get("source_file") or p.get("document_name") or "Uploaded Evidence"
        reasons = "; ".join(t.get("reasons") or ["Unresolved provenance/integrity indicator"])
        lines.append(f"- {src}: Trust={t.get('overall_review_status')} | Corroboration={t.get('corroboration_status', 'UNRESOLVED')} | Reasons: {reasons}")
    return "\n".join(lines)


def build_moot_court_trust_context(user_id: Any, case_id: str) -> List[Dict[str, Any]]:
    """Build compact structured exhibit trust context for Petitioner, Respondent, and Presiding Bench."""
    index = get_case_trust_index(user_id, case_id)
    seen: set[str] = set()
    exhibits: List[Dict[str, Any]] = []
    for prof in index.values():
        eid = prof.get("evidence_id")
        if not eid or eid in seen:
            continue
        seen.add(eid)
        exhibits.append({
            "evidence_id": eid,
            "filename": prof.get("filename"),
            "overall_review_status": prof.get("overall_review_status"),
            "integrity_status": prof.get("integrity_status"),
            "provenance_status": prof.get("provenance_status"),
            "synthetic_signal": prof.get("spectral_synthetic_signal"),
            "manipulation_signal": prof.get("manipulation_signal"),
            "corroboration_status": prof.get("corroboration_status"),
            "timeline_consistency": prof.get("timeline_consistency"),
            "reasons": prof.get("reasons", []),
        })
    return exhibits
