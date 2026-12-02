"""
Phase 2 Tests: Legal Reliability, Explainability & Safety.
"""

import unittest

from legal_reliability import (
    build_reliability_summary,
    check_negation_consistency,
    compute_provenance_completeness,
    detect_false_premise,
    detect_passage_role,
    evaluate_temporal_statutory_context,
    extract_verifiable_claims,
    verify_citations_v2,
    verify_claims_against_evidence,
)


class TestPhase2LegalReliability(unittest.TestCase):
    def setUp(self):
        self.chunks = [
            {
                "chunk_id": "c1",
                "benchmark_document_id": "doc1",
                "source_file": "judgment_1.pdf",
                "page": 4,
                "text": "We hold that Section 138 of the Negotiable Instruments Act applies when the cheque is dishonoured for insufficiency of funds.",
            },
            {
                "chunk_id": "c2",
                "benchmark_document_id": "doc2",
                "source_file": "judgment_2.pdf",
                "page": 9,
                "text": "The appellant submitted that the statutory notice was never served within thirty days.",
            },
        ]

    def test_claim_extraction_filters_greetings_and_headings(self):
        ans = "Hello!\n# Summary\nSection 138 of the Negotiable Instruments Act applies when the cheque is dishonoured for insufficiency of funds."
        claims = extract_verifiable_claims(ans)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["claim_type"], "statutory")

    def test_supported_partial_unsupported_and_contradicted_claims(self):
        claims = [
            {"claim_id": "C1", "claim_text": "Section 138 of the Negotiable Instruments Act applies when the cheque is dishonoured for insufficiency of funds.", "claim_type": "statutory"},
            {"claim_id": "C2", "claim_text": "Section 138 of the Negotiable Instruments Act does not apply when the cheque is dishonoured.", "claim_type": "statutory"},
            {"claim_id": "C3", "claim_text": "The maritime admiralty tribunal ordered damages in 1995.", "claim_type": "factual"},
        ]
        res = verify_claims_against_evidence(claims, self.chunks)
        statuses = {c["claim_id"]: c["verification_status"] for c in res["claims"]}
        self.assertEqual(statuses["C1"], "SUPPORTED")
        self.assertEqual(statuses["C2"], "CONTRADICTED")
        self.assertEqual(statuses["C3"], "UNSUPPORTED")
        self.assertGreater(res["evidence_coverage_pct"], 0.0)

    def test_citation_v2_and_attribution(self):
        self.assertEqual(detect_passage_role(self.chunks[0]["text"]), "court_holding")
        self.assertEqual(detect_passage_role(self.chunks[1]["text"]), "party_submission")
        self.assertEqual(detect_passage_role("Random neutral sentence."), "uncertain")

        claims = extract_verifiable_claims("Section 138 of the Negotiable Instruments Act applies when the cheque is dishonoured for insufficiency of funds.")
        ev = verify_claims_against_evidence(claims, self.chunks)
        cit = verify_citations_v2(ev["claims"], self.chunks)
        self.assertEqual(cit["citation_existence_rate"], 1.0)
        self.assertEqual(cit["citation_validity_rate"], 1.0)
        self.assertEqual(cit["citation_entailment_rate"], 1.0)

    def test_negation_temporal_false_premise_and_provenance(self):
        neg = check_negation_consistency("Bail was granted.", "Bail was not granted.")
        self.assertTrue(neg["negation_mismatch"])

        t_old = evaluate_temporal_statutory_context(2022, section_hint="Section 420 IPC")
        self.assertEqual(t_old["historical_framework"], "IPC / CrPC / IEA")
        t_new = evaluate_temporal_statutory_context(2025, section_hint="Section 318 BNS")
        self.assertIn("BNS", t_new["historical_framework"])

        fp = detect_false_premise("Why did the accused confess?", self.chunks)
        self.assertTrue(fp["false_premise_detected"])

        self.assertEqual(compute_provenance_completeness(self.chunks), 100.0)

        summary = build_reliability_summary(
            "Section 138 of the Negotiable Instruments Act applies when the cheque is dishonoured.",
            [],
            query="Why did the accused confess?",
        )
        self.assertTrue(summary["insufficient_evidence_triggered"])


if __name__ == "__main__":
    unittest.main()
