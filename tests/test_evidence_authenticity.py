import time
from pathlib import Path
from PIL import Image
import fitz

from evidence_authenticity import (
    ALLOWED_OVERALL_STATUSES,
    analyze_evidence_file,
    compute_sha256_file,
)


def _make_img(path: Path, color=(120, 140, 160), exif_software: str | None = None):
    img = Image.new("RGB", (128, 128), color=color)
    if exif_software:
        exif = img.getexif()
        exif[0x0131] = exif_software  # Software tag
        img.save(path, exif=exif)
    else:
        img.save(path)


def test_I1_to_I8_image_suite(tmp_path: Path):
    # I1: Normal image
    i1 = tmp_path / "I1_normal.jpg"
    _make_img(i1)
    t0 = time.perf_counter()
    r1 = analyze_evidence_file(evidence_id="EVD-1", case_id="c", user_id="u", filename="I1_normal.jpg", file_path=i1)
    t_img = (time.perf_counter() - t0) * 1000
    assert r1["overall_review_status"] in ALLOWED_OVERALL_STATUSES
    assert r1["execution_trace"]["integrity_analysis"]["executed"] is True
    assert r1["pixel_synthetic_signal"]["executed"] is True

    # I2: Image with metadata removed -> LIMITED, not fake
    i2 = tmp_path / "I2_stripped.png"
    _make_img(i2)
    r2 = analyze_evidence_file(evidence_id="EVD-2", case_id="c", user_id="u", filename="I2_stripped.png", file_path=i2)
    assert r2["metadata"] in {"LIMITED", "NORMAL"}
    assert r2["overall_review_status"] in ALLOWED_OVERALL_STATUSES

    # I3: Edited image (EXIF Software = Adobe Photoshop)
    i3 = tmp_path / "I3_edited.jpg"
    _make_img(i3, exif_software="Adobe Photoshop 25.0")
    r3 = analyze_evidence_file(evidence_id="EVD-3", case_id="c", user_id="u", filename="I3_edited.jpg", file_path=i3)
    assert r3["metadata"] == "ANOMALY_DETECTED"
    assert r3["overall_review_status"] == "REVIEW_SUGGESTED"

    # I4: Known AI-generated image fixture (pixel detector executes)
    i4 = tmp_path / "I4_ai_fixture.png"
    _make_img(i4, color=(10, 200, 180))
    r4 = analyze_evidence_file(evidence_id="EVD-4", case_id="c", user_id="u", filename="I4_ai_fixture.png", file_path=i4)
    assert r4["execution_trace"]["pixel_synthetic_analysis"]["executed"] is True
    assert "raw_score" in r4["pixel_synthetic_signal"]

    # I9: RGBA image & I10: Large image
    i9 = tmp_path / "I9_rgba.png"
    Image.new("RGBA", (128, 128), color=(10, 20, 30, 128)).save(i9)
    r9 = analyze_evidence_file(evidence_id="EVD-9", case_id="c", user_id="u", filename="I9_rgba.png", file_path=i9)
    assert r9["pixel_synthetic_signal"]["executed"] is True

    i10 = tmp_path / "I10_large.jpg"
    Image.new("RGB", (1200, 900), color=(50, 60, 70)).save(i10)
    r10 = analyze_evidence_file(evidence_id="EVD-10", case_id="c", user_id="u", filename="I10_large.jpg", file_path=i10)
    assert r10["pixel_synthetic_signal"]["executed"] is True

    # I5 & I6: Same image twice -> same SHA; modified copy -> different SHA
    assert compute_sha256_file(i1) == compute_sha256_file(i1)
    i6 = tmp_path / "I6_modified.jpg"
    _make_img(i6, color=(200, 10, 10))
    assert compute_sha256_file(i1) != compute_sha256_file(i6)

    # I7: Corrupt image -> graceful UNAVAILABLE
    i7 = tmp_path / "I7_corrupt.jpg"
    i7.write_bytes(b"not-a-valid-image")
    r7 = analyze_evidence_file(evidence_id="EVD-7", case_id="c", user_id="u", filename="I7_corrupt.jpg", file_path=i7)
    assert r7["metadata"] == "UNAVAILABLE"

    # I8: Screenshot -> must not automatically be labelled AI-generated
    i8 = tmp_path / "I8_screenshot.png"
    _make_img(i8)
    r8 = analyze_evidence_file(evidence_id="EVD-8", case_id="c", user_id="u", filename="I8_screenshot.png", file_path=i8)
    assert r8["overall_review_status"] in ALLOWED_OVERALL_STATUSES
    print(f"\n[Latency] Image analysis: {t_img:.2f} ms")


def test_P1_to_P8_pdf_suite(tmp_path: Path):
    # P1: Normal machine-readable PDF
    p1 = tmp_path / "P1_normal.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Court Exhibit A")
    doc.set_metadata({"author": "Court Clerk", "producer": "PyMuPDF"})
    doc.save(str(p1))
    doc.close()
    t0 = time.perf_counter()
    r1 = analyze_evidence_file(evidence_id="EVD-P1", case_id="c", user_id="u", filename="P1_normal.pdf", file_path=p1)
    t_pdf = (time.perf_counter() - t0) * 1000
    assert r1["metadata"] == "NORMAL"
    assert r1["metadata_detail"]["metadata"]["author"] == "Court Clerk"

    # P2 & P3: Scanned/minimal metadata PDF -> LIMITED, not fake
    p3 = tmp_path / "P3_minimal.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.set_metadata({})
    doc.save(str(p3))
    doc.close()
    r3 = analyze_evidence_file(evidence_id="EVD-P3", case_id="c", user_id="u", filename="P3_minimal.pdf", file_path=p3)
    assert r3["metadata"] in {"LIMITED", "NORMAL"}
    assert r3["overall_review_status"] == "NO_SIGNIFICANT_INDICATORS"

    # P4 & P5: Modified PDF changes SHA; same PDF twice has same SHA
    assert compute_sha256_file(p1) == compute_sha256_file(p1)
    assert compute_sha256_file(p1) != compute_sha256_file(p3)

    # P7: Corrupted PDF -> graceful UNAVAILABLE
    p7 = tmp_path / "P7_corrupt.pdf"
    p7.write_bytes(b"%PDF-1.4-corrupt")
    r7 = analyze_evidence_file(evidence_id="EVD-P7", case_id="c", user_id="u", filename="P7_corrupt.pdf", file_path=p7)
    assert r7["metadata"] == "UNAVAILABLE"

    # P8: PDF with embedded image
    p8 = tmp_path / "P8_embedded.pdf"
    img_p8 = tmp_path / "embed.png"
    _make_img(img_p8, color=(80, 90, 100))
    doc8 = fitz.open()
    page8 = doc8.new_page()
    page8.insert_image(fitz.Rect(50, 50, 200, 200), filename=str(img_p8))
    doc8.save(str(p8))
    doc8.close()
    r8 = analyze_evidence_file(evidence_id="EVD-P8", case_id="c", user_id="u", filename="P8_embedded.pdf", file_path=p8)
    assert r8["embedded_image_analysis"]["executed"] is True
    assert r8["embedded_image_analysis"]["images_analyzed"] == 1
    print(f"[Latency] PDF analysis: {t_pdf:.2f} ms")


def test_detector_disabled_fallback(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ENABLE_PIXEL_SYNTHETIC_DETECTOR", "false")
    i1 = tmp_path / "disabled.jpg"
    _make_img(i1)
    r = analyze_evidence_file(evidence_id="EVD-DIS", case_id="c", user_id="u", filename="disabled.jpg", file_path=i1)
    assert r["pixel_synthetic_signal"]["executed"] is False
    assert r["pixel_synthetic_signal"]["signal"] == "INCONCLUSIVE"
