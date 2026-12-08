import uuid
from pathlib import Path
from PIL import Image

from evidence_authenticity import analyze_evidence_file
from evidence_authenticity_store import save_analysis
from evidence_trust import PrecedentTreatmentAnalyzer, evaluate_evidence_corroboration
from trust_pipeline import (
    build_moot_court_trust_context,
    enrich_retrieval_passages_with_trust,
    format_trust_context_for_llm,
    get_case_trust_index,
)


def test_authority_trust_precedent_treatment():
    pta = PrecedentTreatmentAnalyzer()
    assert pta.classify([]) == "UNKNOWN"
    assert pta.classify(["The facts are somewhat similar to the earlier case."]) == "UNKNOWN"
    assert pta.classify(["The bench distinguished the earlier ruling on facts."]) == "DISTINGUISHED"
    assert pta.classify(["The Constitution Bench expressly overruled that view."]) == "OVERRULED"
    assert pta.classify(["Referred to in passing without comment."]) == "UNKNOWN"


def test_end_to_end_trust_pipeline(tmp_path: Path):
    trace_id = f"trace_{uuid.uuid4().hex[:8]}"
    user_id = "e2e_user_1"
    case_id = f"e2e_case_{trace_id}"

    # 1. Upload & analyze Evidence A (synthetic-risk image)
    img_a = tmp_path / "Exhibit_A.png"
    Image.new("RGB", (128, 128), color=(100, 120, 140)).save(img_a)
    res_a = analyze_evidence_file(
        evidence_id="EVD-E2E-001",
        case_id=case_id,
        user_id=user_id,
        filename="Exhibit_A.png",
        file_path=img_a,
    )
    save_analysis(user_id, case_id, res_a)

    # 2. Verify persistence
    idx = get_case_trust_index(user_id, case_id)
    assert "EVD-E2E-001" in idx
    assert idx["EVD-E2E-001"]["overall_review_status"] in {"REVIEW_SUGGESTED", "HIGH_PRIORITY_REVIEW", "NO_SIGNIFICANT_INDICATORS", "INCONCLUSIVE"}

    # 3. Corroboration (Evidence B supports, Evidence C conflicts)
    corr = evaluate_evidence_corroboration([
        {"document_name": "Exhibit_B.pdf", "sha256": "hash_b", "relationship": "CORROBORATES"},
        {"document_name": "Exhibit_C.pdf", "sha256": "hash_c", "relationship": "CONTRADICTS"},
    ])
    assert len(corr["corroborating_sources"]) == 1
    assert len(corr["contradicting_sources"]) == 1

    # 4. Trust-aware retrieval (preserves relevance score, attaches evidence_trust)
    passages = [
        {"document_id": "EVD-E2E-001", "source_file": "Exhibit_A.png", "score": 0.91, "text": "Scene at 10 PM."},
        {"document_id": "OLD-DOC", "source_file": "Old_Doc.pdf", "score": 0.85, "text": "Legacy record."},
    ]
    enriched = enrich_retrieval_passages_with_trust(passages, user_id, case_id)
    assert enriched[0]["score"] == 0.91
    assert enriched[0]["evidence_trust"]["evidence_id"] == "EVD-E2E-001"
    assert enriched[1]["evidence_trust"]["overall_review_status"] == "NOT_ANALYZED"

    # 5. Trust-aware LLM context
    ctx = format_trust_context_for_llm(enriched)
    if enriched[0]["evidence_trust"]["overall_review_status"] in {"REVIEW_SUGGESTED", "HIGH_PRIORITY_REVIEW"}:
        assert "EVIDENCE TRUST CONTEXT" in ctx

    # 6. Moot Court exhibit trust context
    moot_ctx = build_moot_court_trust_context(user_id, case_id)
    assert len(moot_ctx) == 1
    assert moot_ctx[0]["evidence_id"] == "EVD-E2E-001"
