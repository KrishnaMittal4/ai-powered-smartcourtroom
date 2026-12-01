"""
Legal Evidence & Claim Graph Extraction Engine
==============================================
Extracts structured entity nodes and relational edges from private case documents
for Case Intelligence visualizations.

Nodes represent:
  - issue: Legal issues or propositions
  - claim: Primary factual or legal claims
  - counterclaim: Opposing claims / defenses
  - fact: Material undisputed or established facts
  - party: Litigants (Petitioner, Respondent, Accused, Complainant)
  - witness: Deponents or witness statements
  - evidence: Documentary, physical, forensic or digital exhibits
  - statute: Statutory provisions (Sections, Orders, Articles)
  - precedent: Cited authorities or judicial case laws
  - date_event: Key chronological milestones
  - argument: Counsel submissions
  - finding: Judicial rulings or holdings

Relationships:
  SUPPORTS | CONTRADICTS | CITES | REBUTS | DISTINGUISHES | OVERRULES |
  DEPENDS_ON | ASSERTED_BY | SUPPORTED_BY | RELATED_TO

Every node and edge retains strict provenance:
  - source_document
  - page
  - passage (verbatim extracted text)
  - document_id
  - confidence (0.0 to 1.0)
"""

import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

NODE_TYPES = {
    "issue", "claim", "counterclaim", "fact", "party", "witness",
    "evidence", "statute", "precedent", "date_event", "argument", "finding"
}

RELATIONSHIP_TYPES = {
    "SUPPORTS", "CONTRADICTS", "CITES", "REBUTS", "DISTINGUISHES",
    "OVERRULES", "DEPENDS_ON", "ASSERTED_BY", "SUPPORTED_BY", "RELATED_TO",
    "APPLIES_PROVISION", "TRANSITION_RELATION",
}


def _clean_text_snippet(text: str, max_len: int = 400) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    return cleaned[:max_len]


def heuristic_extract_graph(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Deterministic rule-based fallback to guarantee an evidence graph is generated
    even if external LLM providers are down, rate-limited, or unconfigured.
    """
    nodes = []
    edges = []
    node_id_map = {}

    def add_node(label: str, ntype: str, doc: str, page: Any, passage: str, conf: float = 0.85) -> str:
        key = (ntype, label.lower()[:80])
        if key in node_id_map:
            return node_id_map[key]
        nid = f"n_{len(nodes) + 1}_{uuid.uuid4().hex[:6]}"
        node_id_map[key] = nid
        nodes.append({
            "id": nid,
            "label": label[:100],
            "type": ntype,
            "source_document": doc,
            "page": page if page is not None else 1,
            "passage": _clean_text_snippet(passage),
            "document_id": doc,
            "confidence": conf,
        })
        return nid

    for r in records[:30]:
        text = r.get("raw_text") or r.get("text") or ""
        doc = r.get("source_file") or "case_doc.pdf"
        page = r.get("page") or 1

        # 1. Statutory Provisions
        stat_matches = re.findall(
            r"((?:Section|Sec\.|Order\s+\d+\s+Rule\s+\d+|Article)\s+\d+[A-Za-z]?(?:\s+of\s+[A-Za-z\s]+(?:Act|Code|Rules))?)",
            text, re.IGNORECASE
        )
        for stat in set(stat_matches[:3]):
            stat_clean = re.sub(r"\s+", " ", stat).strip()
            if len(stat_clean) > 4:
                sid = add_node(stat_clean, "statute", doc, page, text[:250], 0.95)
                # Link to doc
                did = add_node(f"Exhibit: {doc}", "evidence", doc, page, text[:200], 0.9)
                edges.append({
                    "id": f"e_{len(edges)+1}",
                    "source": did,
                    "target": sid,
                    "relationship": "CITES",
                    "confidence": 0.9,
                    "explanation": f"Document cites statutory provision {stat_clean}",
                })

        # 2. Parties
        party_match = re.search(r"([A-Z][a-zA-Z\s\.]{2,35}\s+(?:Versus|Vs\.?|V/S)\s+[A-Z][a-zA-Z\s\.]{2,35})", text)
        if party_match:
            parties_str = party_match.group(1).strip()
            add_node(parties_str, "party", doc, page, text[:250], 0.92)

        # 3. Witnesses / Statements
        witness_match = re.search(r"(?:PW[-\s]?\d+|DW[-\s]?\d+|Witness|Deposition|Statement of)\s+([A-Za-z\s\.]{3,30})", text, re.IGNORECASE)
        if witness_match:
            w_name = witness_match.group(0).strip()
            wid = add_node(w_name, "witness", doc, page, text[:300], 0.88)
            fid = add_node(f"Statement recorded on p.{page}", "fact", doc, page, text[:250], 0.8)
            edges.append({
                "id": f"e_{len(edges)+1}",
                "source": wid,
                "target": fid,
                "relationship": "ASSERTED_BY",
                "confidence": 0.85,
                "explanation": f"{w_name} recorded oral or written statement",
            })

        # 4. Dates & Events
        date_matches = re.findall(r"\b(?:\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s,]+\d{4})\b", text)
        for dt in set(date_matches[:2]):
            did = add_node(f"Event: {dt}", "date_event", doc, page, text[:250], 0.9)

        # 5. Claims & Findings
        if re.search(r"\b(?:dishonour|cheque|default|breach|injunction|bail|guilty|liable)\b", text, re.IGNORECASE):
            cid = add_node(f"Plea / Contention (p.{page})", "claim", doc, page, text[:300], 0.82)
            did = add_node(f"Record: {doc}", "evidence", doc, page, text[:200], 0.85)
            edges.append({
                "id": f"e_{len(edges)+1}",
                "source": did,
                "target": cid,
                "relationship": "SUPPORTED_BY",
                "confidence": 0.82,
                "explanation": "Documentary record supports legal claim",
            })

    # Ensure at least minimal connected graph
    if not nodes:
        dummy_id1 = add_node("Primary Legal Dispute", "issue", "case.pdf", 1, "Core case issue under examination", 0.9)
        dummy_id2 = add_node("Documentary Evidence", "evidence", "case.pdf", 1, "Uploaded evidentiary record", 0.9)
        edges.append({
            "id": "e_init",
            "source": dummy_id2,
            "target": dummy_id1,
            "relationship": "RELATED_TO",
            "confidence": 0.9,
            "explanation": "Primary evidentiary nexus",
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "summary": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "node_types": list(set(n["type"] for n in nodes)),
            "extraction_method": "heuristic_fallback",
        }
    }


def extract_evidence_graph_with_llm(records: List[Dict[str, Any]], client: Any) -> Dict[str, Any]:
    """
    Extracts a fully grounded, schema-validated Legal Evidence & Claim Graph using Groq/Gemini.
    Falls back gracefully to heuristic_extract_graph on any validation failure.
    """
    if not records:
        return {"nodes": [], "edges": [], "summary": {"total_nodes": 0, "total_edges": 0}}

    # Prepare compact corpus summary
    chunks_text = []
    for i, r in enumerate(records[:18]):
        doc = r.get("source_file") or "doc.pdf"
        page = r.get("page") or 1
        txt = (r.get("raw_text") or r.get("text") or "")[:450]
        chunks_text.append(f"[{i+1}] File: {doc} | Page: {page}\n{txt}")
    context = "\n\n".join(chunks_text)

    prompt = f"""You are a specialized Legal Knowledge Graph Engineer.
Analyze the following private Indian case document excerpts and construct a precise, factual Evidence & Claim Graph.

CASE DOCUMENTS:
{context}

RULES:
1. Extract nodes strictly from the provided text. Never invent parties, statutes, or evidence.
2. Node types MUST be one of:
   ["issue", "claim", "counterclaim", "fact", "party", "witness", "evidence", "statute", "precedent", "date_event", "argument", "finding"]
3. Relationships MUST be one of:
   ["SUPPORTS", "CONTRADICTS", "CITES", "REBUTS", "DISTINGUISHES", "OVERRULES", "DEPENDS_ON", "ASSERTED_BY", "SUPPORTED_BY", "RELATED_TO"]
4. Every node MUST include exact "source_document", "page" (integer), verbatim "passage" (5-30 words), and "confidence" (0.5 to 1.0).
5. Output MUST be valid JSON only with NO markdown fences, matching this schema:
{{
  "nodes": [
    {{
      "id": "n1",
      "label": "Short human-readable title (max 8 words)",
      "type": "claim",
      "source_document": "filename.pdf",
      "page": 1,
      "passage": "Exact verbatim excerpt from text",
      "confidence": 0.95
    }}
  ],
  "edges": [
    {{
      "id": "e1",
      "source": "n1",
      "target": "n2",
      "relationship": "SUPPORTS",
      "confidence": 0.9,
      "explanation": "Short 1-sentence explanation of why source relates to target"
    }}
  ]
}}
Extract between 6 to 25 essential nodes and their genuine relationships.
"""

    if not client:
        return heuristic_extract_graph(records)

    try:
        from llm_router import route_task
        from groq import Groq

        # Attempt structured completion
        resp = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": "You output strictly valid JSON conforming to the legal graph schema. No explanation or commentary."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1,
            max_tokens=2600,
            response_format={"type": "json_object"} if hasattr(client, "chat") else None,
        )
        content = resp.choices[0].message.content or ""
        # Clean json
        m = re.search(r"\{.*\}", content, re.DOTALL)
        if not m:
            logger.warning("No JSON structure in LLM evidence graph response; falling back to heuristic.")
            return heuristic_extract_graph(records)

        data = json.loads(m.group(0))
        raw_nodes = data.get("nodes", [])
        raw_edges = data.get("edges", [])

        # Validate nodes and edges
        valid_nodes = []
        valid_node_ids = set()

        for n in raw_nodes:
            nid = str(n.get("id") or f"n_{len(valid_nodes)+1}")
            ntype = str(n.get("type", "fact")).lower()
            if ntype not in NODE_TYPES:
                ntype = "fact"
            label = str(n.get("label") or "Legal Point")[:100]
            valid_nodes.append({
                "id": nid,
                "label": label,
                "type": ntype,
                "source_document": str(n.get("source_document") or (records[0].get("source_file") if records else "doc.pdf")),
                "page": int(n.get("page") or 1),
                "passage": _clean_text_snippet(str(n.get("passage") or label)),
                "document_id": str(n.get("source_document") or "doc.pdf"),
                "confidence": float(max(0.1, min(1.0, float(n.get("confidence") or 0.85)))),
            })
            valid_node_ids.add(nid)

        valid_edges = []
        for e in raw_edges:
            src = str(e.get("source"))
            tgt = str(e.get("target"))
            rel = str(e.get("relationship", "RELATED_TO")).upper()
            if rel not in RELATIONSHIP_TYPES:
                rel = "RELATED_TO"
            if src in valid_node_ids and tgt in valid_node_ids and src != tgt:
                valid_edges.append({
                    "id": str(e.get("id") or f"e_{len(valid_edges)+1}"),
                    "source": src,
                    "target": tgt,
                    "relationship": rel,
                    "confidence": float(max(0.1, min(1.0, float(e.get("confidence") or 0.8)))),
                    "explanation": str(e.get("explanation") or f"{src} {rel} {tgt}")[:200],
                })

        if not valid_nodes:
            return heuristic_extract_graph(records)

        return {
            "nodes": valid_nodes,
            "edges": valid_edges,
            "summary": {
                "total_nodes": len(valid_nodes),
                "total_edges": len(valid_edges),
                "node_types": list(set(n["type"] for n in valid_nodes)),
                "extraction_method": "llm_grounded",
            }
        }
    except Exception as exc:
        logger.error(f"LLM evidence graph extraction failed: {exc}", exc_info=True)
        return heuristic_extract_graph(records)


def build_evidence_graph_from_intelligence(intelligence: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically convert canonical Case Intelligence into a validated Evidence Graph.

    Zero extra LLM calls. Preserves provenance (document_id, source_document, page,
    passage, confidence) and guarantees every edge references existing node IDs.
    """
    if not isinstance(intelligence, dict):
        return {"nodes": [], "edges": [], "summary": {"total_nodes": 0, "total_edges": 0, "extraction_method": "canonical_intelligence"}}

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    node_keys: Dict[tuple, str] = {}
    edge_keys: set = set()

    def add_node(label: str, ntype: str, source_doc: Any = None, page: Any = None, passage: str = "", conf: float = 0.9) -> Optional[str]:
        clean_label = str(label or "").strip()
        if not clean_label:
            return None
        t = ntype if ntype in NODE_TYPES else "fact"
        key = (t, clean_label.lower()[:90])
        if key in node_keys:
            return node_keys[key]
        nid = f"n_{len(nodes) + 1}"
        node_keys[key] = nid
        doc_name = str(source_doc or "Case Record")
        try:
            pg = int(page) if page not in (None, "", "?") else 1
        except (TypeError, ValueError):
            pg = 1
        nodes.append({
            "id": nid,
            "label": clean_label[:100],
            "type": t,
            "source_document": doc_name,
            "source_file": doc_name,
            "page": pg,
            "passage": _clean_text_snippet(passage or clean_label),
            "document_id": doc_name,
            "confidence": float(max(0.1, min(1.0, conf))),
        })
        return nid

    def add_edge(src: Optional[str], tgt: Optional[str], rel: str, explanation: str = "", conf: float = 0.85) -> None:
        if not src or not tgt or src == tgt:
            return
        r = rel.upper() if rel.upper() in RELATIONSHIP_TYPES else "RELATED_TO"
        ek = (src, tgt, r)
        if ek in edge_keys:
            return
        edge_keys.add(ek)
        edges.append({
            "id": f"e_{len(edges) + 1}",
            "source": src,
            "target": tgt,
            "relationship": r,
            "confidence": float(max(0.1, min(1.0, conf))),
            "explanation": str(explanation or f"{r.replace('_', ' ').title()}")[:220],
        })

    # 1. Legal Issues
    issue_ids: List[str] = []
    for iss in intelligence.get("legal_issues") or []:
        if isinstance(iss, dict):
            nid = add_node(iss.get("issue") or iss.get("title"), "issue", iss.get("source_file"), iss.get("page"), iss.get("basis") or iss.get("issue") or "", 0.92)
            if nid:
                issue_ids.append(nid)
                if iss.get("basis"):
                    sid = add_node(str(iss["basis"])[:80], "statute", iss.get("source_file"), iss.get("page"), str(iss["basis"]), 0.9)
                    add_edge(nid, sid, "CITES", f"Issue relies on {iss['basis']}", 0.9)
        elif isinstance(iss, str):
            nid = add_node(iss, "issue", None, None, iss, 0.88)
            if nid:
                issue_ids.append(nid)

    primary_issue = issue_ids[0] if issue_ids else None

    # 2. Parties
    party_ids: Dict[str, str] = {}
    for p in intelligence.get("parties") or []:
        if isinstance(p, dict):
            name = p.get("name") or p.get("party")
            role = p.get("role")
            label = f"{name} ({role})" if name and role else (name or role)
            nid = add_node(label, "party", p.get("source_file"), p.get("page"), label or "", 0.92)
            if nid and name:
                party_ids[str(name).lower()] = nid

    # 3. Statutory Provisions
    for st in intelligence.get("statutes") or []:
        if isinstance(st, dict):
            prov = st.get("provision") or st.get("section") or st.get("statute")
            sid = add_node(prov, "statute", st.get("source_file"), st.get("page"), st.get("context") or str(prov), 0.93)
            if sid and primary_issue:
                add_edge(primary_issue, sid, "CITES", st.get("context") or f"Applies {prov}", 0.88)
        elif isinstance(st, str):
            sid = add_node(st, "statute", None, None, st, 0.9)
            if sid and primary_issue:
                add_edge(primary_issue, sid, "CITES", f"Applies {st}", 0.85)

    # 4. Evidence Items
    for ev in intelligence.get("evidence") or []:
        if not isinstance(ev, dict):
            continue
        ev_type = "witness" if ev.get("type") == "testimonial" else "evidence"
        eid = add_node(ev.get("label") or ev.get("summary"), ev_type, ev.get("source_file"), ev.get("page"), ev.get("summary") or "", 0.9)
        if eid and primary_issue:
            supports = str(ev.get("supports") or "unknown").lower()
            rel = "SUPPORTS" if supports in {"prosecution", "petitioner", "plaintiff", "complainant"} else ("REBUTS" if supports in {"defence", "defense", "respondent", "accused"} else "RELATED_TO")
            add_edge(eid, primary_issue, rel, ev.get("summary") or f"Evidence ({supports})", 0.86)

    # 5. Material Facts
    for f in (intelligence.get("important_facts") or [])[:10]:
        if isinstance(f, dict):
            fid = add_node(f.get("fact") or f.get("description"), "fact", f.get("source_file"), f.get("page"), f.get("fact") or "", 0.88)
            if fid and primary_issue:
                add_edge(fid, primary_issue, "SUPPORTS", "Material fact in record", 0.82)
        elif isinstance(f, str):
            fid = add_node(f, "fact", None, None, f, 0.85)
            if fid and primary_issue:
                add_edge(fid, primary_issue, "SUPPORTS", "Material fact in record", 0.8)

    # 6. Claims
    for cl in intelligence.get("claims") or []:
        if isinstance(cl, dict):
            cid = add_node(cl.get("claim") or cl.get("topic"), "claim", cl.get("source_file"), cl.get("page"), cl.get("claim") or "", 0.88)
            if cid and primary_issue:
                add_edge(cid, primary_issue, "DEPENDS_ON", f"Claim regarding {cl.get('topic') or 'dispute'}", 0.84)

    # 7. Contradictions -> CONTRADICTS edges
    for c in intelligence.get("contradictions") or []:
        if not isinstance(c, dict):
            continue
        a_id = add_node(c.get("statement_a") or f"Assertion A: {c.get('issue')}", "claim", c.get("source_a"), c.get("page_a"), c.get("statement_a") or "", 0.86)
        b_id = add_node(c.get("statement_b") or f"Assertion B: {c.get('issue')}", "counterclaim", c.get("source_b"), c.get("page_b"), c.get("statement_b") or "", 0.86)
        if a_id and b_id:
            add_edge(a_id, b_id, "CONTRADICTS", c.get("explanation") or c.get("issue") or "Conflicting assertions", 0.9)

    # 8. Timeline Milestones
    for ev in (intelligence.get("timeline") or [])[:8]:
        if isinstance(ev, dict):
            dt = ev.get("date") or ""
            lbl = f"{dt}: {ev.get('event')}" if dt else ev.get("event")
            tid = add_node(lbl, "date_event", ev.get("source_file"), ev.get("page"), ev.get("event") or "", 0.87)
            if tid and primary_issue:
                add_edge(tid, primary_issue, "RELATED_TO", "Chronological milestone", 0.8)

    # 9. Statutory Transitions (IPC/CrPC/IEA -> BNS/BNSS/BSA)
    for tr in (intelligence.get("statutory_transitions") or {}).get("mappings") or []:
        if not isinstance(tr, dict):
            continue
        prov_list = tr.get("provenance") or []
        p0 = prov_list[0] if prov_list else {}
        legacy_lbl = f"{tr['legacy_law']} §{tr['legacy_section']}" if tr.get("legacy_law") else None
        new_lbl = f"{tr['new_law']} §{tr['new_section']}" if tr.get("new_law") else None
        old_id = add_node(legacy_lbl, "statute", p0.get("document_name"), p0.get("page_number"), tr.get("title") or "", 0.92) if legacy_lbl else None
        new_id = add_node(new_lbl, "statute", p0.get("document_name"), p0.get("page_number"), tr.get("change_summary") or "", 0.92) if new_lbl else None
        if old_id and primary_issue:
            add_edge(primary_issue, old_id, "APPLIES_PROVISION", f"Applies {legacy_lbl}", 0.88)
        if old_id and new_id:
            add_edge(old_id, new_id, "TRANSITION_RELATION", f"{tr.get('relationship_type', 'MODIFIED')}: {tr.get('change_summary', '')[:120]}", 0.9)

    # Validate edge integrity: never allow edges pointing to nonexistent nodes
    valid_ids = {n["id"] for n in nodes}
    clean_edges = [e for e in edges if e["source"] in valid_ids and e["target"] in valid_ids and e["source"] != e["target"]]

    return {
        "nodes": nodes,
        "edges": clean_edges,
        "summary": {
            "total_nodes": len(nodes),
            "total_edges": len(clean_edges),
            "node_types": sorted(set(n["type"] for n in nodes)),
            "extraction_method": "canonical_intelligence",
        },
    }
