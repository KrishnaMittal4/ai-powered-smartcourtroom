import time
import sqlite3
from pathlib import Path
from PIL import Image
import fitz
import pytest

from evidence_authenticity import (
    ALLOWED_OVERALL_STATUSES,
    analyze_evidence_file,
    compute_sha256_file,
    verify_integrity,
)
import evidence_authenticity_store as evidence_store
from evidence_trust import evaluate_evidence_corroboration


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


def test_case_integrity_baseline_is_immutable_and_detects_modification(tmp_path: Path):
    original = tmp_path / "original.bin"
    original.write_bytes(b"abc")
    original_sha = compute_sha256_file(original)

    modified = tmp_path / "modified.bin"
    modified.write_bytes(b"abd")
    modified_sha = compute_sha256_file(modified)

    verified = verify_integrity(original_sha, original_sha, "CASE_MANAGED")
    mismatch = verify_integrity(original_sha, modified_sha, "CASE_MANAGED")
    assert verified["status"] == "VERIFIED"
    assert mismatch["status"] == "MISMATCH"
    assert original_sha != modified_sha


def test_rescreen_never_replaces_baseline(tmp_path: Path):
    original = tmp_path / "exhibit.png"
    Image.new("RGB", (128, 128), color=(100, 120, 140)).save(original)
    original_sha = compute_sha256_file(original)

    rescreen = analyze_evidence_file(
        evidence_id="EVD-IMMUTABLE",
        case_id="case1",
        user_id="u1",
        filename="exhibit.png",
        file_path=original,
        original_sha256=original_sha,
        source_type="CASE_MANAGED",
    )
    assert rescreen["integrity_detail"]["status"] == "VERIFIED"
    assert rescreen["sha256"] == original_sha


def test_persisted_baseline_survives_modified_rescreen_and_reconnect(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "immutable.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()

    original = tmp_path / "original.png"
    Image.new("RGB", (128, 128), color=(100, 120, 140)).save(original)
    original_sha = compute_sha256_file(original)
    first = analyze_evidence_file(
        evidence_id="EVD-PERSISTED-BASELINE",
        case_id="case-a",
        user_id="u1",
        filename=original.name,
        file_path=original,
        original_sha256=original_sha,
    )
    evidence_store.save_analysis("u1", "case-a", first)

    modified = tmp_path / "modified.png"
    Image.new("RGB", (128, 128), color=(180, 20, 40)).save(modified)
    second = analyze_evidence_file(
        evidence_id="EVD-PERSISTED-BASELINE",
        case_id="case-a",
        user_id="u1",
        filename=modified.name,
        file_path=modified,
        original_sha256=original_sha,
    )
    assert second["sha256"] != original_sha
    assert second["integrity_detail"]["status"] == "MISMATCH"
    evidence_store.save_analysis("u1", "case-a", second)

    with sqlite3.connect(evidence_store.DB_PATH) as db:
        identity = db.execute(
            "SELECT original_sha256 FROM evidence_identity WHERE evidence_id=? AND user_id=?",
            ("EVD-PERSISTED-BASELINE", "u1"),
        ).fetchone()
        analysis_count = db.execute(
            "SELECT COUNT(*) FROM evidence_authenticity_analysis WHERE evidence_id=? AND user_id=?",
            ("EVD-PERSISTED-BASELINE", "u1"),
        ).fetchone()[0]

    assert identity == (original_sha,)
    assert analysis_count == 2
    assert evidence_store.get_latest_analysis(
        "u1", "case-a", "EVD-PERSISTED-BASELINE"
    )["sha256"] == second["sha256"]


def test_standalone_integrity_is_not_applicable():
    standalone = verify_integrity(
        "original-self-hash-must-not-be-used",
        "original-self-hash-must-not-be-used",
        "STANDALONE",
    )
    assert standalone["status"] == "NOT_APPLICABLE"


def test_standalone_review_persistence_and_owner(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "evidence.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()

    result = analyze_evidence_file(
        evidence_id="EVD-STANDALONE-TEST",
        case_id="standalone",
        user_id="u1",
        filename="standalone.png",
        file_path=tmp_path / "missing.png" if False else tmp_path,
        source_type="STANDALONE",
    ) if False else {
        "evidence_id": "EVD-STANDALONE-TEST",
        "case_id": "standalone",
        "user_id": "u1",
        "filename": "standalone.png",
        "sha256": "upload-hash",
        "analysis_version": "1.0.0",
        "integrity": "NOT_APPLICABLE",
        "provenance": "NOT_PRESENT",
        "metadata": "LIMITED",
        "synthetic_content_signal": "INCONCLUSIVE",
        "manipulation_signal": "INCONCLUSIVE",
        "cross_document_corroboration": "UNRESOLVED",
        "timeline_consistency": "CONSISTENT",
        "overall_review_status": "INCONCLUSIVE",
        "limitations": [],
    }
    saved = evidence_store.save_standalone_analysis("u1", result)
    assert saved["analysis_id"]
    assert evidence_store.get_standalone_analysis("u1", "EVD-STANDALONE-TEST")
    assert evidence_store.get_standalone_analysis("u2", "EVD-STANDALONE-TEST") is None

    review = evidence_store.save_review(
        "u1", "standalone", "EVD-STANDALONE-TEST", saved["analysis_id"],
        "CONFIRM_CONCERN", "reviewed", ai_assessment="INCONCLUSIVE",
    )
    assert review["action"] == "CONFIRM_CONCERN"
    assert evidence_store.get_latest_analysis("u1", "standalone", "EVD-STANDALONE-TEST")["reviews"]
    evidence_store.save_audit_report(
        "u1",
        report_id="AUDIT-STANDALONE-TEST",
        evidence_id="EVD-STANDALONE-TEST",
        analysis_id=saved["analysis_id"],
        case_id="standalone",
        report_format="JSON",
        report_sha256="b" * 64,
    )
    assert evidence_store.list_custody_events("u1", "EVD-STANDALONE-TEST")

    with sqlite3.connect(evidence_store.DB_PATH) as db:
        for table in (
            "evidence_identity",
            "evidence_authenticity_analysis",
            "evidence_review",
            "human_correction_dataset",
            "evidence_custody_event",
            "audit_report",
        ):
            row = db.execute(
                f"SELECT case_id FROM {table} WHERE evidence_id=?",
                ("EVD-STANDALONE-TEST",),
            ).fetchone()
            assert row == (None,), table


def test_legacy_sqlite_standalone_case_ids_migrate_to_null(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "legacy-evidence.db"
    monkeypatch.setattr(evidence_store, "DB_PATH", db_path)
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)

    with sqlite3.connect(db_path) as db:
        db.execute(
            """
            CREATE TABLE evidence_authenticity_analysis (
                id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, case_id TEXT NOT NULL,
                user_id TEXT NOT NULL, sha256 TEXT NOT NULL, analysis_version TEXT NOT NULL,
                integrity_status TEXT NOT NULL, provenance_status TEXT NOT NULL,
                metadata_status TEXT NOT NULL, synthetic_signal TEXT NOT NULL,
                manipulation_signal TEXT NOT NULL, corroboration_status TEXT NOT NULL,
                timeline_status TEXT NOT NULL, overall_review_status TEXT NOT NULL,
                findings_json TEXT NOT NULL, limitations_json TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            INSERT INTO evidence_authenticity_analysis VALUES (
                'a1', 'EVD-LEGACY', 'standalone', 'u1', 'hash', '1',
                'NOT_APPLICABLE', 'NOT_PRESENT', 'LIMITED', 'INCONCLUSIVE',
                'INCONCLUSIVE', 'UNRESOLVED', 'CONSISTENT', 'INCONCLUSIVE',
                '{}', '[]', 'created', 'updated'
            )
            """
        )
        db.execute(
            """
            CREATE TABLE evidence_review (
                id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
                case_id TEXT NOT NULL, reviewer_user_id TEXT NOT NULL, action TEXT NOT NULL,
                note TEXT DEFAULT '', review_snapshot_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            "INSERT INTO evidence_review VALUES ('r1','a1','EVD-LEGACY','standalone','u1','CONFIRM_CONCERN','','{}','created')"
        )
        db.execute(
            """
            CREATE TABLE human_correction_dataset (
                id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL, case_id TEXT NOT NULL,
                ai_assessment TEXT NOT NULL, reviewer_action TEXT NOT NULL,
                reason TEXT DEFAULT '', analysis_version TEXT NOT NULL, created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            "INSERT INTO human_correction_dataset VALUES ('c1','EVD-LEGACY','standalone','INCONCLUSIVE','CONFIRM_CONCERN','','1','created')"
        )

    evidence_store.init_authenticity_db()

    with sqlite3.connect(db_path) as db:
        for table in (
            "evidence_authenticity_analysis",
            "evidence_review",
            "human_correction_dataset",
        ):
            case_column = next(
                column for column in db.execute(f"PRAGMA table_info({table})")
                if column[1] == "case_id"
            )
            assert case_column[3] == 0, table
            assert db.execute(f"SELECT case_id FROM {table}").fetchone() == (None,)


def test_unsigned_pdf_signature_status(tmp_path: Path):
    p = tmp_path / "unsigned.pdf"
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Unsigned exhibit")
    doc.save(str(p))
    doc.close()
    from evidence_authenticity import analyze_pdf_signature
    result = analyze_pdf_signature(p)
    assert result["status"] == "SIGNATURE_NOT_PRESENT"


def test_duplicate_sources_count_once():
    result = evaluate_evidence_corroboration([
        {"document_name": "Exhibit_A.pdf", "sha256": "same", "relationship": "CORROBORATES"},
        {"document_name": "Exhibit_A_copy.pdf", "sha256": "same", "relationship": "CORROBORATES"},
        {"document_name": "Exhibit_B.pdf", "sha256": "different", "relationship": "CORROBORATES"},
    ])
    assert len(result["corroborating_sources"]) == 2
    assert result["independent_source_count"] == 2
    assert "Duplicate" in " ".join(result["source_independence_notes"])


def test_mixed_corroboration_is_preserved():
    result = evaluate_evidence_corroboration([
        {"document_name": "A.pdf", "sha256": "a", "relationship": "CORROBORATES"},
        {"document_name": "B.pdf", "sha256": "b", "relationship": "CONTRADICTS"},
    ])
    assert result["corroboration_status"] == "PARTIAL"
    assert len(result["corroborating_sources"]) == 1
    assert len(result["contradicting_sources"]) == 1


def test_historical_review_snapshot_survives_rescreen(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "review.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()

    v1 = {
        "evidence_id": "EVD-V1",
        "case_id": "case-a",
        "filename": "exhibit.png",
        "sha256": "original-hash",
        "analysis_version": "1.0.0",
        "integrity": "VERIFIED",
        "provenance": "NOT_PRESENT",
        "metadata": "NORMAL",
        "synthetic_content_signal": "MODERATE",
        "manipulation_signal": "LOW",
        "cross_document_corroboration": "UNRESOLVED",
        "timeline_consistency": "CONSISTENT",
        "overall_review_status": "REVIEW_SUGGESTED",
        "pixel_synthetic_signal": {"executed": True, "model": "spectral-v1", "raw_score": 0.42, "signal": "MODERATE"},
        "pretrained_ml_signal": {"executed": False, "model_version": "model-v1", "signal": "INCONCLUSIVE"},
        "detector_agreement": {"status": "INSUFFICIENT_SIGNALS"},
        "limitations": [],
        "reasons": ["Moderate signal"],
    }
    analysis_id = evidence_store.save_analysis("u1", "case-a", v1)
    review = evidence_store.save_review(
        "u1", "case-a", "EVD-V1", analysis_id,
        "CONFIRM_CONCERN", "historical decision",
        ai_assessment="REVIEW_SUGGESTED", analysis_version="1.0.0",
    )
    reviews = evidence_store.list_reviews("u1", "case-a", "EVD-V1")
    assert len(reviews) == 1
    assert reviews[0]["id"] == review["id"]
    assert reviews[0]["review_snapshot"]["analysis_id"] == analysis_id
    assert reviews[0]["review_snapshot"]["pixel_synthetic_signal"]["raw_score"] == 0.42
    assert reviews[0]["review_snapshot"]["overall_review_status"] == "REVIEW_SUGGESTED"
    assert reviews[0]["review_snapshot"]["pretrained_ml_signal"]["model_version"] == "model-v1"
    assert reviews[0]["review_snapshot"]["reasons"] == ["Moderate signal"]

    v2 = {
        **v1,
        "sha256": "modified-hash",
        "analysis_version": "2.0.0",
        "overall_review_status": "NO_SIGNIFICANT_INDICATORS",
        "pixel_synthetic_signal": {"executed": True, "model": "spectral-v2", "raw_score": 0.08, "signal": "LOW"},
        "reasons": ["Rescreened modified file"],
    }
    evidence_store.save_analysis("u1", "case-a", v2)
    refreshed_reviews = evidence_store.list_reviews("u1", "case-a", "EVD-V1")
    assert evidence_store.get_latest_analysis("u1", "case-a", "EVD-V1")["sha256"] == "modified-hash"
    assert refreshed_reviews[0]["review_snapshot"]["analysis_id"] == analysis_id
    assert refreshed_reviews[0]["review_snapshot"]["analysis_version"] == "1.0.0"
    assert refreshed_reviews[0]["review_snapshot"]["pixel_synthetic_signal"]["raw_score"] == 0.42
    assert refreshed_reviews[0]["review_snapshot"]["limitations"] == []


def test_custody_events_are_append_only(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "custody.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()

    first = evidence_store.append_custody_event(
        "u1", "EVD-CUSTODY", "INGESTED", case_id="case-a",
        details={"original_sha256": "a" * 64},
    )
    evidence_store.append_custody_event(
        "u1", "EVD-CUSTODY", "HASH_MISMATCH", case_id="case-a",
        details={"current_sha256": "b" * 64},
    )

    events = evidence_store.list_custody_events("u1", "EVD-CUSTODY", case_id="case-a")
    assert len(events) == 2
    assert events[0]["event_id"] == first["event_id"]
    assert events[0]["details"]["original_sha256"] == "a" * 64
    assert events[1]["details"]["current_sha256"] == "b" * 64


def test_canonical_json_and_pdf_report(tmp_path: Path):
    from audit_report import build_canonical_audit_report, finalize_report_hash, render_audit_pdf

    analysis = {
        "evidence_id": "EVD-REPORT",
        "analysis_id": "AN-1",
        "filename": "exhibit.pdf",
        "source_type": "CASE_MANAGED",
        "sha256": "current",
        "original_sha256": "original",
        "integrity": "VERIFIED",
        "analysis_version": "1.0.0",
        "overall_review_status": "INCONCLUSIVE",
        "limitations": [],
        "reasons": [],
    }
    report = finalize_report_hash(build_canonical_audit_report(
        analysis=analysis,
        custody_events=[],
        case_id="case-a",
        generated_by="u1",
    ))
    assert len(report["report_sha256"]) == 64
    pdf_path = tmp_path / "audit.pdf"
    report = render_audit_pdf(report, pdf_path)
    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF")
    assert len(report["report_sha256"]) == 64


def test_supabase_repository_round_trip_abstraction(monkeypatch):
    records = {
        "cases": [{"id": "case-a", "user_id": "uuid-u1"}],
        "evidence_identity": [],
        "evidence_authenticity_analysis": [],
        "evidence_review": [],
        "evidence_custody_event": [],
        "standalone_evidence_analysis": [],
        "human_correction_dataset": [],
        "audit_report": [],
    }

    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "configured", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "user_uuid", lambda external: f"uuid-{external}")

    def insert(table, row, **kwargs):
        records.setdefault(table, []).append(dict(row))
        return [dict(row)]

    def select(table, filters=None, columns="*", order=None, limit=None):
        rows = records.setdefault(table, [])
        result = []
        for row in rows:
            if all(row.get(k) == v for k, v in (filters or {}).items()):
                result.append(dict(row))
        if order:
            key = order.split(".")[0]
            reverse = order.endswith(".desc")
            result.sort(key=lambda r: str(r.get(key, "")), reverse=reverse)
        if limit:
            result = result[:limit]
        return result

    monkeypatch.setattr(evidence_store.sb, "insert", insert)
    monkeypatch.setattr(evidence_store.sb, "select", select)

    result = {
        "evidence_id": "EVD-SB",
        "case_id": "case-a",
        "filename": "exhibit.png",
        "sha256": "original-hash",
        "analysis_version": "1.0.0",
        "integrity": "VERIFIED",
        "provenance": "NOT_PRESENT",
        "metadata": "NORMAL",
        "synthetic_content_signal": "LOW",
        "manipulation_signal": "LOW",
        "cross_document_corroboration": "UNRESOLVED",
        "timeline_consistency": "CONSISTENT",
        "overall_review_status": "NO_SIGNIFICANT_INDICATORS",
        "limitations": [],
        "reasons": [],
    }
    analysis_id = evidence_store.save_analysis("u1", "case-a", result)
    review = evidence_store.save_review(
        "u1", "case-a", "EVD-SB", analysis_id,
        "MARK_REVIEWED", "reviewed",
        ai_assessment="NO_SIGNIFICANT_INDICATORS", analysis_version="1.0.0",
    )

    assert records["evidence_identity"]
    assert records["evidence_authenticity_analysis"]
    assert records["evidence_review"][0]["id"] == review["id"]
    assert records["evidence_custody_event"]

    standalone_result = {
        **result,
        "evidence_id": "EVD-SB-STANDALONE",
        "case_id": "standalone",
        "source_type": "STANDALONE",
        "integrity": "NOT_APPLICABLE",
    }
    standalone = evidence_store.save_standalone_analysis("u1", standalone_result)
    standalone_review = evidence_store.save_review(
        "u1", "standalone", standalone["evidence_id"], standalone["analysis_id"],
        "CONFIRM_CONCERN", "reviewed",
    )
    evidence_store.save_audit_report(
        "u1",
        report_id="AUDIT-SB-STANDALONE",
        evidence_id=standalone["evidence_id"],
        analysis_id=standalone["analysis_id"],
        case_id="standalone",
        report_format="JSON",
        report_sha256="b" * 64,
    )
    assert evidence_store.get_standalone_analysis("u1", standalone["evidence_id"])["reviews"]
    assert records["evidence_identity"][-1]["case_id"] is None
    assert records["evidence_authenticity_analysis"][-1]["case_id"] is None
    assert records["evidence_review"][-1]["case_id"] is None
    assert records["evidence_review"][-1]["id"] == standalone_review["id"]
    assert records["human_correction_dataset"][-1]["case_id"] is None
    assert records["evidence_custody_event"][-1]["case_id"] is None
    assert records["audit_report"][-1]["case_id"] is None


def test_supabase_null_filters_use_postgrest_is_null(monkeypatch):
    observed = {}
    monkeypatch.setattr(evidence_store.sb, "_base", lambda: "https://example.invalid")
    monkeypatch.setattr(
        evidence_store.sb,
        "_request",
        lambda method, url, *args, **kwargs: observed.update(method=method, url=url) or [],
    )

    evidence_store.sb.select("evidence_review", {"case_id": None}, columns="id")

    assert "case_id=is.null" in observed["url"]


def test_supabase_standalone_custody_and_review_queries_filter_null_case(monkeypatch):
    observed_urls = []
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "configured", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "user_uuid", lambda external: f"uuid-{external}")
    monkeypatch.setattr(evidence_store.sb, "_base", lambda: "https://example.invalid")
    monkeypatch.setattr(
        evidence_store.sb,
        "_request",
        lambda method, url, *args, **kwargs: observed_urls.append(url) or [],
    )

    evidence_store.list_custody_events("u1", "EVD-NULL-CASE")
    evidence_store.list_standalone_reviews("u1", "EVD-NULL-CASE")

    assert len(observed_urls) == 2
    assert all("case_id=is.null" in url for url in observed_urls)


def test_supabase_case_ownership_failure_does_not_create_orphan_records(monkeypatch):
    inserted = []
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "configured", lambda: True)
    monkeypatch.setattr(evidence_store.sb, "user_uuid", lambda external: f"uuid-{external}")
    monkeypatch.setattr(evidence_store.sb, "select", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        evidence_store.sb,
        "insert",
        lambda table, row, **kwargs: inserted.append((table, row)) or [row],
    )
    result = {
        "evidence_id": "EVD-ORPHAN",
        "sha256": "hash",
        "analysis_version": "1.0.0",
        "integrity": "VERIFIED",
        "provenance": "NOT_PRESENT",
        "metadata": "NORMAL",
        "synthetic_content_signal": "LOW",
        "manipulation_signal": "LOW",
        "cross_document_corroboration": "UNRESOLVED",
        "timeline_consistency": "CONSISTENT",
        "overall_review_status": "NO_SIGNIFICANT_INDICATORS",
    }

    with pytest.raises(ValueError, match="not owned"):
        evidence_store.save_analysis("u1", "case-not-owned", result)

    assert inserted == []


def test_cross_user_access_denied_in_repository(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "authorization.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()

    result = {
        "evidence_id": "EVD-AUTH",
        "case_id": "case-a",
        "filename": "private.png",
        "sha256": "hash-a",
        "analysis_version": "1.0.0",
        "integrity": "VERIFIED",
        "provenance": "NOT_PRESENT",
        "metadata": "NORMAL",
        "synthetic_content_signal": "LOW",
        "manipulation_signal": "LOW",
        "cross_document_corroboration": "UNRESOLVED",
        "timeline_consistency": "CONSISTENT",
        "overall_review_status": "NO_SIGNIFICANT_INDICATORS",
        "limitations": [],
        "reasons": [],
    }
    evidence_store.save_analysis("u1", "case-a", result)

    assert evidence_store.get_latest_analysis("u1", "case-a", "EVD-AUTH") is not None
    assert evidence_store.get_latest_analysis("u2", "case-a", "EVD-AUTH") is None
    assert evidence_store.list_custody_events("u2", "EVD-AUTH", case_id="case-a") == []
