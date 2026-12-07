import json
from pathlib import Path
from PIL import Image
import fitz

from evidence_authenticity import (
    ALLOWED_OVERALL_STATUSES,
    ANALYSIS_VERSION,
    analyze_evidence_file,
    analyze_provenance,
    analyze_synthetic_signal,
    compute_sha256_bytes,
    compute_sha256_file,
    make_evidence_id,
    route_content_type,
    verify_integrity,
)
from evidence_authenticity_store import (
    get_cached_analysis,
    get_latest_analysis,
    list_reviews,
    save_analysis,
    save_review,
)


def test_evidence_id_and_sha256_stability(tmp_path: Path):
    p = tmp_path / "sample.txt"
    p.write_bytes(b"hello smartcourtroom")
    assert make_evidence_id("case_1", 1) == "EVD-CASE_1-001"
    h1 = compute_sha256_file(p)
    h2 = compute_sha256_bytes(b"hello smartcourtroom")
    assert h1 == h2
    assert verify_integrity(h1, h2)["status"] == "VERIFIED"
    assert verify_integrity(h1, "0" * 64)["status"] == "MISMATCH"


def test_content_type_router():
    assert route_content_type("photo.jpg") == "IMAGE"
    assert route_content_type("brief.pdf") == "PDF"
    assert route_content_type("notes.txt") == "TEXT"
    assert route_content_type("call.mp3") == "AUDIO"
    assert route_content_type("clip.mp4") == "VIDEO"


def test_image_and_pdf_metadata_and_no_definitive_labels(tmp_path: Path):
    img_path = tmp_path / "photo.png"
    Image.new("RGB", (64, 64), color=(255, 0, 0)).save(img_path)
    res_img = analyze_evidence_file(
        evidence_id="EVD-C1-001",
        case_id="c1",
        user_id="u1",
        filename="photo.png",
        file_path=img_path,
    )
    assert res_img["overall_review_status"] in ALLOWED_OVERALL_STATUSES
    assert res_img["provenance"] == "NOT_PRESENT"
    assert "fake" not in json.dumps(res_img).lower().replace("does not indicate that evidence is fake", "")

    pdf_path = tmp_path / "doc.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Sample court exhibit")
    doc.save(str(pdf_path))
    doc.close()
    res_pdf = analyze_evidence_file(
        evidence_id="EVD-C1-002",
        case_id="c1",
        user_id="u1",
        filename="doc.pdf",
        file_path=pdf_path,
    )
    assert res_pdf["overall_review_status"] in ALLOWED_OVERALL_STATUSES
    assert res_pdf["metadata_detail"]["metadata"]["page_count"] == 1


def test_optional_detector_disabled(monkeypatch):
    monkeypatch.setenv("ENABLE_SYNTHETIC_SIGNAL_DETECTOR", "false")
    sig = analyze_synthetic_signal("IMAGE", {})
    assert sig["level"] == "INCONCLUSIVE"
    assert analyze_provenance("TEXT", {})["provenance_status"] == "UNSUPPORTED"


def test_cache_reuse_and_human_review(tmp_path: Path):
    p = tmp_path / "note.txt"
    p.write_text("witness statement", encoding="utf-8")
    res = analyze_evidence_file(
        evidence_id="EVD-TEST-001",
        case_id="test_case_auth",
        user_id="user_auth_1",
        filename="note.txt",
        file_path=p,
    )
    aid = save_analysis("user_auth_1", "test_case_auth", res)
    cached = get_cached_analysis("user_auth_1", "test_case_auth", "EVD-TEST-001", res["sha256"], ANALYSIS_VERSION)
    assert cached is not None and cached["cached"] is True

    rev = save_review("user_auth_1", "test_case_auth", "EVD-TEST-001", aid, "MARK_REVIEWED", "Verified manually")
    assert rev["action"] == "MARK_REVIEWED"
    revs = list_reviews("user_auth_1", "test_case_auth", "EVD-TEST-001")
    assert len(revs) >= 1
    assert get_latest_analysis("user_auth_1", "test_case_auth", "EVD-TEST-001") is not None
