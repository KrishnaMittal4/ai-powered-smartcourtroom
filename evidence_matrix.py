"""Structured Evidence Matrix Engine (Phase 3).

Builds a unified Claim <-> Supporting Evidence <-> Opposing Evidence <-> Witnesses
<-> Timeline <-> Evidence Gaps <-> Source Provenance matrix directly from
Canonical Case Intelligence — ZERO extra LLM calls.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from provenance import make_provenance, resolve_doc_id


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if w not in {"the", "and", "for", "with", "that", "this", "from", "was", "were"}}


def build_evidence_matrix(
    intelligence: Dict[str, Any],
    gaps_result: Optional[Dict[str, Any]] = None,
    timeline_result: Optional[Dict[str, Any]] = None,
    graph_result: Optional[Dict[str, Any]] = None,
    docs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build synchronized Evidence Matrix rows from canonical Case Intelligence."""
    if not isinstance(intelligence, dict) or not intelligence:
        return {
            "rows": [],
            "summary": {
                "total_claims": 0,
                "contradicted": 0,
                "unsupported": 0,
                "single_source": 0,
                "high_confidence": 0,
                "low_confidence": 0,
            },
        }

    docs = docs or []
    claims = list(intelligence.get("claims") or [])
    issues = list(intelligence.get("legal_issues") or [])
    evidence_items = list(intelligence.get("evidence") or [])
    contradictions = list(intelligence.get("contradictions") or [])
    gaps = list((gaps_result or {}).get("gaps") or [])
    events = list((timeline_result or {}).get("events") or intelligence.get("timeline") or [])
    graph_nodes = list((graph_result or {}).get("nodes") or [])

    # Build base assertions from claims + legal_issues
    assertions: List[Dict[str, Any]] = []
    for idx, c in enumerate(claims):
        if isinstance(c, dict) and str(c.get("claim") or c.get("topic") or "").strip():
            assertions.append({
                "id": f"claim_{idx + 1}",
                "claim": str(c.get("claim") or c.get("topic")).strip(),
                "category": "claim",
                "source_file": c.get("source_file"),
                "page": c.get("page"),
            })
    for idx, iss in enumerate(issues):
        if isinstance(iss, dict) and str(iss.get("issue") or "").strip():
            assertions.append({
                "id": f"issue_{idx + 1}",
                "claim": str(iss.get("issue")).strip(),
                "category": "legal_issue",
                "basis": iss.get("basis"),
                "source_file": iss.get("source_file"),
                "page": iss.get("page"),
            })

    rows: List[Dict[str, Any]] = []
    for a in assertions:
        a_tok = _tokens(a["claim"])

        supporting_ev: List[Dict[str, Any]] = []
        opposing_ev: List[Dict[str, Any]] = []
        witnesses: List[Dict[str, Any]] = []
        row_sources: List[Dict[str, Any]] = []
        unique_docs: set[str] = set()

        def add_source(sf: Any, pg: Any, passage: str, conf: float = 0.85) -> None:
            if sf:
                unique_docs.add(str(sf).lower())
            row_sources.append(
                make_provenance(
                    document_id=resolve_doc_id(sf, docs),
                    document_name=sf,
                    page_number=pg,
                    passage=passage,
                    confidence=conf,
                )
            )

        if a.get("source_file"):
            add_source(a.get("source_file"), a.get("page"), a["claim"], 0.88)

        for ev in evidence_items:
            if not isinstance(ev, dict):
                continue
            ev_txt = f"{ev.get('label', '')} {ev.get('summary', '')}"
            if not (a_tok & _tokens(ev_txt)):
                continue
            item = {
                "label": ev.get("label") or "Evidence item",
                "type": ev.get("type") or "other",
                "summary": ev.get("summary") or "",
                "supports": ev.get("supports") or "unknown",
                "source_file": ev.get("source_file"),
                "page": ev.get("page"),
            }
            if ev.get("type") == "testimonial":
                witnesses.append(item)
            if str(ev.get("supports") or "").lower() in {"defence", "defense", "respondent", "accused"}:
                opposing_ev.append(item)
            else:
                supporting_ev.append(item)
            add_source(ev.get("source_file"), ev.get("page"), ev.get("summary") or ev.get("label") or "", 0.86)

        row_contradictions: List[Dict[str, Any]] = []
        for c in contradictions:
            if not isinstance(c, dict):
                continue
            c_txt = f"{c.get('issue', '')} {c.get('statement_a', '')} {c.get('statement_b', '')}"
            if a_tok & _tokens(c_txt):
                row_contradictions.append(c)
                if c.get("source_a"):
                    add_source(c.get("source_a"), c.get("page_a"), c.get("statement_a") or "", 0.88)
                if c.get("source_b"):
                    add_source(c.get("source_b"), c.get("page_b"), c.get("statement_b") or "", 0.88)

        row_gaps = [g for g in gaps if g.get("claim_id") == a["id"]]
        related_events = [
            ev for ev in events
            if isinstance(ev, dict) and (a_tok & _tokens(str(ev.get("description") or ev.get("event") or ev.get("title") or "")))
        ]

        # Match corresponding Evidence Graph node if available
        matched_node = next(
            (n for n in graph_nodes if a["claim"][:40].lower() in str(n.get("label") or "").lower() or str(n.get("label") or "")[:40].lower() in a["claim"].lower()),
            None,
        )

        # Deterministic confidence & gap status
        if row_contradictions or not supporting_ev:
            conf_level = "low"
        elif len(unique_docs) >= 2:
            conf_level = "high"
        else:
            conf_level = "medium"

        gap_status = row_gaps[0]["severity"] if row_gaps else ("none" if supporting_ev else "high")

        # Deduplicate sources cleanly
        dedup_sources: List[Dict[str, Any]] = []
        seen_src = set()
        for s in row_sources:
            sk = (s.get("document_name"), s.get("page_number"))
            if s.get("document_name") and sk not in seen_src:
                seen_src.add(sk)
                dedup_sources.append(s)

        rows.append({
            "claim_id": a["id"],
            "claim": a["claim"],
            "category": a["category"],
            "supporting_evidence": supporting_ev,
            "opposing_evidence": opposing_ev,
            "witnesses": witnesses,
            "contradictions": row_contradictions,
            "evidence_gaps": row_gaps,
            "related_timeline_events": related_events[:5],
            "sources": dedup_sources,
            "source_count": len(unique_docs),
            "confidence": conf_level,
            "gap_status": gap_status,
            "graph_node_id": matched_node["id"] if matched_node else None,
        })

    return {
        "rows": rows,
        "summary": {
            "total_claims": len(rows),
            "contradicted": sum(1 for r in rows if r["contradictions"]),
            "unsupported": sum(1 for r in rows if not r["supporting_evidence"]),
            "single_source": sum(1 for r in rows if r["source_count"] <= 1),
            "high_confidence": sum(1 for r in rows if r["confidence"] == "high"),
            "low_confidence": sum(1 for r in rows if r["confidence"] == "low"),
        },
    }
