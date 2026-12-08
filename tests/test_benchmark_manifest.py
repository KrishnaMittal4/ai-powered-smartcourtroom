import csv
import json

import pytest

from benchmark_image_detectors import (
    DetectorResult,
    compute_metrics,
    evaluate_manifest,
    load_benchmark_manifest,
)


def test_manifest_loads_named_and_custom_forensic_sources(tmp_path):
    for name in (
        "real.jpg",
        "cifake.png",
        "synthbuster.png",
        "forensynths.png",
        "openai.png",
        "phone.jpg",
    ):
        sample_path = tmp_path / name
        sample_path.write_bytes(b"fixture")

    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("path", "label", "dataset", "source"))
        writer.writeheader()
        writer.writerows([
            {"path": "real.jpg", "label": "real", "dataset": "GenImage"},
            {"path": "cifake.png", "label": "AI", "dataset": "CIFAKE"},
            {"path": "synthbuster.png", "label": "fake", "dataset": "Synthbuster"},
            {"path": "forensynths.png", "label": "synthetic", "dataset": "ForenSynths"},
            {"path": "openai.png", "label": "synthetic", "dataset": "custom", "source": "OpenAI"},
            {"path": "phone.jpg", "label": "authentic", "dataset": "custom", "source": "Real phone camera"},
        ])

    samples = load_benchmark_manifest(manifest)
    assert len(samples) == 6
    assert [sample["dataset"] for sample in samples] == [
        "GenImage", "CIFAKE", "Synthbuster", "ForenSynths", "custom", "custom"
    ]
    assert [sample["label"] for sample in samples] == ["REAL", "AI", "AI", "AI", "AI", "REAL"]
    assert [sample["source"] for sample in samples[4:]] == ["OpenAI", "Real phone camera"]
    assert all(sample["path"].is_file() for sample in samples)


def test_manifest_rejects_missing_files_and_unknown_dataset(tmp_path):
    missing = tmp_path / "missing.csv"
    missing.write_text("path,label,dataset\nabsent.jpg,real,GenImage\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="Manifest sample not found"):
        load_benchmark_manifest(missing)

    invalid = tmp_path / "invalid.csv"
    invalid.write_text("path,label,dataset\nabsent.jpg,real,UnknownSet\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported dataset"):
        load_benchmark_manifest(invalid)


def test_metrics_report_coverage_when_detector_abstains():
    result = compute_metrics(["LOW", "INCONCLUSIVE"], ["REAL", "AI"])
    assert result["sample_count"] == 2
    assert result["evaluated_count"] == 1
    assert result["coverage"] == 0.5


def test_manifest_evaluator_reports_dataset_and_source_metrics(tmp_path):
    (tmp_path / "real.jpg").write_bytes(b"fixture")
    (tmp_path / "generated.png").write_bytes(b"fixture")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"samples": [
        {"path": "real.jpg", "label": "REAL", "dataset": "GenImage", "source": "phone"},
        {"path": "generated.png", "label": "AI", "dataset": "custom", "source": "Flux"},
    ]}), encoding="utf-8")

    class StubAdapter:
        name = "test-detector"

        def load(self):
            return 1.0

        def predict(self, path):
            signal = "LOW" if path.name == "real.jpg" else "ELEVATED"
            return DetectorResult(
                detector_name=self.name,
                model_version="test",
                executed=True,
                available=True,
                raw_score=0.1 if signal == "LOW" else 0.9,
                normalized_signal=signal,
                latency_ms=1.0,
            )

    report = evaluate_manifest(manifest, [StubAdapter()])
    detector = report["detectors"][0]
    assert report["sample_count"] == 2
    assert detector["metrics"]["accuracy"] == 1.0
    assert set(detector["by_dataset"]) == {"GenImage", "custom"}
    assert set(detector["by_source"]) == {"phone", "Flux"}
