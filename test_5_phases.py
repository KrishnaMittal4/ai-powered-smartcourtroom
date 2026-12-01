"""Comprehensive test suite for Phases 1-5:
- Phase 1: Source Traceability & Provenance
- Phase 2: Evidence Gap Analyzer (deterministic, responsible wording)
- Phase 3: Evidence Matrix (synchronized with Graph & Timeline)
- Phase 4: Verified BNS/IPC, CrPC/BNSS, IEA/BSA Transition Engine & Temporal Context
- Phase 5: Case Intelligence Versioning & Change Tracker
- Security: Multi-user isolation across all endpoints/functions
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from fastapi import HTTPException


class FivePhasesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lexai_5p_"))
        os.environ["LEXAI_DATA_ROOT"] = str(self.tmp)
        os.environ["CASE_DB_PATH"] = str(self.tmp / "cases.db")
        os.environ["CASE_FILES_DIR"] = str(self.tmp / "files")
        os.environ["CASE_INDEX_DIR"] = str(self.tmp / "indexes")
        os.environ["LEXAI_STORAGE_BACKEND"] = "local"

        import bns_lens as bl
        import case_engine as ce
        import case_workspace as cw
        import evidence_gaps as eg
        import evidence_matrix as em
        import intelligence_versioning as iv
        import provenance as prov

        cw.DATA_ROOT = self.tmp
        cw.DB_PATH = self.tmp / "cases.db"
        cw.FILES_ROOT = self.tmp / "files"
        ce.DB_PATH = self.tmp / "cases.db"
        iv.DB_PATH = self.tmp / "cases.db"

        cw.init_case_db()
        ce.init_case_engine_db()
        iv.init_version_db()

        self.cw = cw
        self.ce = ce
        self.eg = eg
        self.em = em
        self.bl = bl
        self.iv = iv
        self.prov = prov

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_phase1_provenance_no_fabrication(self):
        docs = [{"id": "doc_1", "name": "Notice.pdf"}]
        p_full = self.prov.make_provenance(document_id="doc_1", document_name="Notice.pdf", page_number=4, passage="Demand notice served", confidence=0.91)
        self.assertEqual(p_full["page_number"], 4)
        self.assertEqual(p_full["document_name"], "Notice.pdf")

        p_partial = self.prov.make_provenance(document_name="Unknown.pdf", page_number=None, passage=None)
        self.assertIsNone(p_partial["page_number"])
        self.assertIsNone(p_partial["passage"])
        self.assertEqual(self.prov.resolve_doc_id("Notice.pdf", docs), "doc_1")
        self.assertIsNone(self.prov.resolve_doc_id("Deleted.pdf", docs))

    def test_phase2_evidence_gaps_and_responsible_wording(self):
        intel = {
            "summary": "Prosecution relies on CCTV footage and Medical Report.",
            "claims": [
                {"topic": "Notice", "claim": "Respondent received statutory notice on 15 March", "source_file": "Statement.pdf", "page": 8},
                {"topic": "Payment", "claim": "Cheque bounced due to insufficient funds", "source_file": "Memo.pdf", "page": 1},
            ],
            "legal_issues": [],
            "evidence": [
                {"label": "Bank Cheque Return Memo", "type": "documentary", "summary": "Cheque bounced insufficient funds", "supports": "prosecution", "source_file": "Memo.pdf", "page": 1},
                {"label": "PW-1 Witness Deposition", "type": "testimonial", "summary": "PW-1 saw accused at gate", "supports": "prosecution", "source_file": "PW1.pdf", "page": 2},
            ],
            "important_facts": [],
            "contradictions": [],
            "timeline": [{"date": "", "event": "Arrest of accused", "source_file": "FIR.pdf", "page": 1}],
            "unresolved_questions": [],
        }
        docs = [{"id": "d1", "name": "Statement.pdf"}, {"id": "d2", "name": "Memo.pdf"}, {"id": "d3", "name": "PW1.pdf"}]
        res = self.eg.analyze_evidence_gaps(intel, docs)
        types = {g["type"] for g in res["gaps"]}
        self.assertIn("unsupported_claim", types)
        self.assertIn("uncorroborated_witness", types)
        self.assertIn("missing_referenced_material", types)
        self.assertIn("timeline_gap", types)

        # Responsible wording check
        for g in res["gaps"]:
            self.assertNotIn("is false", g["explanation"].lower())
            self.assertNotIn("is lying", g["explanation"].lower())
            if g["type"] == "missing_referenced_material":
                self.assertIn("not identified among the currently uploaded documents", g["explanation"])

    def test_phase3_evidence_matrix_sync(self):
        intel = {
            "summary": "Case summary",
            "claims": [{"topic": "Notice", "claim": "Notice was served on respondent", "source_file": "Notice.pdf", "page": 4}],
            "legal_issues": [],
            "evidence": [
                {"label": "Postal Receipt", "type": "documentary", "summary": "Postal receipt for notice served", "supports": "prosecution", "source_file": "Notice.pdf", "page": 4},
                {"label": "Respondent Denial", "type": "testimonial", "summary": "Denies notice served", "supports": "defence", "source_file": "Statement.pdf", "page": 8},
            ],
            "contradictions": [{"issue": "Notice receipt", "statement_a": "Notice served", "source_a": "Notice.pdf", "page_a": 4, "statement_b": "Never received notice", "source_b": "Statement.pdf", "page_b": 8, "severity": "high"}],
            "timeline": [{"date": "15 March 2024", "event": "Notice served", "source_file": "Notice.pdf", "page": 4}],
        }
        gaps = self.eg.analyze_evidence_gaps(intel, [])
        matrix = self.em.build_evidence_matrix(intel, gaps, {"events": intel["timeline"]}, {"nodes": []}, [])
        self.assertEqual(matrix["summary"]["total_claims"], 1)
        row = matrix["rows"][0]
        self.assertEqual(len(row["supporting_evidence"]), 1)
        self.assertEqual(len(row["opposing_evidence"]), 1)
        self.assertEqual(len(row["contradictions"]), 1)
        self.assertEqual(row["confidence"], "low")

    def test_phase4_bns_no_unsafe_fallback_temporal_and_case_statutes(self):
        # P0 BUG FIX CHECK: Unknown query must NEVER return IPC 302 Murder
        unknown = self.bl.analyze_transition_with_llm("xyzzy_nonexistent_provision_99999", groq_client=None)
        self.assertEqual(unknown["status"], "no_verified_mapping")
        self.assertEqual(unknown["verification_status"], "NO_VERIFIED_MAPPING_FOUND")
        self.assertIsNone(unknown["old_provision"])

        # Known IPC/CrPC/IEA queries
        ipc420 = self.bl.analyze_transition_with_llm("420 IPC", groq_client=None)
        self.assertEqual(ipc420["status"], "ok")
        self.assertEqual(ipc420["new_provision"]["section"], "318(4)")

        crpc154 = self.bl.analyze_transition_with_llm("154 CrPC", groq_client=None)
        self.assertEqual(crpc154["new_provision"]["act"], "BNSS")

        iea65b = self.bl.analyze_transition_with_llm("65B IEA", groq_client=None)
        self.assertEqual(iea65b["new_provision"]["act"], "BSA")

        # Mixed temporal transition context
        temporal = self.bl.analyze_temporal_context(offence_date="28 June 2024", fir_date="2 July 2024")
        self.assertEqual(temporal["status"], "MIXED_TRANSITION_CONTEXT")

        # Automatic case statute detection
        case_intel = {
            "summary": "Chargesheet filed under Sections 420, 406 and 506 IPC.",
            "statutes": [],
            "legal_issues": [],
            "timeline": [{"date": "28 June 2024", "event": "Alleged incident"}, {"date": "2 July 2024", "event": "FIR registered"}],
        }
        mapped = self.bl.extract_and_map_case_statutes(case_intel)
        self.assertEqual(mapped["detected_count"], 3)
        self.assertEqual(mapped["temporal_context"]["status"], "MIXED_TRANSITION_CONTEXT")
        sections = {m["legacy_section"] for m in mapped["mappings"]}
        self.assertIn("420", sections)
        self.assertIn("506", sections)

    def test_phase5_versioning_change_tracker_and_security_isolation(self):
        c1 = self.cw.create_case(1, "User 1 Case", "")
        c2 = self.cw.create_case(2, "User 2 Case", "")

        v1 = {
            "summary": "Initial summary",
            "claims": [{"topic": "Notice", "claim": "Notice received by respondent", "source_file": "A.pdf", "page": 1}],
            "evidence": [],
            "timeline": [{"date": "10 March 2024", "event": "Cheque issued"}],
            "contradictions": [],
        }
        g1 = self.eg.analyze_evidence_gaps(v1, [{"id": "d1", "name": "A.pdf"}])
        r1 = self.iv.record_intelligence_version(1, c1["id"], "fp_v1", v1, curr_gaps=g1)
        self.assertEqual(r1["version_num"], 1)

        v2 = {
            "summary": "Updated summary with corroboration",
            "claims": [{"topic": "Notice", "claim": "Notice received by respondent", "source_file": "A.pdf", "page": 1}],
            "evidence": [
                {"label": "Postal Receipt Notice", "type": "documentary", "summary": "Notice received by respondent", "source_file": "B.pdf", "page": 1},
                {"label": "Courier Tracking Notice", "type": "digital", "summary": "Notice received by respondent", "source_file": "C.pdf", "page": 2},
            ],
            "timeline": [
                {"date": "10 March 2024", "event": "Cheque issued"},
                {"date": "15 March 2024", "event": "Notice delivered"},
            ],
            "contradictions": [
                {"issue": "Delivery time", "statement_a": "9 AM", "source_a": "A.pdf", "page_a": 1, "statement_b": "5 PM", "source_b": "B.pdf", "page_b": 2, "severity": "high"}
            ],
        }
        g2 = self.eg.analyze_evidence_gaps(v2, [{"id": "d1", "name": "A.pdf"}, {"id": "d2", "name": "B.pdf"}, {"id": "d3", "name": "C.pdf"}])
        r2 = self.iv.record_intelligence_version(1, c1["id"], "fp_v2", v2, curr_gaps=g2)
        self.assertEqual(r2["version_num"], 2)
        sc = r2["diff"]["summary_counts"]
        self.assertEqual(sc["new_evidence"], 2)
        self.assertEqual(sc["new_timeline_events"], 1)
        self.assertEqual(sc["new_contradictions"], 1)
        self.assertGreaterEqual(sc["strengthened_claims"], 1)
        self.assertGreaterEqual(sc["resolved_gaps"], 1)

        # Persistence reload
        hist = self.iv.get_intelligence_versions(1, c1["id"])
        self.assertEqual(len(hist["versions"]), 2)

        # Security isolation: User 2 cannot read User 1's gaps, matrix, transitions, or versions
        for fn in (
            lambda: self.ce.get_or_build_evidence_gaps(2, c1["id"]),
            lambda: self.ce.get_or_build_evidence_matrix(2, c1["id"]),
            lambda: self.ce.get_or_build_transitions(2, c1["id"]),
            lambda: self.iv.get_intelligence_versions(2, c1["id"]),
        ):
            with self.assertRaises(HTTPException) as ctx:
                fn()
            self.assertEqual(ctx.exception.status_code, 404)
        self.assertIsNotNone(c2["id"])


if __name__ == "__main__":
    unittest.main()
