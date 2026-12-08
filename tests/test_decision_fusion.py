from evidence_trust import compute_detector_agreement, evaluate_synthetic_content_policy


def test_decision_matrix_cases_A_to_H():
    # CASE A: Spectral LOW + Pretrained LOW -> NO_SIGNIFICANT_SIGNAL
    a = evaluate_synthetic_content_policy("LOW", "LOW", "HIGH_AGREEMENT", "HIGH")
    assert a["synthetic_content_assessment"] == "NO_SIGNIFICANT_SIGNAL"
    assert a["recommended_overall_status"] == "NO_SIGNIFICANT_INDICATORS"

    # CASE B: Spectral MODERATE + Pretrained ELEVATED -> REVIEW_SUGGESTED
    b = evaluate_synthetic_content_policy("MODERATE", "ELEVATED", "PARTIAL_AGREEMENT", "HIGH")
    assert b["synthetic_content_assessment"] == "ELEVATED_SYNTHETIC_SIGNAL"
    assert b["recommended_overall_status"] == "REVIEW_SUGGESTED"

    # CASE C: Spectral ELEVATED + Pretrained ELEVATED -> ELEVATED_SYNTHETIC_SIGNAL
    c = evaluate_synthetic_content_policy("ELEVATED", "ELEVATED", "HIGH_AGREEMENT", "HIGH")
    assert c["synthetic_content_assessment"] == "ELEVATED_SYNTHETIC_SIGNAL"
    assert c["recommended_overall_status"] == "REVIEW_SUGGESTED"

    # CASE D (REGRESSION): Spectral LOW + Pretrained ELEVATED + DISAGREEMENT -> NEVER NO_SIGNIFICANT_INDICATORS
    ag_d = compute_detector_agreement("LOW", "ELEVATED")
    assert ag_d["status"] == "DISAGREEMENT"
    d = evaluate_synthetic_content_policy("LOW", "ELEVATED", ag_d["status"], "HIGH")
    assert d["synthetic_content_assessment"] == "CONFLICTING_DETECTOR_SIGNALS"
    assert d["recommended_overall_status"] != "NO_SIGNIFICANT_INDICATORS"
    assert d["recommended_overall_status"] == "INCONCLUSIVE"

    # CASE E: Spectral ELEVATED + Pretrained LOW -> DISAGREEMENT / INCONCLUSIVE
    e = evaluate_synthetic_content_policy("ELEVATED", "LOW", "DISAGREEMENT", "HIGH")
    assert e["synthetic_content_assessment"] == "CONFLICTING_DETECTOR_SIGNALS"
    assert e["recommended_overall_status"] == "INCONCLUSIVE"

    # CASE F: Spectral unavailable + Pretrained ELEVATED -> REVIEW_SUGGESTED
    f = evaluate_synthetic_content_policy("INCONCLUSIVE", "ELEVATED", "INSUFFICIENT_SIGNALS", "HIGH")
    assert f["recommended_overall_status"] == "REVIEW_SUGGESTED"

    # CASE G: Spectral LOW + Pretrained unavailable -> NO_SIGNIFICANT_INDICATORS
    g = evaluate_synthetic_content_policy("LOW", "INCONCLUSIVE", "INSUFFICIENT_SIGNALS", "HIGH")
    assert g["synthetic_content_assessment"] == "NO_SIGNIFICANT_SIGNAL"

    # CASE H: Both unavailable -> INCONCLUSIVE
    h = evaluate_synthetic_content_policy("INCONCLUSIVE", "INCONCLUSIVE", "INSUFFICIENT_SIGNALS", "INCONCLUSIVE")
    assert h["recommended_overall_status"] == "INCONCLUSIVE"
