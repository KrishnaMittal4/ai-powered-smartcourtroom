"""Standalone Benchmark Harness for AI-Generated Image Detectors.

Does NOT modify production SmartCourtroom behavior.
Benchmarks baseline `numpy-spectral-forensic-v1` against pretrained HuggingFace
detectors on CPU with controlled Real, AI, Edited, and Degraded fixtures.
"""
from __future__ import annotations

import os
import csv
import json
import tempfile
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image, ImageFilter

from pixel_image_detector import SyntheticImageDetector

_DATASETS = {
    "genimage": "GenImage",
    "cifake": "CIFAKE",
    "synthbuster": "Synthbuster",
    "forensynths": "ForenSynths",
    "custom": "custom",
}
_LABELS = {
    "real": "REAL",
    "authentic": "REAL",
    "ai": "AI",
    "fake": "AI",
    "synthetic": "AI",
}


@dataclass
class DetectorResult:
    detector_name: str
    model_version: str
    executed: bool
    available: bool
    raw_score: Optional[float]
    normalized_signal: str  # LOW | MODERATE | ELEVATED | INCONCLUSIVE
    latency_ms: float
    error: Optional[str] = None
    limitations: List[str] = None


def _map_prob(p: float) -> str:
    if p >= 0.65:
        return "ELEVATED"
    if p >= 0.35:
        return "MODERATE"
    return "LOW"


class SpectralBaselineAdapter:
    name = "numpy-spectral-forensic-v1"

    def load(self) -> float:
        t0 = time.perf_counter()
        SyntheticImageDetector.get_instance().load()
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def predict(self, path: Path) -> DetectorResult:
        res = SyntheticImageDetector.get_instance().analyze(path)
        return DetectorResult(
            detector_name=self.name,
            model_version=res.get("model_version", "v1"),
            executed=bool(res.get("executed")),
            available=bool(res.get("available")),
            raw_score=res.get("raw_score"),
            normalized_signal=res.get("signal", "INCONCLUSIVE"),
            latency_ms=float(res.get("latency_ms", 0.0)),
            error=res.get("reason"),
            limitations=res.get("limitations") or [],
        )


class HFImageClassifierAdapter:
    def __init__(self, model_id: str, ai_labels=("artificial", "ai", "fake", "sdxl", "generated")) -> None:
        self.name = model_id
        self.model_id = model_id
        self.ai_labels = ai_labels
        self._pipe = None
        self._load_error: Optional[str] = None

    def load(self) -> float:
        t0 = time.perf_counter()
        try:
            from transformers import pipeline
            self._pipe = pipeline("image-classification", model=self.model_id, device=-1)
        except Exception as exc:
            self._load_error = str(exc)
        return round((time.perf_counter() - t0) * 1000.0, 2)

    def predict(self, path: Path) -> DetectorResult:
        if self._pipe is None:
            return DetectorResult(
                detector_name=self.name,
                model_version="hf-transformers",
                executed=False,
                available=False,
                raw_score=None,
                normalized_signal="INCONCLUSIVE",
                latency_ms=0.0,
                error=self._load_error or "Model not loaded",
                limitations=["Model unavailable"],
            )
        t0 = time.perf_counter()
        try:
            with Image.open(path) as img:
                rgb = img.convert("RGB")
                preds = self._pipe(rgb)
            ai_score = 0.0
            for p in preds:
                lbl = str(p.get("label", "")).lower()
                if any(k in lbl for k in self.ai_labels):
                    ai_score = max(ai_score, float(p.get("score", 0.0)))
            lat = round((time.perf_counter() - t0) * 1000.0, 2)
            return DetectorResult(
                detector_name=self.name,
                model_version="hf-transformers",
                executed=True,
                available=True,
                raw_score=round(ai_score, 4),
                normalized_signal=_map_prob(ai_score),
                latency_ms=lat,
                limitations=["Pretrained classifier output is probabilistic and not proof of origin."],
            )
        except Exception as exc:
            return DetectorResult(
                detector_name=self.name,
                model_version="hf-transformers",
                executed=False,
                available=True,
                raw_score=None,
                normalized_signal="INCONCLUSIVE",
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error=str(exc),
                limitations=["Inference error"],
            )


def build_controlled_dataset(root: Path) -> List[Dict[str, Any]]:
    rng = np.random.default_rng(42)
    samples: List[Dict[str, Any]] = []

    # 1. REAL-like textured natural-noise images (camera/indoor/outdoor proxies)
    for idx in range(4):
        arr = rng.normal(128, 35, (256, 256, 3)).clip(0, 255).astype(np.uint8)
        p = root / f"real_{idx}.jpg"
        Image.fromarray(arr).save(p, quality=92)
        samples.append({"name": p.name, "path": p, "label": "REAL", "group": "REAL"})

    # 2. EDITED REAL (resized, JPEG compressed, blurred)
    arr = rng.normal(120, 30, (256, 256, 3)).clip(0, 255).astype(np.uint8)
    p_comp = root / "edited_real_jpeg.jpg"
    Image.fromarray(arr).save(p_comp, quality=45)
    samples.append({"name": p_comp.name, "path": p_comp, "label": "REAL", "group": "EDITED_REAL"})

    p_blur = root / "edited_real_blur.jpg"
    Image.fromarray(arr).filter(ImageFilter.GaussianBlur(1.5)).save(p_blur)
    samples.append({"name": p_blur.name, "path": p_blur, "label": "REAL", "group": "EDITED_REAL"})

    # 3. AI-like smooth gradient / periodic portrait proxy (including regression portrait)
    y, x = np.mgrid[0:256, 0:256]
    grad = np.stack([
        (128 + 60 * np.sin(x / 18.0)).clip(0, 255),
        (128 + 60 * np.cos(y / 18.0)).clip(0, 255),
        (140 + 40 * np.sin((x + y) / 24.0)).clip(0, 255),
    ], axis=-1).astype(np.uint8)
    for idx in range(3):
        p = root / f"ai_fixture_{idx}.png"
        Image.fromarray(grad).save(p)
        samples.append({"name": p.name, "path": p, "label": "AI", "group": "AI"})

    # 4. Known AI portrait regression proxy
    p_port = root / "ai_portrait_regression.png"
    Image.fromarray(grad).save(p_port)
    samples.append({"name": p_port.name, "path": p_port, "label": "AI", "group": "AI_PORTRAIT_REGRESSION"})

    return samples


def compute_metrics(preds: List[str], labels: List[str]) -> Dict[str, Any]:
    if len(preds) != len(labels):
        raise ValueError("Prediction and label counts must match.")
    tp = sum(1 for p, y in zip(preds, labels) if p in {"MODERATE", "ELEVATED"} and y == "AI")
    fp = sum(1 for p, y in zip(preds, labels) if p in {"MODERATE", "ELEVATED"} and y == "REAL")
    tn = sum(1 for p, y in zip(preds, labels) if p == "LOW" and y == "REAL")
    fn = sum(1 for p, y in zip(preds, labels) if p == "LOW" and y == "AI")
    total = max(1, tp + fp + tn + fn)
    sample_count = len(labels)
    acc = (tp + tn) / total
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = (2 * prec * rec) / max(1e-9, prec + rec)
    fpr = fp / max(1, fp + tn)
    fnr = fn / max(1, fn + tp)
    return {
        "accuracy": round(acc, 3),
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "f1": round(f1, 3),
        "fpr": round(fpr, 3),
        "fnr": round(fnr, 3),
        "coverage": round(total / max(1, sample_count), 3),
        "sample_count": sample_count,
        "evaluated_count": tp + fp + tn + fn,
    }


def load_benchmark_manifest(manifest_path: Path) -> List[Dict[str, Any]]:
    """Load a CSV/JSON labeled image manifest without downloading or changing samples."""
    manifest_path = Path(manifest_path).resolve()
    if manifest_path.suffix.lower() == ".csv":
        with manifest_path.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
    elif manifest_path.suffix.lower() == ".json":
        content = json.loads(manifest_path.read_text(encoding="utf-8"))
        rows = content.get("samples", []) if isinstance(content, dict) else content
    else:
        raise ValueError("Benchmark manifests must be .csv or .json.")

    if not isinstance(rows, list) or not rows:
        raise ValueError("Benchmark manifest must contain at least one sample.")

    samples = []
    for row_number, row in enumerate(rows, start=2):
        if not isinstance(row, dict):
            raise ValueError(f"Manifest row {row_number} must be an object.")
        raw_path = row.get("path") or row.get("file")
        raw_label = str(row.get("label") or "").strip().lower()
        raw_dataset = str(row.get("dataset") or "custom").strip()
        dataset_key = raw_dataset.casefold()
        if dataset_key not in _DATASETS:
            raise ValueError(f"Unsupported dataset '{raw_dataset}' in manifest row {row_number}.")
        if raw_label not in _LABELS:
            raise ValueError(f"Unsupported label '{raw_label}' in manifest row {row_number}.")
        if not raw_path:
            raise ValueError(f"Missing path in manifest row {row_number}.")

        sample_path = Path(str(raw_path))
        if not sample_path.is_absolute():
            sample_path = manifest_path.parent / sample_path
        sample_path = sample_path.resolve()
        if not sample_path.is_file():
            raise FileNotFoundError(f"Manifest sample not found: {sample_path}")

        dataset = _DATASETS[dataset_key]
        source = str(row.get("source") or row.get("generator") or row.get("model") or "").strip()
        group = str(row.get("group") or source or dataset).strip()
        samples.append({
            "name": str(row.get("name") or sample_path.name),
            "path": sample_path,
            "label": _LABELS[raw_label],
            "dataset": dataset,
            "source": source,
            "group": group,
        })
    return samples


def evaluate_manifest(manifest_path: Path, adapters: List[Any]) -> Dict[str, Any]:
    """Evaluate configured detectors against a user-supplied labeled manifest."""
    samples = load_benchmark_manifest(manifest_path)
    detector_reports = []
    for adapter in adapters:
        cold_load_ms = adapter.load()
        results = [adapter.predict(sample["path"]) for sample in samples]
        by_dataset = {}
        datasets = sorted({sample["dataset"] for sample in samples})
        for dataset in datasets:
            indices = [i for i, sample in enumerate(samples) if sample["dataset"] == dataset]
            by_dataset[dataset] = compute_metrics(
                [results[i].normalized_signal for i in indices],
                [samples[i]["label"] for i in indices],
            )
        by_source = {}
        sources = sorted({sample["source"] or sample["dataset"] for sample in samples})
        for source in sources:
            indices = [
                i for i, sample in enumerate(samples)
                if (sample["source"] or sample["dataset"]) == source
            ]
            by_source[source] = compute_metrics(
                [results[i].normalized_signal for i in indices],
                [samples[i]["label"] for i in indices],
            )
        detector_reports.append({
            "detector_name": adapter.name,
            "cold_load_ms": cold_load_ms,
            "metrics": compute_metrics(
                [result.normalized_signal for result in results],
                [sample["label"] for sample in samples],
            ),
            "by_dataset": by_dataset,
            "by_source": by_source,
            "results": [asdict(result) for result in results],
        })
    return {
        "manifest_path": str(Path(manifest_path).resolve()),
        "sample_count": len(samples),
        "datasets": sorted({sample["dataset"] for sample in samples}),
        "detectors": detector_reports,
    }


def main() -> None:
    adapters = [
        SpectralBaselineAdapter(),
        HFImageClassifierAdapter("umm-maybe/AI-image-detector"),
        HFImageClassifierAdapter("Organika/sdxl-detector"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        dataset = build_controlled_dataset(Path(tmp))
        for ad in adapters:
            cold_ms = ad.load()
            results = [ad.predict(s["path"]) for s in dataset]
            executed = [r for r in results if r.executed]
            if not executed:
                print(f"\n=== {ad.name} === FAILED TO RUN: {results[0].error}")
                continue
            avg_lat = round(sum(r.latency_ms for r in executed) / len(executed), 2)
            metrics = compute_metrics([r.normalized_signal for r in results], [s["label"] for s in dataset])
            port_res = results[-1]
            print(f"\n=== {ad.name} (cold={cold_ms}ms, avg_warm={avg_lat}ms) ===")
            print("Metrics:", metrics)
            print("AI Portrait Regression:", asdict(port_res))


if __name__ == "__main__":
    main()
