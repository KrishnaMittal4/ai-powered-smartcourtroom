from pathlib import Path
from PIL import Image

from evidence_trust import (
    EvidenceTrustProfile,
    PrecedentTreatmentAnalyzer,
    compute_detection_stability,
    compute_regional_synthetic_map,
    evaluate_evidence_corroboration,
    resolve_uncertainty_first,
)
from evidence_authenticity_store import save_review


def test_evidence_trust_profile_and_uncertainty_first():
    prof = EvidenceTrustProfile(
        integrity_status="VERIFIED",
        spectral_synthetic_signal="ELEVATED",
        pretrained_ml_signal="LOW",
        detection_stability="LOW",
    )
    res = resolve_uncertainty_first(
        prof.spectral_synthetic_signal,
        prof.pretrained_ml_signal,
        prof.detection_stability,
    )
    assert res["disagreement"] is True
    assert res["recommended_status"] == "INCONCLUSIVE"


def test_detection_stability_and_regional_map(tmp_path: Path):
    img_path = tmp_path / "sample.png"
    Image.new("RGB", (180, 180), color=(90, 110, 130)).save(img_path)
    stab = compute_detection_stability(img_path)
    assert stab["executed"] is True
    assert stab["stability"] in {"HIGH", "MODERATE", "LOW"}
    assert set(stab["variants"].keys()) == {"ORIGINAL", "JPEG_RECOMPRESSED", "RESIZED", "CROP_85"}

    reg = compute_regional_synthetic_map(img_path)
    assert reg["executed"] is True
    assert reg["title"] == "Regional Synthetic-Signal Map"
    assert len(reg["tiles"]) == 9


def test_corroboration_deduplication():
    sources = [
        {"document_name": "Postal_Receipt.pdf", "sha256": "aaa111", "relationship": "CORROBORATES"},
        {"document_name": "Postal_Receipt_Copy.pdf", "sha256": "aaa111", "relationship": "CORROBORATES"},
        {"document_name": "Tracking_Record.pdf", "sha256": "bbb222", "relationship": "SUPPORTS"},
    ]
    res = evaluate_evidence_corroboration(sources)
    assert res["corroboration_status"] == "STRONG"
    assert len(res["corroborating_sources"]) == 2
    assert len(res["source_independence_notes"]) == 1


def test_precedent_treatment_analyzer():
    pta = PrecedentTreatmentAnalyzer()
    assert pta.classify(["The later bench followed this ratio."]) == "FOLLOWED"
    assert pta.classify(["Explicitly overruled in 2020."]) == "OVERRULED"
    assert pta.classify([]) == "UNKNOWN"


def test_human_correction_dataset_logging():
    rev = save_review(
        user_id="u_trust",
        case_id="c_trust",
        evidence_id="EVD-1",
        analysis_id="an_1",
        action="DISMISS_CONCERN",
        note="Externally verified original camera image",
        ai_assessment="ELEVATED",
    )
    assert rev["action"] == "DISMISS_CONCERN"
