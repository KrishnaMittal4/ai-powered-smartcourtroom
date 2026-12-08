from pathlib import Path
from PIL import Image

from camera_forensics import analyze_camera_origin
from evidence_authenticity import analyze_evidence_file
from forensic_router import run_adaptive_forensic_router, run_multi_crop_analysis, run_multi_scale_analysis


def test_camera_forensics(tmp_path: Path):
    p = tmp_path / "cam.jpg"
    Image.new("RGB", (128, 128), color=(90, 120, 150)).save(p)
    res = analyze_camera_origin(p, {"Make": "Canon", "Model": "EOS"})
    assert res["executed"] is True
    assert res["exif_camera_info"]["status"] == "PRESENT"
    assert res["overall_camera_origin_support"] in {"STRONG", "MODERATE", "LIMITED"}


def test_multi_crop_and_multi_scale_and_router(tmp_path: Path):
    p = tmp_path / "img.png"
    Image.new("RGB", (256, 256), color=(100, 110, 120)).save(p)

    early = run_adaptive_forensic_router(p, "LOW", "LOW", "HIGH_AGREEMENT")
    assert early["early_stopped"] is True
    assert early["stages_executed"] == ["GLOBAL"]

    esc = run_adaptive_forensic_router(p, "LOW", "ELEVATED", "DISAGREEMENT")
    assert esc["early_stopped"] is False
    assert esc["stages_executed"] == ["GLOBAL", "MULTI_CROP", "MULTI_SCALE"]
    assert esc["multi_crop_analysis"]["executed"] is True
    assert len(esc["multi_crop_analysis"]["crops"]) == 6
    assert esc["multi_scale_analysis"]["executed"] is True
    assert len(esc["multi_scale_analysis"]["scales"]) == 3


def test_analyze_evidence_file_includes_new_signals(tmp_path: Path):
    p = tmp_path / "sample.png"
    Image.new("RGB", (128, 128), color=(80, 90, 100)).save(p)
    res = analyze_evidence_file(evidence_id="EVD-MS-1", case_id="c1", user_id="u1", filename="sample.png", file_path=p)
    assert res["camera_origin_analysis"]["executed"] is True
    assert "adaptive_router_stages" in res
