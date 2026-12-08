import pytest
from fastapi import HTTPException
from starlette.background import BackgroundTasks

import case_workspace
import evidence_authenticity_store as evidence_store
import main


def _standalone_result(evidence_id):
    return {
        "evidence_id": evidence_id,
        "case_id": "standalone",
        "source_type": "STANDALONE",
        "filename": "private.png",
        "sha256": "a" * 64,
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
        "reasons": [],
    }


def test_case_evidence_routes_enforce_case_ownership(tmp_path, monkeypatch):
    monkeypatch.setattr(case_workspace, "DB_PATH", tmp_path / "cases.db")
    monkeypatch.setattr(case_workspace, "FILES_ROOT", tmp_path / "case-files")
    monkeypatch.setattr(case_workspace.sb, "enabled", lambda: False)
    case_workspace.init_case_db()
    user_a_case = case_workspace.create_case(101, "User A case")
    user_b_case = case_workspace.create_case(202, "User B case")
    assert case_workspace.assert_case(101, user_a_case["id"])["id"] == user_a_case["id"]

    request = main.EvidenceReviewRequest(action="CONFIRM_CONCERN", note="review")
    forbidden_calls = (
        lambda: main.analyze_evidence_authenticity(user_a_case["id"], "evidence-a", {"id": 202}),
        lambda: main.get_evidence_authenticity(user_a_case["id"], "evidence-a", {"id": 202}),
        lambda: main.verify_evidence_integrity(user_a_case["id"], "evidence-a", {"id": 202}),
        lambda: main.review_evidence_authenticity(user_a_case["id"], "evidence-a", request, {"id": 202}),
        lambda: main.get_case_evidence_custody(user_a_case["id"], "evidence-a", {"id": 202}),
        lambda: main.export_case_evidence_audit_json(user_a_case["id"], "evidence-a", {"id": 202}),
        lambda: main.export_case_evidence_audit_pdf(
            user_a_case["id"], "evidence-a", BackgroundTasks(), {"id": 202}
        ),
        lambda: main.get_evidence_authenticity(user_b_case["id"], "evidence-b", {"id": 101}),
    )
    for call in forbidden_calls:
        with pytest.raises(HTTPException) as exc:
            call()
        assert exc.value.status_code == 404


def test_standalone_routes_enforce_evidence_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_store, "DB_PATH", tmp_path / "evidence.db")
    monkeypatch.setattr(evidence_store.sb, "enabled", lambda: False)
    evidence_store.init_authenticity_db()
    evidence_store.save_standalone_analysis("user-a", _standalone_result("evidence-a"))

    assert evidence_store.get_standalone_analysis("user-a", "evidence-a") is not None
    assert evidence_store.get_standalone_analysis("user-b", "evidence-a") is None
    request = main.EvidenceReviewRequest(action="CONFIRM_CONCERN", note="review")

    forbidden_calls = (
        lambda: main.review_standalone_evidence("evidence-a", request, {"id": "user-b"}),
        lambda: main.get_standalone_evidence_custody("evidence-a", {"id": "user-b"}),
        lambda: main.export_standalone_evidence_audit_json("evidence-a", {"id": "user-b"}),
        lambda: main.export_standalone_evidence_audit_pdf(
            "evidence-a", BackgroundTasks(), {"id": "user-b"}
        ),
    )
    for call in forbidden_calls:
        with pytest.raises(HTTPException) as exc:
            call()
        assert exc.value.status_code == 404

