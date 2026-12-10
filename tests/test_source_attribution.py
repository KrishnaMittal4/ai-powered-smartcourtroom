from source_attribution import attribute_image_source


def test_c2pa_verified_overrides_ml_and_records_conflict():
    res = attribute_image_source(
        metadata={},
        c2pa_result={"provenance_status": "VERIFIED", "generator_family": "OPENAI"},
        ml_prediction={"executed": True, "generator_family": "SDXL"},
    )
    assert res["attribution_level"] == "VERIFIED"
    assert res["generator_family"] == "OPENAI"
    assert len(res["conflicting_evidence"]) == 1


def test_metadata_spoofing_never_becomes_verified_and_separates_editor():
    res = attribute_image_source(
        metadata={"Software": "OpenAI DALL-E; Adobe Photoshop 25.0"},
        c2pa_result={"provenance_status": "NOT_PRESENT"},
    )
    assert res["attribution_level"] == "METADATA_BASED"
    assert res["generator_family"] == "OPENAI"
    assert res["editing_software"] == "Adobe Photoshop"


def test_unknown_when_insufficient_evidence():
    res = attribute_image_source(
        metadata={},
        c2pa_result={"provenance_status": "NOT_PRESENT"},
    )
    assert res["attribution_level"] == "UNKNOWN"
    assert res["generator_family"] == "UNKNOWN"
    assert res["ml_evidence"]["status"] == "NOT_CONFIGURED"


def test_open_set_abstention_and_not_configured():
    from pathlib import Path
    from generator_attribution_detector import GeneratorAttributionDetector, apply_open_set_abstention

    # Ambiguous/close scores -> UNKNOWN
    abstain = apply_open_set_abstention({"OPENAI": 0.31, "SDXL": 0.29, "FLUX": 0.25})
    assert abstain["top_prediction"] == "UNKNOWN"
    assert abstain["unknown"] is True

    # Clear margin & confidence -> SDXL
    clear = apply_open_set_abstention({"SDXL": 0.85, "OPENAI": 0.10, "FLUX": 0.05})
    assert clear["top_prediction"] == "SDXL"
    assert clear["unknown"] is False

    # Unconfigured detector -> NOT_CONFIGURED
    det = GeneratorAttributionDetector.get_instance().analyze(Path("nonexistent.png"))
    assert det["executed"] is False
    assert det["status"] == "NOT_CONFIGURED"
    assert det["top_prediction"] == "UNKNOWN"
