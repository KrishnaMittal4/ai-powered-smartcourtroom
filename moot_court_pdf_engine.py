"""
Moot Court Fast PDF Extraction & Grounded Retrieval Engine
===========================================================
Ultra-fast in-memory parsing of judgment PDFs via PyMuPDF (fitz) with zero-hallucination
provenance tracking for LangGraph Moot Court multi-agent debates.
"""

import io
import re
import logging
from typing import Dict, List, Any, Tuple, Optional
import fitz  # PyMuPDF compiled C engine
from rank_bm25 import BM25Okapi

logger = logging.getLogger(__name__)


def fast_extract_judgment_pdf(pdf_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Extracts structured paragraphs, exhibits, and legal headnotes from in-memory PDF bytes in <60ms.
    Returns:
      {
        "filename": filename,
        "page_count": int,
        "total_chars": int,
        "case_title": str,
        "court": str,
        "chunks": [{"text": str, "page": int, "block_id": int, "source_file": str}],
        "raw_text": str,
        "suggested_dispute": str
      }
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_count = len(doc)
    
    chunks = []
    full_text_parts = []
    first_page_text = ""

    for page_idx, page in enumerate(doc, start=1):
        blocks = page.get_text("blocks")
        page_text = page.get_text("text").strip()
        if page_idx == 1:
            first_page_text = page_text
        full_text_parts.append(page_text)

        for b in blocks:
            # b: (x0, y0, x1, y1, text, block_no, block_type)
            text = b[4].strip()
            # Clean up whitespace and drop headers/empty blocks
            cleaned = re.sub(r"\s+", " ", text).strip()
            if len(cleaned) >= 35:  # meaningful legal sentence/paragraph
                chunks.append({
                    "text": cleaned,
                    "page": page_idx,
                    "block_id": b[5],
                    "source_file": filename,
                })

    raw_text = "\n\n".join(full_text_parts)
    total_chars = len(raw_text)

    # Deterministic metadata & dispute extraction from first page (Headnote)
    court = "High Court / Supreme Court"
    court_match = re.search(r"(IN THE HIGH COURT OF [^\n]+|SUPREME COURT OF INDIA|[A-Z\s]+DISTRICT COURT)", first_page_text, re.IGNORECASE)
    if court_match:
        court = court_match.group(1).strip()

    case_title = filename.replace(".pdf", "").replace("_", " ")
    title_match = re.search(r"([A-Z][a-zA-Z\s\.\-]{2,40}\s+(?:Versus|Vs\.?|V/S)\s+[A-Z][a-zA-Z\s\.\-]{2,40})", first_page_text, re.IGNORECASE)
    if title_match:
        case_title = title_match.group(1).strip()

    # Detect legal question / issue statement in the judgment text
    suggested_dispute = ""
    issue_match = re.search(r"(?:ISSUE|QUESTION OF LAW|POINTS FOR DETERMINATION|HELD)[:\s]+([^\n\.]+(?:\.[^\n\.]+){1,3})", raw_text, re.IGNORECASE)
    if issue_match:
        suggested_dispute = issue_match.group(1).strip()
    elif len(raw_text) > 100:
        # Fallback: synthesize dispute from case title and top section mentions
        sections = re.findall(r"(?:Section|Sec\.|Order\s+\d+\s+Rule\s+\d+|Article)\s+\w+(?:\s+of\s+[A-Za-z\s]+)?", raw_text, re.IGNORECASE)
        top_sec = ", ".join(list(dict.fromkeys(sections))[:2])
        if top_sec:
            suggested_dispute = f"Adjudication in {case_title} concerning {top_sec} and evidentiary proof of liability."
        else:
            suggested_dispute = f"Legal dispute arising out of {case_title} regarding evidentiary proof and maintainability."

    return {
        "filename": filename,
        "page_count": page_count,
        "total_chars": total_chars,
        "case_title": case_title,
        "court": court,
        "chunks": chunks,
        "raw_text": raw_text,
        "suggested_dispute": suggested_dispute,
        "dispute_chips": generate_dispute_chips(raw_text, case_title, suggested_dispute),
    }


def retrieve_grounded_judgment_passages(
    chunks: List[Dict[str, Any]],
    dispute: str,
    embed_model: Any = None,
    top_k: int = 3,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Dual-perspective hybrid retrieval specifically over the uploaded judgment chunks.
    Petitioner: Focuses on ingredients of offence/civil breach, statutory presumption, proof, debt, violation.
    Respondent: Focuses on rebuttal, lack of ingredients, limitation bar, bona fides, exceptions, acquittal/quashing.
    """
    if not chunks:
        return [], []

    tokenized_corpus = [c["text"].lower().split() for c in chunks]
    bm25 = BM25Okapi(tokenized_corpus)

    # 1. Petitioner perspective query
    pet_query_tokens = f"{dispute} violation breach liability presumption proved dishonour debt maintainable mandatory".lower().split()
    pet_scores = bm25.get_scores(pet_query_tokens)
    pet_top_indices = sorted(range(len(pet_scores)), key=lambda i: pet_scores[i], reverse=True)[:top_k]
    
    petitioner_passages = []
    for idx in pet_top_indices:
        c = chunks[idx]
        petitioner_passages.append({
            "case_name": c.get("source_file"),
            "source_file": c.get("source_file"),
            "court": f"Page {c.get('page')}",
            "page": c.get("page"),
            "block_id": c.get("block_id"),
            "text": c.get("text"),
            "score": float(pet_scores[idx]),
        })

    # 2. Respondent perspective query
    resp_query_tokens = f"{dispute} rebuttal defense exception not proved limitation discharge bona fide acquittal quashed lack of notice".lower().split()
    resp_scores = bm25.get_scores(resp_query_tokens)
    resp_top_indices = sorted(range(len(resp_scores)), key=lambda i: resp_scores[i], reverse=True)[:top_k]

    respondent_passages = []
    for idx in resp_top_indices:
        c = chunks[idx]
        respondent_passages.append({
            "case_name": c.get("source_file"),
            "source_file": c.get("source_file"),
            "court": f"Page {c.get('page')}",
            "page": c.get("page"),
            "block_id": c.get("block_id"),
            "text": c.get("text"),
            "score": float(resp_scores[idx]),
        })

    return petitioner_passages, respondent_passages


_STATUTE_CITATION_RE = re.compile(
    r"\b(?:section|sec\.?|article)\s+\d+[a-z]?\b"
    r"|\border\s+\d+(?:\s+rule\s+\d+[a-z]?)?\b",
    re.IGNORECASE,
)
_MALFORMED_CITATION_RE = re.compile(
    r"\b(?:section|sec\.?|article|order)\s+(?!\d)([a-z][\w-]*)",
    re.IGNORECASE,
)
_CASE_CITATION_RE = re.compile(
    r"\b[A-Z][\w.&'’-]*(?:\s+[A-Z][\w.&'’-]*){0,5}"
    r"\s+v(?:s\.?)?\s+[A-Z][\w.&'’-]*(?:\s+[A-Z][\w.&'’-]*){0,5}\b"
)


def _citation_key(reference: str) -> str:
    normalized = re.sub(r"\s+", " ", reference.strip().lower())
    return re.sub(r"\bsec\.?\b", "section", normalized)


def verify_grounded_claims(
    raw_text: Optional[str],
    submissions: List[str],
) -> Dict[str, Any]:
    """Check legal citations against the available judgment or retrieved evidence."""
    nonempty_submissions = [text.strip() for text in submissions if isinstance(text, str) and text.strip()]
    if not nonempty_submissions:
        return {
            "verified": False,
            "status": "NO_TEXT_TO_VERIFY",
            "reason": "No argument text was available for citation verification.",
            "citations": [],
            "grounding_score": 0.0,
            "is_strictly_grounded": False,
            "claims_checked": [],
        }

    source_text = raw_text.strip() if isinstance(raw_text, str) else ""
    source_key = _citation_key(source_text)
    citations: List[Dict[str, str]] = []
    seen = set()

    for submission in nonempty_submissions:
        references = [
            ("STATUTE", reference, "EXTRAPOLATED_STATUTE")
            for reference in _STATUTE_CITATION_RE.findall(submission)
        ]
        references.extend(
            ("CASE", reference, "UNSUPPORTED_CASE_CITATION")
            for reference in _CASE_CITATION_RE.findall(submission)
        )
        references.extend(
            ("MALFORMED", match.group(0), "MALFORMED_CITATION")
            for match in _MALFORMED_CITATION_RE.finditer(submission)
        )

        for citation_type, reference, unsupported_status in references:
            key = (citation_type, _citation_key(reference))
            if key in seen:
                continue
            seen.add(key)

            if citation_type == "MALFORMED":
                status = unsupported_status
            elif not source_text:
                status = "NOT_VERIFIABLE_NO_SOURCE"
            elif key[1] in source_key:
                status = "VERIFIED_IN_RECORD"
            else:
                status = unsupported_status
            citations.append({
                "reference": reference.strip(),
                "type": citation_type,
                "status": status,
            })

    if not citations:
        return {
            "verified": False,
            "status": "NO_CITATIONS_FOUND",
            "reason": "No legal citations were found in the available argument text.",
            "citations": [],
            "grounding_score": 0.0,
            "is_strictly_grounded": False,
            "claims_checked": [],
        }

    verified_count = sum(citation["status"] == "VERIFIED_IN_RECORD" for citation in citations)
    grounding_score = round((verified_count / len(citations)) * 100.0, 1)
    if not source_text and all(c["status"] != "MALFORMED_CITATION" for c in citations):
        status = "NO_GROUNDING_TEXT"
    elif verified_count == len(citations):
        status = "VERIFIED"
    else:
        status = "UNSUPPORTED_CITATIONS"

    return {
        "verified": status == "VERIFIED",
        "status": status,
        "reason": None if status == "VERIFIED" else "One or more citations could not be verified against the available record.",
        "citations": citations,
        "grounding_score": grounding_score,
        "is_strictly_grounded": status == "VERIFIED" and grounding_score >= 80.0,
        "claims_checked": [
            {"reference": citation["reference"].title(), "status": citation["status"]}
            for citation in citations
        ],
    }


def generate_dispute_chips(raw_text: str, case_title: str, suggested_dispute: str) -> List[str]:
    """
    Generates 3 concise, clickable dispute propositions from the judgment text.
    Deterministic — no LLM calls, pure regex + heuristic extraction.
    """
    chips = []
    lower = raw_text.lower()

    # Pattern 1: Explicit issue/question statements
    issues = re.findall(
        r"(?:(?:issue|question|point)\s+(?:no\.?\s*\d*\s*)?:?\s*)([A-Z][^.?!]{20,160}[.?])",
        raw_text, re.IGNORECASE
    )
    for issue in issues[:2]:
        clean = re.sub(r"\s+", " ", issue).strip().rstrip(".")
        if len(clean) > 25:
            chips.append(f"Whether {clean}" if not clean.lower().startswith("whether") else clean)

    # Pattern 2: "Held that" statements → extract the proposition reversed
    helds = re.findall(r"[Hh]eld[:\s]+([A-Z][^.]{20,140}\.)", raw_text)
    for held in helds[:1]:
        clean = re.sub(r"\s+", " ", held).strip()
        if len(clean) > 25 and clean not in " ".join(chips):
            chips.append(f"Whether the judgment correctly held that {clean[:100].rstrip('.')}")

    # Pattern 3: Section-based proposition
    sections = re.findall(
        r"((?:Section|Order\s+\d+\s+Rule\s+\d+|Article)\s+\d+[A-Za-z]?(?:\s+of\s+[A-Za-z\s]+(?:Act|Code|Procedure))?)",
        raw_text, re.IGNORECASE
    )
    unique_secs = list(dict.fromkeys(s.strip() for s in sections))[:2]
    if unique_secs and len(chips) < 3:
        sec_str = " read with ".join(unique_secs)
        chips.append(f"Whether liability under {sec_str} is established on the facts of {case_title.split(' Versus')[0].strip() or 'this case'}")

    # Fallback: use suggested_dispute as first chip
    if not chips and suggested_dispute:
        chips.append(suggested_dispute[:200])

    # Deduplicate and limit to 3
    seen = set()
    unique_chips = []
    for c in chips:
        key = c[:40].lower()
        if key not in seen and len(c) > 20:
            seen.add(key)
            unique_chips.append(c[:200])
    return unique_chips[:3]


def preview_judgment_pdf(pdf_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Fast lightweight preview — extracts only metadata (no full chunking).
    Returns in <20ms. Used by /moot-court/pdf-preview endpoint.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_count = len(doc)

    first_page_text = ""
    raw_sample = ""
    for page_idx, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if page_idx == 1:
            first_page_text = text
        raw_sample += text + "\n\n"
        if page_idx >= 3:  # Only scan first 3 pages for speed
            break

    # Court detection
    court = "High Court / Supreme Court"
    court_match = re.search(
        r"(IN THE HIGH COURT OF [^\n]+|SUPREME COURT OF INDIA|[A-Z\s]+DISTRICT COURT)",
        first_page_text, re.IGNORECASE
    )
    if court_match:
        court = court_match.group(1).strip()

    # Case title detection
    case_title = filename.replace(".pdf", "").replace("_", " ").title()
    title_match = re.search(
        r"([A-Z][a-zA-Z\s\.]{2,40}\s+(?:Versus|Vs\.?|V/S)\s+[A-Z][a-zA-Z\s\.]{2,40})",
        first_page_text, re.IGNORECASE
    )
    if title_match:
        case_title = title_match.group(1).strip()

    # Suggested dispute
    suggested_dispute = ""
    issue_match = re.search(
        r"(?:ISSUE|QUESTION OF LAW|POINTS FOR DETERMINATION|HELD)[:\s]+([^\n\.]+(?:\.[^\n\.]+){1,3})",
        raw_sample, re.IGNORECASE
    )
    if issue_match:
        suggested_dispute = issue_match.group(1).strip()
    elif len(raw_sample) > 100:
        sections = re.findall(
            r"(?:Section|Order\s+\d+\s+Rule\s+\d+|Article)\s+\w+(?:\s+of\s+[A-Za-z\s]+)?",
            raw_sample, re.IGNORECASE
        )
        top_sec = ", ".join(list(dict.fromkeys(sections))[:2])
        if top_sec:
            suggested_dispute = f"Adjudication in {case_title} concerning {top_sec} and evidentiary proof of liability."
        else:
            suggested_dispute = f"Legal dispute arising out of {case_title} regarding evidentiary proof and maintainability."

    dispute_chips = generate_dispute_chips(raw_sample, case_title, suggested_dispute)

    return {
        "filename": filename,
        "page_count": page_count,
        "case_title": case_title,
        "court": court,
        "suggested_dispute": suggested_dispute,
        "dispute_chips": dispute_chips,
    }
