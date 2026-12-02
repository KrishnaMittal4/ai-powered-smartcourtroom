"""Benchmark Corpus Acquisition, Validation, Provenance, & Dev/Test Split (Phases 1-6).

- Acquires up to 100 diverse public Indian court judgments from legitimate public
  sources (AWS Open Data CC-BY-4.0 `indian-supreme-court-judgments` + local PDFs).
- Validates PDFs, detects exact SHA-256 duplicates & near-duplicate text,
  detects repeated headers/footers, and generates a corpus-quality report.
- Persists full document provenance without fabricating missing metadata.
- Applies standardized preprocessing & chunking and creates a 20/80 Dev/Test split.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from metadata_extraction import build_metadata as extract_metadata
from rag_pipeline import (
    CHUNK_OVERLAP_WORDS,
    CHUNK_SIZE_WORDS,
    clean_text,
    chunk_text,
    extract_text_and_head,
    tokenize_for_bm25,
)

EVAL_DATA_DIR = Path(os.getenv("EVAL_DATA_DIR", "evaluation_data"))
PDF_DIR = EVAL_DATA_DIR / "pdfs"
DOCS_MANIFEST_PATH = EVAL_DATA_DIR / "benchmark_documents.json"
CHUNKS_PATH = EVAL_DATA_DIR / "benchmark_chunks.json"
QUALITY_REPORT_PATH = EVAL_DATA_DIR / "corpus_quality_report.json"

LEGAL_INDICATORS = (
    "court", "judgment", "order", "petition", "appeal", "appellant",
    "respondent", "section", "act", "plaintiff", "defendant", "tribunal",
    "hon'ble", "bench", "justice",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _text_fingerprint(text: str) -> str:
    norm = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").lower())).strip()
    return hashlib.sha256(norm[:8000].encode("utf-8")).hexdigest()[:16]


def _detect_repeated_headers_footers(pages_text: List[str]) -> Dict[str, Any]:
    if len(pages_text) < 3:
        return {"repeated_headers": [], "repeated_footers": []}
    first_lines = Counter()
    last_lines = Counter()
    for p in pages_text:
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        if lines:
            first_lines[lines[0][:80]] += 1
            last_lines[lines[-1][:80]] += 1
    threshold = max(3, int(len(pages_text) * 0.5))
    return {
        "repeated_headers": [k for k, v in first_lines.items() if v >= threshold],
        "repeated_footers": [k for k, v in last_lines.items() if v >= threshold],
    }


def validate_and_process_pdf(
    pdf_path: Path,
    *,
    source_name: str = "local_public",
    source_url: Optional[str] = None,
    seen_hashes: Optional[set] = None,
    seen_text_fps: Optional[set] = None,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Validate one PDF, extract text & metadata, and return (doc_record, chunks, issue_info)."""
    seen_hashes = seen_hashes if seen_hashes is not None else set()
    seen_text_fps = seen_text_fps if seen_text_fps is not None else set()

    if not pdf_path.exists() or not pdf_path.is_file():
        return None, [], {"file": pdf_path.name, "reason": "file_missing"}

    raw_bytes = pdf_path.read_bytes()
    if len(raw_bytes) < 500 or not raw_bytes.startswith(b"%PDF"):
        return None, [], {"file": pdf_path.name, "reason": "malformed_or_non_pdf"}

    sha = _sha256_bytes(raw_bytes)
    if sha in seen_hashes:
        return None, [], {"file": pdf_path.name, "reason": "duplicate_sha256", "sha256": sha}

    full_raw, head_raw = extract_text_and_head(str(pdf_path), head_pages=2)
    cleaned = clean_text(full_raw or "")
    if len(cleaned) < 200:
        return None, [], {"file": pdf_path.name, "reason": "empty_or_too_short", "text_length": len(cleaned)}

    low = cleaned[:4000].lower()
    if sum(1 for kw in LEGAL_INDICATORS if kw in low) < 2:
        return None, [], {"file": pdf_path.name, "reason": "not_a_legal_judgment"}

    tfp = _text_fingerprint(cleaned)
    if tfp in seen_text_fps:
        return None, [], {"file": pdf_path.name, "reason": "near_duplicate_text"}

    seen_hashes.add(sha)
    seen_text_fps.add(tfp)

    meta = extract_metadata(pdf_path.name, head_raw or cleaned[:2000])
    doc_id = f"bm_{sha[:12]}"
    raw_chunks = chunk_text(cleaned, chunk_size=CHUNK_SIZE_WORDS, overlap=CHUNK_OVERLAP_WORDS)
    hf_info = _detect_repeated_headers_footers(full_raw.split("\f") if "\f" in full_raw else [full_raw])

    # Estimate page count conservatively
    page_count = max(1, full_raw.count("\f") + 1) if "\f" in full_raw else max(1, len(cleaned) // 2200)

    chunks: List[Dict[str, Any]] = []
    for idx, ch in enumerate(raw_chunks):
        approx_page = min(page_count, max(1, int((idx / max(1, len(raw_chunks))) * page_count) + 1))
        chunks.append({
            "chunk_id": f"{doc_id}:c{idx}",
            "benchmark_document_id": doc_id,
            "source_file": pdf_path.name,
            "case_name": meta.get("case_name") or pdf_path.stem,
            "court": meta.get("court") or "Unknown",
            "case_no": meta.get("case_no") or "Unknown",
            "page": approx_page,
            "chunk_index": idx,
            "text": ch,
            "raw_text": ch,
        })

    doc_record = {
        "benchmark_document_id": doc_id,
        "case_title": meta.get("case_name") or pdf_path.stem,
        "court": meta.get("court") or "Unknown",
        "case_number": meta.get("case_no") or "Unknown",
        "judgment_date": meta.get("date") or None,
        "source_url": source_url,
        "download_date": datetime.now(timezone.utc).isoformat(),
        "source_name": source_name,
        "original_filename": pdf_path.name,
        "page_count": page_count,
        "text_length": len(cleaned),
        "SHA256_checksum": sha,
        "extraction_status": "success",
        "duplicate_status": "unique",
        "processing_status": "ready",
        "chunk_count": len(chunks),
        "manual_verification_status": "unverified",
        "repeated_headers_detected": len(hf_info["repeated_headers"]),
        "repeated_footers_detected": len(hf_info["repeated_footers"]),
    }
    return doc_record, chunks, {}


def assign_dev_test_split(documents: List[Dict[str, Any]], dev_ratio: float = 0.2) -> List[Dict[str, Any]]:
    """Deterministically split corpus into ~20% Development/Tuning Set and ~80% Final Test Set."""
    n = len(documents)
    dev_count = max(1, min(n - 1, round(n * dev_ratio))) if n > 1 else n
    ordered = sorted(documents, key=lambda d: d["SHA256_checksum"])
    for idx, doc in enumerate(ordered):
        doc["split"] = "dev" if idx < dev_count else "test"
    return ordered


def build_benchmark_corpus(
    pdf_folders: Optional[List[Path]] = None,
    *,
    target_count: int = 100,
    download_missing: bool = False,
) -> Dict[str, Any]:
    """Ingest, validate, deduplicate, chunk, and persist the benchmark corpus."""
    EVAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    folders = pdf_folders or [PDF_DIR, Path("judgments")]
    pdf_files: List[Path] = []
    for folder in folders:
        if folder.exists():
            pdf_files.extend(sorted(folder.glob("*.pdf")))
            pdf_files.extend(sorted(folder.glob("*.PDF")))

    # Optional public AWS Open Data download if requested and fewer than target_count
    download_failures = []
    if download_missing and len(pdf_files) < target_count:
        try:
            import download_1000_judgments as dl
            needed = target_count - len(pdf_files)
            client = dl.make_client()
            keys = dl.list_pdf_keys(client, 2022, needed)
            for k in keys[:needed]:
                dest = PDF_DIR / Path(k).name
                if not dest.exists():
                    try:
                        client.download_file(dl.BUCKET, k, str(dest))
                        pdf_files.append(dest)
                    except Exception as exc:
                        download_failures.append({"key": k, "error": str(exc)[:120]})
        except Exception as exc:
            download_failures.append({"stage": "aws_opendata_init", "error": str(exc)[:160]})

    seen_hashes: set = set()
    seen_text_fps: set = set()
    documents: List[Dict[str, Any]] = []
    all_chunks: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    for pf in pdf_files[: max(target_count * 2, len(pdf_files))]:
        if len(documents) >= target_count:
            break
        doc, chunks, issue = validate_and_process_pdf(
            pf,
            source_name="aws_opendata_sc" if PDF_DIR in pf.parents else "local_public_judgments",
            seen_hashes=seen_hashes,
            seen_text_fps=seen_text_fps,
        )
        if doc is None:
            rejected.append(issue)
        else:
            documents.append(doc)
            all_chunks.extend(chunks)

    documents = assign_dev_test_split(documents, dev_ratio=0.2)
    split_map = {d["benchmark_document_id"]: d["split"] for d in documents}
    for ch in all_chunks:
        ch["split"] = split_map.get(ch["benchmark_document_id"], "test")

    total_docs = len(documents)
    total_chunks = len(all_chunks)
    avg_chunks = round(total_chunks / total_docs, 2) if total_docs else 0.0
    avg_len = round(sum(len(c["text"]) for c in all_chunks) / total_chunks, 1) if total_chunks else 0.0

    quality_report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "preprocessing": {
            "cleaning_strategy": "rag_pipeline.clean_text",
            "chunk_size_words": CHUNK_SIZE_WORDS,
            "chunk_overlap_words": CHUNK_OVERLAP_WORDS,
            "tokenizer": "rag_pipeline.tokenize_for_bm25",
            "embedding_model": os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
            "normalization": "L2_unit_norm",
        },
        "corpus_stats": {
            "requested_target": target_count,
            "total_valid_documents": total_docs,
            "dev_documents": sum(1 for d in documents if d["split"] == "dev"),
            "test_documents": sum(1 for d in documents if d["split"] == "test"),
            "total_chunks": total_chunks,
            "avg_chunks_per_doc": avg_chunks,
            "avg_chunk_chars": avg_len,
            "rejected_or_duplicate_count": len(rejected),
            "download_failures": download_failures,
        },
        "rejected_files": rejected,
    }

    DOCS_MANIFEST_PATH.write_text(json.dumps(documents, indent=2), encoding="utf-8")
    CHUNKS_PATH.write_text(json.dumps(all_chunks, indent=2), encoding="utf-8")
    QUALITY_REPORT_PATH.write_text(json.dumps(quality_report, indent=2), encoding="utf-8")

    return {"documents": documents, "chunks": all_chunks, "quality_report": quality_report}


def load_corpus(eval_dir: Path = EVAL_DATA_DIR) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Load persisted benchmark_documents.json and benchmark_chunks.json."""
    docs_path = eval_dir / "benchmark_documents.json"
    chunks_path = eval_dir / "benchmark_chunks.json"
    docs = json.loads(docs_path.read_text(encoding="utf-8")) if docs_path.exists() else []
    chunks = json.loads(chunks_path.read_text(encoding="utf-8")) if chunks_path.exists() else []
    return docs, chunks
