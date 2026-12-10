"""Visual Forensics V1 Ground-Truth Mask Benchmark (3x3 vs 4x4 Spectral)."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image

from visual_forensics import generate_regional_forensic_map


def build_benchmark(n_each: int = 25) -> List[Dict[str, Any]]:
    orig_dir = Path("evaluation_data/visual_forensics_benchmark/original")
    mask_dir = Path("evaluation_data/visual_forensics_benchmark/masks")
    src_reals = sorted(Path("evaluation_data/smogy_enhancement/test").glob("REAL_*.jpg"))[:n_each]
    rows: List[Dict[str, Any]] = []
    rng = np.random.default_rng(7)

    for i, sp in enumerate(src_reals):
        with Image.open(sp) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            # Genuine sample
            gp = orig_dir / f"GEN_{i:03d}.jpg"
            rgb.save(gp, quality=92)
            rows.append({"sample_id": f"GEN_{i:03d}", "image_path": str(gp), "mask_path": "", "gt": "GENUINE"})

            # Manipulated sample (spliced smooth/synthetic patch with exact mask)
            arr = np.asarray(rgb, dtype=np.uint8).copy()
            mask = np.zeros((h, w), dtype=np.uint8)
            pw, ph = max(32, w // 3), max(32, h // 3)
            x0 = int(rng.integers(0, max(1, w - pw)))
            y0 = int(rng.integers(0, max(1, h - ph)))
            arr[y0:y0 + ph, x0:x0 + pw] = np.clip(arr[y0:y0 + ph, x0:x0 + pw].mean(axis=(0, 1)), 0, 255).astype(np.uint8)
            mask[y0:y0 + ph, x0:x0 + pw] = 255
            mp = orig_dir / f"MANIP_{i:03d}.jpg"
            mkp = mask_dir / f"MANIP_{i:03d}_mask.png"
            Image.fromarray(arr).save(mp, quality=92)
            Image.fromarray(mask).save(mkp)
            rows.append({"sample_id": f"MANIP_{i:03d}", "image_path": str(mp), "mask_path": str(mkp), "gt": "MANIPULATED"})
    return rows


def eval_grid(rows: List[Dict[str, Any]], grid: str) -> Dict[str, Any]:
    tp = fp = fn = tn = 0
    top1_hits = top3_hits = manip_total = 0
    gen_false_alerts = gen_total = 0
    lats: List[float] = []

    for r in rows:
        p = Path(r["image_path"])
        res = generate_regional_forensic_map(p, grid=grid, include_preview=False)
        lats.append(res.get("latency_ms", 0.0))
        regions = res.get("regions") or []

        if r["gt"] == "GENUINE":
            gen_total += 1
            if any(rg["signal_band"] in {"MODERATE", "ELEVATED"} for rg in regions):
                gen_false_alerts += 1
            continue

        manip_total += 1
        mask = np.asarray(Image.open(r["mask_path"]).convert("L")) > 127
        mh, mw = mask.shape
        gt_hits = set()
        for rg in regions:
            x0 = int(rg["normalized_x"] * mw)
            y0 = int(rg["normalized_y"] * mh)
            x1 = int((rg["normalized_x"] + rg["normalized_width"]) * mw)
            y1 = int((rg["normalized_y"] + rg["normalized_height"]) * mh)
            frac = float(np.mean(mask[y0:y1, x0:x1])) if (y1 > y0 and x1 > x0) else 0.0
            is_gt = frac >= 0.15
            if is_gt:
                gt_hits.add(rg["region_id"])
            pred = rg["signal_band"] in {"MODERATE", "ELEVATED"}
            if pred and is_gt: tp += 1
            elif pred and not is_gt: fp += 1
            elif not pred and is_gt: fn += 1
            else: tn += 1

        ranked = [tr["region_id"] for tr in (res.get("top_regions") or [])]
        if ranked and ranked[0] in gt_hits:
            top1_hits += 1
        if any(rid in gt_hits for rid in ranked[:3]):
            top3_hits += 1

    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    f1 = (2 * prec * rec) / max(1e-9, prec + rec)
    return {
        "grid": grid,
        "region_precision": round(prec, 4),
        "region_recall": round(rec, 4),
        "region_f1": round(f1, 4),
        "top1_hit_rate": round(top1_hits / max(1, manip_total), 4),
        "top3_hit_rate": round(top3_hits / max(1, manip_total), 4),
        "genuine_false_alert_rate": round(gen_false_alerts / max(1, gen_total), 4),
        "avg_latency_ms": round(sum(lats) / max(1, len(lats)), 2),
    }


def main() -> None:
    rows = build_benchmark(25)
    summary = {
        "total_samples": len(rows),
        "spectral_3x3": eval_grid(rows, "3x3"),
        "spectral_4x4": eval_grid(rows, "4x4"),
    }
    out = Path("evaluation_data/visual_forensics_benchmark/results/benchmark_summary.json")
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
