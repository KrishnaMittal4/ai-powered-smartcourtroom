"""End-to-end tests for Canonical Case Intelligence, Evidence Graph, Timeline, and Background Jobs."""
from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException


class CaseIntelligenceE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lexai_intel_e2e_"))
        os.environ["LEXAI_DATA_ROOT"] = str(self.tmp)
        os.environ["CASE_DB_PATH"] = str(self.tmp / "cases.db")
        os.environ["CASE_FILES_DIR"] = str(self.tmp / "files")
        os.environ["CASE_INDEX_DIR"] = str(self.tmp / "indexes")
        os.environ["LEXAI_STORAGE_BACKEND"] = "local"

        import case_analysis_jobs as caj
        import case_engine as ce
        import case_timeline as ct
        import case_workspace as cw
        import legal_evidence_graph as leg
        import private_case_index as pci

        cw.DATA_ROOT = self.tmp
        cw.DB_PATH = self.tmp / "cases.db"
        cw.FILES_ROOT = self.tmp / "files"
        ce.DB_PATH = self.tmp / "cases.db"
        pci.INDEX_ROOT = self.tmp / "indexes"
        pci._case_index_cache.clear()
        caj._in_memory_jobs.clear()

        cw.init_case_db()
        ce.init_case_engine_db()

        self.cw = cw
        self.ce = ce
        self.ct = ct
        self.leg = leg
        self.caj = caj
        self.pci = pci

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_date_normalization_formats_and_partial_dates(self):
        cases = [
            ("12/03/2024", "2024-03-12", "day"),
            ("12-03-2024", "2024-03-12", "day"),
            ("12.03.2024", "2024-03-12", "day"),
            ("12 March 2024", "2024-03-12", "day"),
            ("March 12, 2024", "2024-03-12", "day"),
            ("12 Mar 2024", "2024-03-12", "day"),
            ("March 2024", "2024-03", "month"),
            ("2024", "2024", "year"),
            ("Prior to filing", None, "unknown"),
        ]
        for raw, expected_norm, expected_prec in cases:
            info = self.ct.normalize_date_info(raw)
            self.assertEqual(info["date_normalized"], expected_norm, f"Failed for {raw}")
            self.assertEqual(info["date_precision"], expected_prec, f"Precision failed for {raw}")

    def test_canonical_intelligence_derives_graph_timeline_and_contradictions_without_llm(self):
        case = self.cw.create_case(1, "Canonical Test", "")
        canonical = {
            "summary": "Appeal concerning dishonoured cheque under Section 138 NI Act with conflicting notice dates.",
            "parties": [{"name": "A. Sharma", "role": "Complainant", "source_file": "complaint.pdf", "page": 1}],
            "important_facts": [{"fact": "Cheque No 101 for Rs 50,000 was dishonoured.", "source_file": "complaint.pdf", "page": 1}],
            "legal_issues": [{"issue": "Whether statutory notice was served within 30 days", "basis": "Section 138 NI Act", "source_file": "complaint.pdf", "page": 2}],
            "timeline": [
                {"date": "12 March 2024", "event": "Statutory notice served on accused", "source_file": "witness.pdf", "page": 1},
                {"date": "13/03/2024", "event": "Statutory notice served on accused", "source_file": "police.pdf", "page": 2},
                {"date": "March 2024", "event": "Complaint instituted before Magistrate", "source_file": "complaint.pdf", "page": 1},
            ],
            "evidence": [{"label": "Bank Return Memo", "type": "documentary", "summary": "Memo showing insufficient funds", "supports": "prosecution", "source_file": "memo.pdf", "page": 1}],
            "claims": [{"topic": "Notice Service", "claim": "Notice was served within limitation", "source_file": "complaint.pdf", "page": 2}],
            "contradictions": [
                {"issue": "Notice date", "statement_a": "Served on 12 March 2024", "source_a": "witness.pdf", "page_a": 1, "statement_b": "Served on 13 March 2024", "source_b": "police.pdf", "page_b": 2, "severity": "high", "explanation": "One day discrepancy on statutory notice."}
            ],
            "statutes": [{"provision": "Section 138 NI Act", "context": "Cheque dishonour", "source_file": "complaint.pdf", "page": 1}],
            "unresolved_questions": [],
        }

        import json, sqlite3
        fp = self.ce._fingerprint(1, case["id"])
        with sqlite3.connect(self.ce.DB_PATH) as db:
            db.execute("INSERT OR REPLACE INTO case_intelligence_cache VALUES (?,?,?,?,?)", (case["id"], 1, fp, json.dumps(canonical), int(time.time())))
            db.commit()

        # 1. Evidence Graph derived with ZERO LLM calls
        graph = self.ce.get_or_build_evidence_graph(1, case["id"], client=None)
        self.assertGreater(len(graph["nodes"]), 0)
        self.assertGreater(len(graph["edges"]), 0)
        self.assertEqual(graph["summary"]["extraction_method"], "canonical_intelligence")
        node_ids = {n["id"] for n in graph["nodes"]}
        for e in graph["edges"]:
            self.assertIn(e["source"], node_ids)
            self.assertIn(e["target"], node_ids)

        # 2. Timeline derived with DATE CONFLICT preserved & partial date kept
        tl = self.ce.get_or_build_timeline(1, case["id"], client=None)
        self.assertEqual(len(tl["events"]), 3)
        self.assertGreaterEqual(tl["conflict_count"], 1)
        self.assertTrue(any(e.get("has_conflict") for e in tl["events"]))
        self.assertTrue(any(e.get("date_precision") == "month" for e in tl["events"]))

        # 3. Contradictions derived from canonical intelligence
        contra = self.ce.get_or_build_contradictions(1, case["id"], client=None)
        self.assertEqual(contra["summary"]["total"], 1)
        self.assertEqual(contra["summary"]["confirmed"], 1)

    def test_graph_nodes_without_edges_and_empty_intelligence(self):
        graph = self.leg.build_evidence_graph_from_intelligence({
            "summary": "Only parties present",
            "parties": [{"name": "State", "role": "Prosecution"}],
            "legal_issues": [],
            "evidence": [],
            "important_facts": [],
            "claims": [],
            "contradictions": [],
            "statutes": [],
            "timeline": [],
        })
        self.assertEqual(len(graph["nodes"]), 1)
        self.assertEqual(len(graph["edges"]), 0)

    def test_job_deduplication_and_failure_states(self):
        case = self.cw.create_case(1, "Job Dedup", "")

        def slow_fn(progress):
            time.sleep(0.15)
            return {"status": "ready", "intelligence": {"summary": "done"}}

        j1 = self.caj.start(1, case["id"], slow_fn)
        j2 = self.caj.start(1, case["id"], slow_fn)
        self.assertEqual(j1["job_id"], j2["job_id"])
        self.assertTrue(j2.get("deduplicated"))

        # Wait for completion
        for _ in range(30):
            st = self.caj.get(1, case["id"], j1["job_id"])
            if st and st["status"] == "completed":
                break
            time.sleep(0.05)
        self.assertEqual(st["status"], "completed")

        # Failed job transitions deterministically to failed
        def fail_fn(_progress):
            raise HTTPException(502, detail={"code": "provider_unavailable", "message": "Both Gemini and Groq failed", "retryable": True})

        jf = self.caj.start(1, case["id"], fail_fn)
        for _ in range(30):
            stf = self.caj.get(1, case["id"], jf["job_id"])
            if stf and stf["status"] == "failed":
                break
            time.sleep(0.05)
        self.assertEqual(stf["status"], "failed")
        self.assertIn("Gemini and Groq", stf["error"]["message"])

    def test_analyze_once_provider_fallback_and_supabase_failure(self):
        case = self.cw.create_case(1, "Fallback & Supabase", "")
        # Add dummy doc + pages
        from test_incremental_private_rag import IncrementalPrivateRagTests
        helper = IncrementalPrivateRagTests()
        helper.cw = self.cw
        doc_id = helper._create_dummy_pdf_doc(1, case["id"], "case.pdf", b"Section 138 cheque dishonour on 12 March 2024.")
        self.cw.save_document_pages(1, case["id"], doc_id, [{"page": 1, "text": "Section 138 cheque dishonour on 12 March 2024 for Rs 50,000.", "extraction_method": "native", "quality_ok": True}])

        from test_incremental_private_rag import _FakeEmbedder
        embed = _FakeEmbedder()

        valid_json = '{"summary":"Cheque dishonour under Section 138 NI Act with statutory notice.","parties":[{"name":"Complainant","role":"Payee","source_file":"case.pdf","page":1}],"important_facts":[{"fact":"Cheque dishonoured","source_file":"case.pdf","page":1}],"legal_issues":[{"issue":"Section 138 liability","basis":"NI Act","source_file":"case.pdf","page":1}],"timeline":[{"date":"12 March 2024","event":"Cheque dishonoured","source_file":"case.pdf","page":1}],"evidence":[{"label":"Memo","type":"documentary","summary":"Bank memo","supports":"prosecution","source_file":"case.pdf","page":1}],"claims":[],"contradictions":[],"statutes":[{"provision":"Section 138 NI Act","context":"Dishonour","source_file":"case.pdf","page":1}],"unresolved_questions":[]}'

        with patch.object(self.ce, "route_task", return_value={"ok": True, "text": valid_json, "provider": "groq", "model": "fallback-model", "fallback_used": True}):
            res = self.ce.analyze_once(1, case["id"], None, embed, None)
            self.assertEqual(res["status"], "ready")
            self.assertIn("timings", res)
            self.assertEqual(res["intelligence"]["_generation"]["provider"], "groq")

            # Verify Supabase persistence failure causes deterministic failure rather than silent success
            with patch.object(self.ce.sb, "enabled", return_value=True), patch.object(self.cw, "_remote", return_value=False), patch.object(self.ce.sb, "cache_set", side_effect=RuntimeError("Supabase 503")):
                with self.assertRaises(HTTPException) as ctx:
                    self.ce.analyze_once(1, case["id"], None, embed, None)
                self.assertEqual(ctx.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
