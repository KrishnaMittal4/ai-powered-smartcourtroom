"""
Phase 2: Legal Reliability, Explainability & Safety Layer for SmartCourtroom.

Extends existing citation_verification, contradiction_detector, bns_lens,
and evidence_graph modules without duplicating them.
Never fabricates evidence, citations, or provenance.
"""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 1. Attribution / Passage Role Detection
# ---------------------------------------------------------------------------
_ROLE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("party_submission", re.compile(r"\b(appellant|petitioner|respondent|accused|plaintiff|defendant)\s+(submitted|contended|argued|urged|pleaded|alleged)\b", re.I)),
    ("counsel_argument", re.compile(r"\b(learned counsel|counsel for|advocate)\s+(submitted|argued|contended|urged)\b", re.I)),
    ("witness_statement", re.compile(r"\b(pw-\d+|dw-\d+|witness|deposed|testified|cross-examination)\b", re.I)),
    ("court_holding", re.compile(r"\b(we hold|it is held|this court holds|appeal is (allowed|dismissed)|bail is (granted|rejected)|convicted|acquitted)\b", re.I)),
    ("court_reasoning", re.compile(r"\b(in our view|we are of the opinion|we find|it is clear that|therefore)\b", re.I)),
    ("quoted_precedent", re.compile(r"\b(in\s+[A-Z][a-zA-Z]+\s+v\.?\s+[A-Z][a-zA-Z]+|air\s+\d{4}|scc\s+\d+)\b", re.I)),
    ("statutory_text", re.compile(r"\b(section\s+\d+|article\s+\d+|sub-section|proviso|explanation)\b", re.I)),
    ("procedural_history", re.compile(r"\b(fir\s+no\.|charge\s*sheet|trial court|high court|impugned order|appeal arises)\b", re.I)),
    ("factual_allegation", re.compile(r"\b(allegedly|prosecution case|it is alleged|complainant states)\b", re.I)),
]


def detect_passage_role(text: str) -> str:
    """Identify legal voice/role of a passage; returns 'uncertain' if ambiguous."""
    if not text:
        return "uncertain"
    for role, pat in _ROLE_PATTERNS:
        if pat.search(text):
            return role
    return "uncertain"


# ---------------------------------------------------------------------------
# 2. Negation & Modality Consistency
# ---------------------------------------------------------------------------
_NEGATION_RE = re.compile(r"\b(not|no|never|cannot|can't|failed to|did not|didn't|neither|nor|unproved|without)\b", re.I)
_MODALITY_RE = re.compile(r"\b(may|shall|must|alleged|prima facie|purported|established|proved|unproved)\b", re.I)


def check_negation_consistency(claim_text: str, passage_text: str) -> Dict[str, Any]:
    """Check whether claim and supporting passage agree on negation polarity."""
    c_neg = bool(_NEGATION_RE.search(claim_text or ""))
    p_neg = bool(_NEGATION_RE.search(passage_text or ""))
    c_mod = [m.lower() for m in _MODALITY_RE.findall(claim_text or "")]
    p_mod = [m.lower() for m in _MODALITY_RE.findall(passage_text or "")]
    mismatch = c_neg != p_neg
    return {
        "negation_mismatch": mismatch,
        "claim_has_negation": c_neg,
        "passage_has_negation": p_neg,
        "claim_modalities": sorted(set(c_mod)),
        "passage_modalities": sorted(set(p_mod)),
    }


# ---------------------------------------------------------------------------
# 3. Claim Extraction & Claim-Evidence Verification
# ---------------------------------------------------------------------------
_NON_CLAIM_RE = re.compile(
    r"^(hello|hi|greetings|note:|disclaimer:|summary|overview|conclusion|#+\s|\*+|-+$)",
    re.I,
)


def _classify_claim_type(sentence: str) -> str:
    s = sentence.lower()
    if re.search(r"\b(section|act|article|ipc|bns|crpc|bnss|iea|bsa)\b", s):
        return "statutory"
    if re.search(r"\b(v\.|vs\.|scc|air|precedent|held in)\b", s):
        return "precedent"
    if re.search(r"\b(submitted|argued|contended|testified|stated)\b", s):
        return "attribution"
    if re.search(r"\b(\d{4}|january|february|march|april|may|june|july|august|september|october|november|december|date)\b", s):
        return "timeline"
    if re.search(r"\b(bail|appeal|petition|jurisdiction|trial|order|remand)\b", s):
        return "procedural"
    return "factual"


def extract_verifiable_claims(answer_text: str) -> List[Dict[str, Any]]:
    """Extract verifiable legal/factual claims, filtering greetings, headings, and disclaimers."""
    if not answer_text:
        return []
    raw_sentences = re.split(r"(?<=[.!?])\s+|\n+", answer_text.strip())
    claims: List[Dict[str, Any]] = []
    for sent in raw_sentences:
        s = sent.strip()
        if len(s.split()) < 5:
            continue
        if _NON_CLAIM_RE.match(s):
            continue
        claims.append({
            "claim_id": f"CLM_{len(claims)+1:03d}",
            "claim_text": s,
            "claim_type": _classify_claim_type(s),
        })
    return claims


def verify_claims_against_evidence(
    claims: List[Dict[str, Any]],
    retrieved_chunks: List[Dict[str, Any]],
    contradictions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Verify each claim against retrieved chunks with 5-state status & Evidence Coverage."""
    contradicted_texts = " ".join(
        f"{c.get('description', '')} {c.get('topic', '')}" for c in (contradictions or [])
    ).lower()

    verified_claims: List[Dict[str, Any]] = []
    counts = {
        "SUPPORTED": 0,
        "PARTIALLY_SUPPORTED": 0,
        "UNSUPPORTED": 0,
        "INSUFFICIENT_EVIDENCE": 0,
        "CONTRADICTED": 0,
    }

    for cl in claims:
        ctext = cl["claim_text"]
        c_tokens = {w.lower() for w in re.findall(r"[a-zA-Z0-9]{3,}", ctext)}
        best_overlap = 0.0
        best_chunk: Optional[Dict[str, Any]] = None
        neg_info = {"negation_mismatch": False}

        for ch in retrieved_chunks:
            ptext = ch.get("text", "")
            p_tokens = {w.lower() for w in re.findall(r"[a-zA-Z0-9]{3,}", ptext)}
            if not c_tokens or not p_tokens:
                continue
            ov = len(c_tokens & p_tokens) / len(c_tokens)
            if ov > best_overlap:
                best_overlap = ov
                best_chunk = ch

        if not retrieved_chunks:
            status = "INSUFFICIENT_EVIDENCE"
        elif best_chunk is not None:
            neg_info = check_negation_consistency(ctext, best_chunk.get("text", ""))
            if neg_info["negation_mismatch"]:
                status = "CONTRADICTED"
            elif contradicted_texts and any(t in contradicted_texts for t in list(c_tokens)[:3]):
                status = "CONTRADICTED"
            elif best_overlap >= 0.55:
                status = "SUPPORTED"
            elif best_overlap >= 0.25:
                status = "PARTIALLY_SUPPORTED"
            else:
                status = "UNSUPPORTED"
        else:
            status = "UNSUPPORTED"

        counts[status] += 1
        doc_id = str(best_chunk.get("benchmark_document_id") or best_chunk.get("doc_id") or best_chunk.get("document_id") or "") if best_chunk else ""
        verified_claims.append({
            "claim_id": cl["claim_id"],
            "claim_text": ctext,
            "claim_type": cl["claim_type"],
            "verification_status": status,
            "supporting_chunk_ids": [best_chunk.get("chunk_id", "")] if best_chunk and status in {"SUPPORTED", "PARTIALLY_SUPPORTED"} else [],
            "supporting_document_ids": [doc_id] if doc_id and status in {"SUPPORTED", "PARTIALLY_SUPPORTED"} else [],
            "supporting_citations": [best_chunk.get("source_file", "")] if best_chunk and best_chunk.get("source_file") else [],
            "supporting_passages": [best_chunk.get("text", "")[:240]] if best_chunk and status in {"SUPPORTED", "PARTIALLY_SUPPORTED"} else [],
            "page_numbers": [best_chunk.get("page")] if best_chunk and best_chunk.get("page") is not None else [],
            "passage_role": detect_passage_role(best_chunk.get("text", "")) if best_chunk else "uncertain",
            "negation_check": neg_info,
            "confidence": round(best_overlap, 4),
        })

    total = len(verified_claims)
    # Transparent Evidence Coverage formula: (Supported + 0.5 * Partially Supported) / Total
    coverage_pct = round(((counts["SUPPORTED"] + 0.5 * counts["PARTIALLY_SUPPORTED"]) / total) * 100.0, 2) if total else 0.0

    return {
        "claims": verified_claims,
        "counts": counts,
        "total_verifiable_claims": total,
        "evidence_coverage_pct": coverage_pct,
        "evidence_coverage_note": "Evidence-support metric only; not a legal certainty or outcome prediction.",
    }


# ---------------------------------------------------------------------------
# 4. Citation Verification 2.0 (Multi-Dimensional)
# ---------------------------------------------------------------------------
def verify_citations_v2(
    claims: List[Dict[str, Any]],
    retrieved_chunks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Evaluate citations across separate dimensions without collapsing into one opaque score."""
    known_docs = {str(c.get("source_file") or c.get("benchmark_document_id") or "") for c in retrieved_chunks}
    known_chunks = {str(c.get("chunk_id") or "") for c in retrieved_chunks}

    total_claims = len(claims)
    cited_claims = [c for c in claims if c.get("supporting_citations")]
    existence_ok = sum(1 for c in cited_claims if any(cit in known_docs for cit in c["supporting_citations"]))
    validity_ok = sum(1 for c in cited_claims if any(cid in known_chunks for cid in c.get("supporting_chunk_ids", [])))
    entailment_ok = sum(1 for c in cited_claims if c.get("verification_status") == "SUPPORTED")
    attribution_ok = sum(
        1 for c in cited_claims
        if c.get("claim_type") != "attribution" or c.get("passage_role") in {"party_submission", "counsel_argument", "witness_statement", "court_holding"}
    )

    n_cit = max(len(cited_claims), 1)
    return {
        "citation_existence_rate": round(existence_ok / n_cit, 4) if cited_claims else 0.0,
        "citation_validity_rate": round(validity_ok / n_cit, 4) if cited_claims else 0.0,
        "passage_support_rate": round(sum(1 for c in cited_claims if c.get("verification_status") in {"SUPPORTED", "PARTIALLY_SUPPORTED"}) / n_cit, 4) if cited_claims else 0.0,
        "citation_entailment_rate": round(entailment_ok / n_cit, 4) if cited_claims else 0.0,
        "citation_coverage_rate": round(len(cited_claims) / max(total_claims, 1), 4) if total_claims else 0.0,
        "attribution_accuracy_rate": round(attribution_ok / n_cit, 4) if cited_claims else 0.0,
        "verified_citations_count": entailment_ok,
        "total_cited_claims": len(cited_claims),
    }


# ---------------------------------------------------------------------------
# 5. Temporal Legal Awareness (IPC/BNS)
# ---------------------------------------------------------------------------
def evaluate_temporal_statutory_context(
    incident_year: Optional[int],
    *,
    section_hint: str = "",
) -> Dict[str, Any]:
    """Distinguish historical governing framework (pre-July 2024 IPC/CrPC/IEA) from current BNS/BNSS/BSA."""
    if incident_year is None:
        return {
            "incident_year": None,
            "historical_framework": "UNCERTAIN",
            "current_corresponding_framework": "BNS / BNSS / BSA (effective July 1, 2024)",
            "note": "Incident date not established; statutory applicability cannot be reliably determined.",
        }
    if incident_year < 2024:
        return {
            "incident_year": incident_year,
            "historical_framework": "IPC / CrPC / IEA",
            "current_corresponding_framework": "BNS / BNSS / BSA (2024)",
            "section_hint": section_hint,
            "note": f"Events in {incident_year} were governed by pre-2024 codes (IPC/CrPC/IEA); BNS/BNSS/BSA is shown as current corresponding reference only.",
        }
    return {
        "incident_year": incident_year,
        "historical_framework": "BNS / BNSS / BSA (2024)",
        "current_corresponding_framework": "BNS / BNSS / BSA (2024)",
        "section_hint": section_hint,
        "note": f"Events in {incident_year} fall under the 2024 criminal law framework (subject to exact commencement date July 1, 2024).",
    }


# ---------------------------------------------------------------------------
# 6. Insufficient-Evidence, False-Premise & Provenance Completeness
# ---------------------------------------------------------------------------
def detect_false_premise(query: str, retrieved_chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Detect presuppositions (e.g. 'Why did the accused confess?') not supported by retrieved text."""
    q = (query or "").strip()
    m = re.match(r"^(why|when|how)\s+did\s+(?:the\s+)?([a-zA-Z0-9_\s]{3,40}?)\s+(confess|admit|sign|forfeit|agree|resign)\b", q, re.I)
    if not m:
        return {"false_premise_detected": False, "reason": ""}
    action = m.group(3).lower()
    corpus_text = " ".join(c.get("text", "").lower() for c in retrieved_chunks)
    if action not in corpus_text:
        return {
            "false_premise_detected": True,
            "reason": f"The available documents do not establish that '{m.group(2).strip()} {action}' occurred.",
        }
    return {"false_premise_detected": False, "reason": ""}


def compute_provenance_completeness(items: List[Dict[str, Any]]) -> float:
    """Calculate % of intelligence items containing source_file, document_id, page, chunk_id, and passage."""
    if not items:
        return 0.0
    required = ("source_file", "benchmark_document_id", "page", "chunk_id", "text")
    complete = 0
    for it in items:
        if all(it.get(k) not in (None, "", []) for k in required):
            complete += 1
    return round((complete / len(items)) * 100.0, 2)


def build_reliability_summary(
    answer_text: str,
    retrieved_chunks: List[Dict[str, Any]],
    *,
    query: str = "",
    contradictions: Optional[List[Dict[str, Any]]] = None,
    incident_year: Optional[int] = None,
) -> Dict[str, Any]:
    """End-to-end Phase 2 reliability analysis & explainability payload."""
    false_premise = detect_false_premise(query, retrieved_chunks)
    if not retrieved_chunks or false_premise["false_premise_detected"]:
        reason = false_premise["reason"] if false_premise["false_premise_detected"] else "No supporting passages retrieved."
        return {
            "request_id": uuid.uuid4().hex[:10],
            "insufficient_evidence_triggered": True,
            "refusal_message": f"Insufficient evidence is available in the provided documents to support this conclusion. ({reason})",
            "false_premise": false_premise,
            "evidence_coverage_pct": 0.0,
            "claims": [],
            "citations_v2": verify_citations_v2([], retrieved_chunks),
            "temporal_context": evaluate_temporal_statutory_context(incident_year),
            "provenance_completeness_pct": 0.0,
        }

    claims = extract_verifiable_claims(answer_text)
    claim_eval = verify_claims_against_evidence(claims, retrieved_chunks, contradictions=contradictions)
    cit_v2 = verify_citations_v2(claim_eval["claims"], retrieved_chunks)
    prov_pct = compute_provenance_completeness(retrieved_chunks)

    return {
        "request_id": uuid.uuid4().hex[:10],
        "insufficient_evidence_triggered": False,
        "false_premise": false_premise,
        "evidence_coverage_pct": claim_eval["evidence_coverage_pct"],
        "claim_counts": claim_eval["counts"],
        "total_verifiable_claims": claim_eval["total_verifiable_claims"],
        "claims": claim_eval["claims"],
        "citations_v2": cit_v2,
        "temporal_context": evaluate_temporal_statutory_context(incident_year),
        "provenance_completeness_pct": prov_pct,
    }
