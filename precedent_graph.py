"""
Indian Legal Precedent Graph
============================
Connects Indian court judgments using citation treatment relationships:
  - FOLLOWED
  - DISTINGUISHED
  - REVERSED
  - OVERRULED
  - CITED (neutral / unspecified treatment)

Never fabricates precedent status or citations.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

_CASE_NAME_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9.&'\-\s]{2,45}\s+v\.?\s+[A-Z][A-Za-z0-9.&'\-\s]{2,45})\b"
)
_REPORTER_RE = re.compile(
    r"\b(AIR\s+\d{4}\s+SC\s+\d+|\(\d{4}\)\s+\d+\s+SCC\s+\d+|\d{4}\s+SCC\s+OnLine\s+[A-Z]+\s+\d+)\b"
)

_TREATMENT_RULES: List[Tuple[str, re.Pattern]] = [
    ("OVERRULED", re.compile(r"\b(overruled|overrule|stands overruled|no longer good law)\b", re.I)),
    ("REVERSED", re.compile(r"\b(reversed|set aside|quashed)\b", re.I)),
    ("DISTINGUISHED", re.compile(r"\b(distinguished|distinguishable|not applicable to the facts)\b", re.I)),
    ("FOLLOWED", re.compile(r"\b(followed|relied upon|relying on|affirmed|applied the ratio)\b", re.I)),
]


def classify_citation_treatment(context_text: str) -> str:
    """Classify citation treatment from surrounding passage; defaults to CITED."""
    for rel, pat in _TREATMENT_RULES:
        if pat.search(context_text or ""):
            return rel
    return "CITED"


def extract_precedent_links(
    doc_id: str,
    case_title: str,
    passages: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Extract outgoing precedent citation edges from a judgment's passages."""
    edges: List[Dict[str, Any]] = []
    seen = set()

    for p in passages:
        text = str(p.get("text", ""))
        page = p.get("page")
        matches = [m.group(1).strip() for m in _CASE_NAME_RE.finditer(text)]
        if not matches:
            matches = [m.group(1).strip() for m in _REPORTER_RE.finditer(text)]

        for target in matches:
            if target.lower() == (case_title or "").lower():
                continue
            rel = classify_citation_treatment(text)
            key = (doc_id, target.lower(), rel)
            if key in seen:
                continue
            seen.add(key)
            edges.append({
                "source_id": doc_id,
                "source_title": case_title or doc_id,
                "target_case": target,
                "relationship": rel,
                "page": page,
                "evidence_passage": text[:240],
            })
    return edges


def build_precedent_graph(documents: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Build a directed Indian Legal Precedent Graph from a list of judgment dicts:
      [{"doc_id": ..., "case_title": ..., "court": ..., "year": ..., "passages": [{"text": ..., "page": ...}]}]
    """
    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []

    for doc in documents:
        did = str(doc.get("doc_id") or doc.get("benchmark_document_id") or "")
        title = str(doc.get("case_title") or doc.get("case_name") or did)
        nodes[did] = {
            "id": did,
            "label": title,
            "court": doc.get("court", "Unknown"),
            "year": doc.get("year"),
            "type": "judgment",
        }
        doc_edges = extract_precedent_links(did, title, doc.get("passages", []))
        for e in doc_edges:
            tid = f"case::{e['target_case'].lower()}"
            if tid not in nodes:
                nodes[tid] = {
                    "id": tid,
                    "label": e["target_case"],
                    "court": "Unknown",
                    "year": None,
                    "type": "cited_precedent",
                }
            edges.append({**e, "target_id": tid})

    rel_counts = Counter(e["relationship"] for e in edges)
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "summary": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "relationship_counts": dict(rel_counts),
        },
    }
