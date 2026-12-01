"""Incremental Private Document Indexing & Background Ingestion Pipeline.

Eliminates redundant full-case reprocessing:
- Per-case reentrant locks prevent concurrent index corruption.
- SHA-256 document fingerprinting + persisted document_pages avoid re-extracting PDFs.
- Batch embedding encodes ONLY newly uploaded or changed documents.
- Incremental FAISS `index.add(new_vecs)` + targeted chunk persistence.
- O(N) in-memory vector slicing on document deletion (no re-embedding).
- Structured [TIMING] instrumentation without logging sensitive document text.
"""
from __future__ import annotations

import logging
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

import numpy as np
from fastapi import HTTPException

from case_workspace import (
    FILES_ROOT,
    assert_case,
    get_document_path,
    get_document_status,
    list_documents,
    load_document_pages,
    save_document_chunks,
    save_document_pages,
    update_document_state,
)
from legal_judgment_intelligence import classify_legal_role
from ocr_extraction import extract_pdf_pages
from private_document_intelligence import classify_private_passage, detect_document_policy
from rag_cache import invalidate_private_case
from rag_pipeline import (
    GeminiEmbedder,
    NumpyFlatIPIndex,
    build_faiss_index,
    chunk_text,
    clean_text,
    load_embedding_model,
    load_index,
    save_index,
)

try:
    import faiss
except Exception:
    faiss = None

logger = logging.getLogger("private_case_index")

INDEX_ROOT = Path(os.getenv("CASE_INDEX_DIR", str(Path(os.getenv("LEXAI_DATA_ROOT", ".")) / "user_case_indexes")))
INDEX_SCHEMA_VERSION = "v2"

_case_locks: dict[tuple[str, str], threading.RLock] = {}
_case_locks_guard = threading.Lock()
_case_index_cache: dict[tuple[str, str], tuple[Any, list[dict], str]] = {}
_cache_guard = threading.RLock()

_embed_lock = threading.RLock()
_lazy_embed_model = None

_ingest_executor = ThreadPoolExecutor(max_workers=int(os.getenv("INGEST_WORKERS", "2")), thread_name_prefix="doc-ingest")
_inflight_docs: set[str] = set()
_inflight_guard = threading.Lock()


def get_case_lock(user_id: Any, case_id: str) -> threading.RLock:
    key = (str(user_id), str(case_id))
    with _case_locks_guard:
        lock = _case_locks.get(key)
        if lock is None:
            lock = threading.RLock()
            _case_locks[key] = lock
        return lock


def ensure_embed_model(embed_model: Any = None) -> Any:
    """Return provided embed_model or lazy-load/reuse the singleton."""
    global _lazy_embed_model
    if embed_model is not None:
        return embed_model
    with _embed_lock:
        if _lazy_embed_model is None:
            model_name = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
            logger.info("Loading private RAG embedding model: %s", model_name)
            _lazy_embed_model = load_embedding_model(model_name)
        return _lazy_embed_model


def model_tag(embed_model: Any) -> str:
    if isinstance(embed_model, GeminiEmbedder):
        return "gemini-embedding-001"
    return os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")


def index_version_for(embed_model: Any) -> str:
    return f"{INDEX_SCHEMA_VERSION}:{model_tag(embed_model)}"


def case_paths(user_id: Any, case_id: str) -> tuple[Path, Path]:
    base = INDEX_ROOT / str(user_id) / str(case_id)
    return base, FILES_ROOT / str(user_id) / str(case_id)


def get_cached_case_version(user_id: Any, case_id: str) -> str:
    key = (str(user_id), str(case_id))
    with _cache_guard:
        item = _case_index_cache.get(key)
        if item:
            return item[2]
    docs = list_documents(user_id, case_id)
    ready_sig = "|".join(
        f"{d['id']}:{d.get('file_hash','')}:{d.get('chunk_count',0)}"
        for d in docs
        if d.get("processing_status") == "ready"
    )
    import hashlib
    return hashlib.sha256(ready_sig.encode("utf-8")).hexdigest()[:12]


def invalidate_case_index(user_id: Any, case_id: str) -> None:
    key = (str(user_id), str(case_id))
    base, _ = case_paths(user_id, case_id)
    with get_case_lock(user_id, case_id):
        with _cache_guard:
            _case_index_cache.pop(key, None)
        shutil.rmtree(base, ignore_errors=True)
    invalidate_private_case(str(user_id), str(case_id))


def _extract_vectors_from_index(idx: Any) -> Optional[np.ndarray]:
    if idx is None:
        return None
    if isinstance(idx, NumpyFlatIPIndex):
        return idx.vectors
    try:
        ntotal = int(idx.ntotal)
        if ntotal <= 0:
            return np.zeros((0, idx.d), dtype=np.float32)
        return idx.reconstruct_n(0, ntotal)
    except Exception:
        return None


def _build_chunks_from_pages(
    doc_id: str,
    original_name: str,
    pages: list[dict],
) -> list[dict]:
    records: list[dict] = []
    for page_info in pages:
        page_no = int(page_info.get("page", 1))
        txt = clean_text(page_info.get("text") or "")
        if not txt:
            continue
        policy = detect_document_policy(txt, original_name)
        is_judgment = policy.get("document_policy") == "judgment"
        for i, ch in enumerate(chunk_text(txt)):
            header = f"[Private Case Document: {original_name} | Page: {page_no}]"
            extra = classify_private_passage(ch, original_name)
            if is_judgment:
                try:
                    lr = classify_legal_role(ch)
                    extra.update(
                        {
                            "legal_role": lr.get("legal_role") or lr.get("role") or "UNKNOWN",
                            "legal_role_confidence": lr.get("confidence", 0.0),
                        }
                    )
                except Exception:
                    extra.update({"legal_role": "UNKNOWN", "legal_role_confidence": 0.0})
            records.append(
                {
                    "chunk_id": f"{doc_id}:p{page_no}:c{i}",
                    "text": f"{header} {ch}",
                    "raw_text": ch,
                    "case_name": original_name,
                    "court": "Private uploaded document",
                    "case_no": "Unknown",
                    "source_file": original_name,
                    "page": page_no,
                    "chunk_index": i,
                    "document_id": doc_id,
                    "source_scope": "private",
                    "extraction_method": page_info.get("extraction_method", "native"),
                    "extraction_quality_ok": page_info.get("quality_ok", True),
                    **policy,
                    **extra,
                }
            )
    return records


def _extract_document_pages_cached(
    user_id: Any,
    case_id: str,
    doc_id: str,
    original_name: str,
) -> tuple[list[dict], str, float]:
    """Return extracted pages, reusing persisted pages if already extracted."""
    t0 = time.perf_counter()
    persisted = load_document_pages(user_id, case_id, doc_id)
    if persisted:
        method = persisted[0].get("extraction_method", "cached")
        return persisted, method, time.perf_counter() - t0

    path, _ = get_document_path(user_id, case_id, doc_id)
    pages, summary = extract_pdf_pages(str(path))
    if summary.get("failed_pages"):
        logger.warning(
            "Private case extraction warning (doc_id=%s): low-quality pages %s",
            doc_id,
            summary["failed_pages"],
        )
    method = "ocr" if summary.get("ocr_pages", 0) > 0 else "native"
    save_document_pages(user_id, case_id, doc_id, pages)
    return pages, method, time.perf_counter() - t0


def _load_existing_case_index(user_id: Any, case_id: str, embed_model: Any) -> tuple[Any, list[dict], Optional[str]]:
    key = (str(user_id), str(case_id))
    expected_model = model_tag(embed_model)
    with _cache_guard:
        cached = _case_index_cache.get(key)
        if cached:
            idx, recs, ver = cached
            if ver == index_version_for(embed_model) and idx is not None and getattr(idx, "ntotal", len(recs)) == len(recs):
                return idx, list(recs), ver

    base, _ = case_paths(user_id, case_id)
    if (base / "records.pkl").exists():
        try:
            idx, recs, saved_model = load_index(str(base))
            ntotal = len(idx.vectors) if isinstance(idx, NumpyFlatIPIndex) and idx.vectors is not None else getattr(idx, "ntotal", 0)
            if saved_model == expected_model and idx is not None and ntotal == len(recs):
                ver = index_version_for(embed_model)
                with _cache_guard:
                    _case_index_cache[key] = (idx, list(recs), ver)
                return idx, recs, ver
        except Exception as exc:
            logger.warning("Existing index load failed for case=%s (%s); will rebuild", case_id, exc)
    return None, [], None


def process_document_incremental(
    user_id: Any,
    case_id: str,
    document_id: str,
    embed_model: Any = None,
    *,
    force_reprocess: bool = False,
) -> dict:
    """Process a single document and incrementally add it to the case's FAISS + BM25 index.

    Existing unchanged documents in the case are NEVER re-extracted or re-embedded.
    """
    t_total = time.perf_counter()
    embed_model = ensure_embed_model(embed_model)
    doc = get_document_status(user_id, case_id, document_id)
    ver = index_version_for(embed_model)

    if not force_reprocess and doc.get("processing_status") == "ready" and doc.get("index_version") == ver:
        # Verify it is actually present in the index
        idx, recs, _ = _load_existing_case_index(user_id, case_id, embed_model)
        if idx is not None and any(r.get("document_id") == document_id for r in recs):
            return {"document_id": document_id, "status": "ready", "reused": True}

    update_document_state(
        user_id,
        case_id,
        document_id,
        processing_status="extracting",
        processing_started_at=int(time.time()),
        processing_error=None,
    )

    try:
        # 1. Extract pages (reuses persisted document_pages if already extracted)
        pages, method, extract_s = _extract_document_pages_cached(
            user_id, case_id, document_id, doc.get("name") or "document.pdf"
        )

        # 2. Chunk & classify
        update_document_state(user_id, case_id, document_id, processing_status="chunking")
        t_chunk = time.perf_counter()
        doc_records = _build_chunks_from_pages(document_id, doc.get("name") or "document.pdf", pages)
        chunk_s = time.perf_counter() - t_chunk

        if not doc_records:
            raise RuntimeError("No extractable text found in this PDF.")

        # 3. Batch-embed ONLY this document's chunks
        update_document_state(user_id, case_id, document_id, processing_status="embedding")
        t_embed = time.perf_counter()
        texts = [r["text"] for r in doc_records]
        batch_size = 64 if not isinstance(embed_model, GeminiEmbedder) else 100
        new_vecs = np.asarray(
            embed_model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            ),
            dtype="float32",
        )
        embed_s = time.perf_counter() - t_embed

        # 4. Incremental FAISS + BM25 index update under per-case lock
        update_document_state(user_id, case_id, document_id, processing_status="indexing")
        t_idx = time.perf_counter()
        base, _ = case_paths(user_id, case_id)
        base.mkdir(parents=True, exist_ok=True)
        saved_model_name = model_tag(embed_model)

        with get_case_lock(user_id, case_id):
            idx, recs, _ = _load_existing_case_index(user_id, case_id, embed_model)
            if idx is not None and recs:
                # Filter out any previous chunks for this same document_id if re-indexing
                keep_indices = [i for i, r in enumerate(recs) if r.get("document_id") != document_id]
                if len(keep_indices) < len(recs):
                    existing_vecs = _extract_vectors_from_index(idx)
                    if existing_vecs is not None and len(existing_vecs) == len(recs):
                        kept_vecs = existing_vecs[keep_indices] if keep_indices else np.zeros((0, new_vecs.shape[1]), dtype="float32")
                        combined_vecs = np.vstack([kept_vecs, new_vecs]) if len(kept_vecs) > 0 else new_vecs
                        idx = build_faiss_index(combined_vecs)
                        recs = [recs[i] for i in keep_indices] + doc_records
                    else:
                        idx.add(new_vecs)
                        recs = recs + doc_records
                else:
                    # Pure incremental append!
                    idx.add(new_vecs)
                    recs = recs + doc_records
            else:
                idx = build_faiss_index(new_vecs)
                recs = doc_records

            save_index(idx, recs, saved_model_name, str(base))
            with _cache_guard:
                _case_index_cache[(str(user_id), str(case_id))] = (idx, recs, ver)

        index_s = time.perf_counter() - t_idx

        # 5. Targeted persistence (only this document's chunks)
        t_db = time.perf_counter()
        save_document_chunks(user_id, case_id, document_id, doc_records)
        db_s = time.perf_counter() - t_db

        # 6. Mark READY & invalidate private query cache for this case
        update_document_state(
            user_id,
            case_id,
            document_id,
            processing_status="ready",
            page_count=len(pages),
            chunk_count=len(doc_records),
            extraction_method=method,
            index_version=ver,
            processed_at=int(time.time()),
            processing_error=None,
        )
        invalidate_private_case(str(user_id), str(case_id))

        total_s = time.perf_counter() - t_total
        logger.info(
            "[TIMING] doc_ingest doc=%s case=%s pdf_extract=%.3fs chunking=%.3fs embedding=%.3fs index_update=%.3fs persist=%.3fs total=%.3fs chunks=%d",
            document_id,
            case_id,
            extract_s,
            chunk_s,
            embed_s,
            index_s,
            db_s,
            total_s,
            len(doc_records),
        )
        return {
            "document_id": document_id,
            "status": "ready",
            "reused": False,
            "page_count": len(pages),
            "chunk_count": len(doc_records),
            "timings": {
                "pdf_extract_s": round(extract_s, 3),
                "chunking_s": round(chunk_s, 3),
                "embedding_s": round(embed_s, 3),
                "index_update_s": round(index_s, 3),
                "persist_s": round(db_s, 3),
                "total_s": round(total_s, 3),
            },
        }
    except Exception as exc:
        logger.exception("Document processing failed doc=%s case=%s: %s", document_id, case_id, exc)
        update_document_state(
            user_id,
            case_id,
            document_id,
            processing_status="failed",
            processing_error=str(exc)[:400],
        )
        raise


def remove_document_from_index(user_id: Any, case_id: str, document_id: str) -> None:
    """Remove a deleted document's chunks from FAISS + BM25 without re-embedding remaining docs."""
    key = (str(user_id), str(case_id))
    base, _ = case_paths(user_id, case_id)
    with get_case_lock(user_id, case_id):
        idx = None
        recs: list[dict] = []
        saved_model = None
        with _cache_guard:
            cached = _case_index_cache.get(key)
        if cached:
            idx, recs, _ = cached
            saved_model = "gemini-embedding-001" if getattr(idx, "d", 384) == 3072 else os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        elif (base / "records.pkl").exists():
            try:
                idx, recs, saved_model = load_index(str(base))
            except Exception:
                idx, recs = None, []

        if idx is None or not recs:
            invalidate_private_case(str(user_id), str(case_id))
            return

        keep_indices = [i for i, r in enumerate(recs) if r.get("document_id") != document_id]
        if len(keep_indices) == len(recs):
            return

        if not keep_indices:
            with _cache_guard:
                _case_index_cache.pop(key, None)
            shutil.rmtree(base, ignore_errors=True)
            invalidate_private_case(str(user_id), str(case_id))
            return

        vecs = _extract_vectors_from_index(idx)
        if vecs is not None and len(vecs) == len(recs):
            kept_vecs = vecs[keep_indices]
            new_idx = build_faiss_index(kept_vecs)
            new_recs = [recs[i] for i in keep_indices]
            save_index(new_idx, new_recs, saved_model or "all-MiniLM-L6-v2", str(base))
            with _cache_guard:
                _case_index_cache[key] = (new_idx, new_recs, f"{INDEX_SCHEMA_VERSION}:{saved_model}")
        else:
            # Safe fallback: clear disk index so next query rebuilds cleanly from persisted pages
            with _cache_guard:
                _case_index_cache.pop(key, None)
            shutil.rmtree(base, ignore_errors=True)

        invalidate_private_case(str(user_id), str(case_id))


def rebuild_case_index(user_id: Any, case_id: str, embed_model: Any = None) -> tuple[Any, list[dict]]:
    """Full case index rebuild (used only when index is missing/corrupted/incompatible).

    Reuses persisted document_pages whenever available so PDFs are not re-OCR'd.
    """
    embed_model = ensure_embed_model(embed_model)
    assert_case(user_id, case_id)
    docs = list_documents(user_id, case_id)
    if not docs:
        raise HTTPException(400, "This case has no extractable PDF text yet.")

    with get_case_lock(user_id, case_id):
        all_records: list[dict] = []
        ver = index_version_for(embed_model)
        for doc in docs:
            did = doc["id"]
            if doc.get("processing_status") == "failed":
                continue
            try:
                pages, method, _ = _extract_document_pages_cached(user_id, case_id, did, doc.get("name") or "document.pdf")
                doc_recs = _build_chunks_from_pages(did, doc.get("name") or "document.pdf", pages)
                if doc_recs:
                    all_records.extend(doc_recs)
                    save_document_chunks(user_id, case_id, did, doc_recs)
                    update_document_state(
                        user_id,
                        case_id,
                        did,
                        processing_status="ready",
                        page_count=len(pages),
                        chunk_count=len(doc_recs),
                        extraction_method=method,
                        index_version=ver,
                        processed_at=int(time.time()),
                        processing_error=None,
                    )
            except Exception as exc:
                logger.warning("Skipping document %s during rebuild: %s", did, exc)
                update_document_state(user_id, case_id, did, processing_status="failed", processing_error=str(exc)[:400])

        if not all_records:
            raise HTTPException(400, "This case has no extractable PDF text yet.")

        texts = [r["text"] for r in all_records]
        batch_size = 64 if not isinstance(embed_model, GeminiEmbedder) else 100
        vecs = np.asarray(
            embed_model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            ),
            dtype="float32",
        )
        idx = build_faiss_index(vecs)
        base, _ = case_paths(user_id, case_id)
        base.mkdir(parents=True, exist_ok=True)
        saved_model_name = model_tag(embed_model)
        save_index(idx, all_records, saved_model_name, str(base))
        with _cache_guard:
            _case_index_cache[(str(user_id), str(case_id))] = (idx, all_records, ver)
        invalidate_private_case(str(user_id), str(case_id))
        return idx, all_records


def get_or_build_case_index(user_id: Any, case_id: str, embed_model: Any = None) -> tuple[Any, list[dict]]:
    """Return the ready FAISS index + records, incrementally indexing only pending documents."""
    embed_model = ensure_embed_model(embed_model)
    assert_case(user_id, case_id)

    with get_case_lock(user_id, case_id):
        idx, recs, ver = _load_existing_case_index(user_id, case_id, embed_model)
        docs = list_documents(user_id, case_id)
        if not docs:
            raise HTTPException(400, "This case has no extractable PDF text yet.")

        if idx is None or not recs:
            return rebuild_case_index(user_id, case_id, embed_model)

        # Check if any documents in the case are not yet in the index (e.g. still queued/uploaded)
        indexed_doc_ids = {r.get("document_id") for r in recs}
        pending_docs = [
            d for d in docs
            if d["id"] not in indexed_doc_ids and d.get("processing_status") != "failed"
        ]
        for d in pending_docs:
            try:
                process_document_incremental(user_id, case_id, d["id"], embed_model)
            except Exception as exc:
                logger.warning("Pending document %s failed during query catch-up: %s", d["id"], exc)

        idx, recs, _ = _load_existing_case_index(user_id, case_id, embed_model)
        if idx is None or not recs:
            raise HTTPException(400, "This case has no extractable PDF text yet.")
        return idx, recs


def enqueue_document_processing(
    user_id: Any,
    case_id: str,
    document_ids: list[str],
    embed_model: Any = None,
) -> None:
    """Queue uploaded documents for background incremental extraction & indexing."""
    for did in document_ids:
        with _inflight_guard:
            if did in _inflight_docs:
                continue
            _inflight_docs.add(did)

        def _task(doc_id: str = did) -> None:
            try:
                process_document_incremental(user_id, case_id, doc_id, embed_model)
            except Exception:
                pass
            finally:
                with _inflight_guard:
                    _inflight_docs.discard(doc_id)

        _ingest_executor.submit(_task)
