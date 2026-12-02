"""
Phase 3 Tests: Benchmark Integrity, Canonical Schemas, Phase 3 Runner,
Experiment Manifests, Adversarial Safety, and FYP Report Generation.
"""

import json
import unittest
from pathlib import Path

from evaluation_framework.integrity_audit import audit_benchmark_integrity
from evaluation_framework.phase3_runner import FYP_REPORT_PATH, run_phase3_experiment


class TestPhase3ResearchEvaluation(unittest.TestCase):
    def test_benchmark_integrity_passes(self):
        report = audit_benchmark_integrity()
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["severe_error_count"], 0)
        self.assertTrue(Path("BENCHMARK_INTEGRITY_REPORT.md").exists())
        self.assertTrue(Path("evaluation_data/benchmark_integrity.json").exists())

    def test_phase3_smoke_experiment_and_report(self):
        summary = run_phase3_experiment(max_docs=5)
        manifest = summary["manifest"]
        self.assertEqual(manifest["status"], "COMPLETED")
        self.assertEqual(manifest["document_count"], 5)
        self.assertIn("bm25", summary["retrieval"])
        self.assertIn("adaptive_router", summary["retrieval"])
        self.assertIn("correct_refusal_rate", summary["adversarial_safety"])
        self.assertTrue(FYP_REPORT_PATH.exists())


if __name__ == "__main__":
    unittest.main()
