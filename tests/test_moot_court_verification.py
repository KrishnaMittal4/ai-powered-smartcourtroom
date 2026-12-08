from unittest.mock import MagicMock, patch

from graphs.moot_court_graph import citation_verifier_node
from moot_court_pdf_engine import verify_grounded_claims


def _assert_supported(reference, source, argument):
    result = verify_grounded_claims(source, [argument])
    assert result["verified"] is True
    assert result["status"] == "VERIFIED"
    assert result["citations"][0]["reference"].lower() == reference.lower()
    assert result["citations"][0]["status"] == "VERIFIED_IN_RECORD"


def test_petitioner_respondent_and_bench_citations_are_verified():
    _assert_supported(
        "Section 138",
        "The judgment discusses Section 138 of the Negotiable Instruments Act.",
        "The claim is governed by Section 138.",
    )
    _assert_supported(
        "Article 21",
        "The court considered Article 21 and personal liberty.",
        "The Respondent relies on Article 21.",
    )
    _assert_supported(
        "Article 14",
        "The record refers to Article 14 and equal protection.",
        "The Bench applies Article 14.",
    )


def test_mock_graph_uses_retrieved_text_and_preserves_citation_provenance():
    passage = {
        "case_name": "Test v. State",
        "source_file": "judgment.pdf",
        "page": 4,
        "block_id": 9,
        "text": "Test v. State considered Section 138 and Article 21.",
    }
    with patch("graphs.moot_court_graph.gemini_configured", return_value=True), \
         patch("graphs.moot_court_graph._retrieve_for_perspective", return_value=[passage]), \
         patch("graphs.moot_court_graph._call_groq") as mock_groq, \
         patch("graphs.moot_court_graph._call_gemini_or_fallback") as mock_judge:
        mock_groq.return_value = (
            "Section 138 applies in Test v. State.",
            "Groq (mock)",
        )
        mock_judge.return_value = (
            "The Bench considers Article 21. Petition Dismissed.",
            {"provider": "gemini", "model": "gemini-flash"},
        )

        from graphs.moot_court_graph import run_moot_court_graph

        result = run_moot_court_graph(
            dispute="A dispute concerning statutory liability",
            records=[],
            groq_client=MagicMock(),
        )

    assert result["verification_stats"]["verified"] is True
    assert result["verification_stats"]["status"] == "VERIFIED"
    assert result["verification_stats"]["grounding_sources"] == [{
        "source_file": "judgment.pdf",
        "page": 4,
        "block_id": 9,
        "case_name": "Test v. State",
    }]
    assert result["petitioner"]["citations"][0] == passage
    assert result["respondent"]["citations"][0] == passage


def test_verifier_node_falls_back_to_retrieved_passages_when_raw_text_is_none():
    passage = {
        "source_file": "record.pdf",
        "page": 2,
        "text": "The record refers to Section 138.",
    }
    result = citation_verifier_node({
        "raw_judgment_text": None,
        "petitioner_passages": [passage],
        "respondent_passages": [],
        "petitioner_argument": "Section 138 applies.",
        "respondent_argument": "",
        "judge_verdict": "",
        "node_history": [],
    })
    assert result["verification_stats"]["verified"] is True
    assert result["verification_stats"]["grounding_sources"] == [
        {"source_file": "record.pdf", "page": 2}
    ]


def test_empty_argument_returns_explicit_no_text_status():
    result = verify_grounded_claims("Section 138 appears in this record.", ["", "  "])
    assert result["verified"] is False
    assert result["status"] == "NO_TEXT_TO_VERIFY"
    assert result["citations"] == []
    assert result["reason"] == "No argument text was available for citation verification."


def test_malformed_citation_is_rejected_without_claiming_verification():
    result = verify_grounded_claims("The record is available.", ["The rule in Section XYZ applies."])
    assert result["verified"] is False
    assert result["status"] == "UNSUPPORTED_CITATIONS"
    assert result["citations"][0]["status"] == "MALFORMED_CITATION"


def test_argument_without_citation_does_not_fabricate_one():
    result = verify_grounded_claims("The record contains factual evidence.", ["The evidence supports relief."])
    assert result["verified"] is False
    assert result["status"] == "NO_CITATIONS_FOUND"
    assert result["citations"] == []
    assert result["claims_checked"] == []
