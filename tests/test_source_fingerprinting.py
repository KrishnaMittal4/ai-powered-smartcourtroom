from pathlib import Path
from PIL import Image, PngImagePlugin

from source_attribution import build_source_fingerprint_profile


def test_comfyui_workflow_plus_photoshop_editor(tmp_path: Path):
    p = tmp_path / "comfy.png"
    meta = PngImagePlugin.PngInfo()
    meta.add_text("workflow", "ComfyUI node graph")
    Image.new("RGB", (128, 128), color=(80, 90, 100)).save(p, pnginfo=meta)

    res = build_source_fingerprint_profile(
        file_path=p,
        metadata={"Software": "ComfyUI; Adobe Photoshop 25.0"},
        c2pa_result={"provenance_status": "NOT_PRESENT"},
        synthetic_signal="ELEVATED",
        camera_origin_support="LIMITED",
    )
    assert res["workflow_tool"] == "ComfyUI"
    assert res["editing_software"] == "Adobe Photoshop"
    assert res["possible_generator_family"] == "SDXL"
    assert res["attribution_level"] == "POSSIBLE_FAMILY"
    assert res["source_consistency"] == "HIGH"


def test_metadata_spoofing_conflicts_with_camera_origin(tmp_path: Path):
    p = tmp_path / "spoof.jpg"
    Image.new("RGB", (128, 128), color=(120, 130, 140)).save(p)

    res = build_source_fingerprint_profile(
        file_path=p,
        metadata={"Software": "OpenAI"},
        c2pa_result={"provenance_status": "NOT_PRESENT"},
        synthetic_signal="LOW",
        camera_origin_support="STRONG",
    )
    assert res["declared_generator"] == "OPENAI"
    assert res["source_consistency"] == "CONFLICTING"
    assert res["attribution_level"] == "UNKNOWN"
    assert len(res["conflicting_signals"]) >= 1


def test_metadata_stripped_returns_unknown(tmp_path: Path):
    p = tmp_path / "stripped.png"
    Image.new("RGB", (128, 128), color=(50, 60, 70)).save(p)

    res = build_source_fingerprint_profile(
        file_path=p,
        metadata={},
        c2pa_result={"provenance_status": "NOT_PRESENT"},
        synthetic_signal="ELEVATED",
        camera_origin_support="LIMITED",
    )
    assert res["attribution_level"] == "UNKNOWN"
    assert res["possible_generator_family"] == "UNKNOWN"
