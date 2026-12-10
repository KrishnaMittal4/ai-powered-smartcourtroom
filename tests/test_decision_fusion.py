from evidence_trust import compute_detector_agreement, evaluate_synthetic_content_policy


def test_pretrained_primary_decision_matrix():
    # CASE A: ONNX LOW + Spectral LOW -> NO_SIGNIFICANT_SIGNAL + HIGH reliability
    a = evaluate_synthetic_content_policy("LOW", "LOW", "HIGH_AGREEMENT", "HIGH", pretrained_executed=True)
    assert a["synthetic_content_assessment"] == "NO_SIGNIFICANT_SIGNAL"
    assert a["recommended_overall_status"] == "NO_SIGNIFICANT_INDICATORS"
    assert a["synthetic_assessment_reliability"] == "HIGH"

    # CASE B: ONNX ELEVATED + Spectral LOW -> ELEVATED_SYNTHETIC_SIGNAL + REVIEW_SUGGESTED + MODERATE reliability
    ag_b = compute_detector_agreement("LOW", "ELEVATED")
    assert ag_b["status"] == "DISAGREEMENT"
    b = evaluate_synthetic_content_policy("LOW", "ELEVATED", ag_b["status"], "HIGH", pretrained_executed=True)
    assert b["synthetic_content_assessment"] == "ELEVATED_SYNTHETIC_SIGNAL"
    assert b["recommended_overall_status"] == "REVIEW_SUGGESTED"
    assert b["synthetic_assessment_reliability"] == "MODERATE"

    # CASE C: ONNX ELEVATED + Spectral ELEVATED -> ELEVATED_SYNTHETIC_SIGNAL + HIGH reliability
    c = evaluate_synthetic_content_policy("ELEVATED", "ELEVATED", "HIGH_AGREEMENT", "HIGH", pretrained_executed=True)
    assert c["synthetic_content_assessment"] == "ELEVATED_SYNTHETIC_SIGNAL"
    assert c["recommended_overall_status"] == "REVIEW_SUGGESTED"
    assert c["synthetic_assessment_reliability"] == "HIGH"

    # CASE D: ONNX unavailable (Standard Mode) -> LIMITED_FORENSIC_SCREENING + INCONCLUSIVE
    d = evaluate_synthetic_content_policy("ELEVATED", "INCONCLUSIVE", "INSUFFICIENT_SIGNALS", "HIGH", pretrained_executed=False)
    assert d["synthetic_content_assessment"] == "LIMITED_FORENSIC_SCREENING"
    assert d["recommended_overall_status"] == "INCONCLUSIVE"
    assert d["synthetic_assessment_reliability"] == "LOW"

    # CASE E: ONNX ELEVATED + Verified C2PA conflict -> ELEVATED_SYNTHETIC_SIGNAL + LOW reliability
    e = evaluate_synthetic_content_policy("LOW", "ELEVATED", "DISAGREEMENT", "HIGH", pretrained_executed=True, c2pa_verified=True)
    assert e["synthetic_content_assessment"] == "ELEVATED_SYNTHETIC_SIGNAL"
    assert e["synthetic_assessment_reliability"] == "LOW"
