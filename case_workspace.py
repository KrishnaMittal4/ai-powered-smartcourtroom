"""Per-user case workspaces with local or Supabase persistence.

Supports SHA-256 document fingerprinting, persistent processing state,
local SQLite page/chunk storage, and incremental index integration.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, UploadFile
import supabase_repository as sb

DATA_ROOT = Path(os.getenv("LEXAI_DATA_ROOT", "."))
DB_PATH = Path(os.getenv("CASE_DB_PATH", str(DATA_ROOT / "cases.db")))
FILES_ROOT = Path(os.getenv("CASE_FILES_DIR", str(DATA_ROOT / "user_case_files")))
_lock = threading.Lock()

DOCUMENT_STAGE_META = {
    "uploaded": ("Uploaded document...", 10),
    "queued": ("Queued for processing...", 15),
    "extracting": ("Extracting text...", 35),
    "chunking": ("Preparing legal passages...", 55),
    "embedding": ("Generating embeddings...", 75),
    "indexing": ("Building search index...", 90),
    "ready": ("Ready for analysis", 100),
    "failed": ("Processing failed", 0),
}


def _remote() -> bool:
    return sb.enabled()


def _ensure_sqlite_columns(db: sqlite3.Connection) -> None:
    existing = {row[1] for row in db.execute("PRAGMA table_info(case_documents)").fetchall()}
    migrations = {
        "file_hash": "TEXT",
        "processing_status": "TEXT NOT NULL DEFAULT 'uploaded'",
        "page_count": "INTEGER NOT NULL DEFAULT 0",
        "chunk_count": "INTEGER NOT NULL DEFAULT 0",
        "extraction_method": "TEXT",
        "index_version": "TEXT",
        "processing_started_at": "INTEGER",
        "processed_at": "INTEGER",
        "processing_error": "TEXT",
    }
    for col, col_type in migrations.items():
        if col not in existing:
            db.execute(f"ALTER TABLE case_documents ADD COLUMN {col} {col_type}")


def init_case_db() -> None:
    if _remote():
        if not sb.configured():
            raise RuntimeError("LEXAI_STORAGE_BACKEND=supabase but Supabase server credentials are missing.")
        return
    FILES_ROOT.mkdir(parents=True, exist_ok=True)
    with _lock, sqlite3.connect(DB_PATH) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS cases (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS case_documents (
                id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at INTEGER NOT NULL,
                file_hash TEXT,
                processing_status TEXT NOT NULL DEFAULT 'uploaded',
                page_count INTEGER NOT NULL DEFAULT 0,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                extraction_method TEXT,
                index_version TEXT,
                processing_started_at INTEGER,
                processed_at INTEGER,
                processing_error TEXT
            )"""
        )
        _ensure_sqlite_columns(db)
        db.execute(
            """CREATE TABLE IF NOT EXISTS document_pages (
                document_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                text TEXT NOT NULL DEFAULT '',
                extraction_method TEXT DEFAULT 'native',
                quality_ok INTEGER DEFAULT 1,
                PRIMARY KEY (document_id, page_number)
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS document_chunks (
                chunk_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}'
            )"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_case_docs_hash ON case_documents(case_id, file_hash)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_local_chunks_case ON document_chunks(case_id, user_id)")
        db.commit()


def _row_case(row) -> dict:
    return {"id": row[0], "title": row[1], "description": row[2], "created_at": row[3], "updated_at": row[4]}


def _ts(v: Any) -> int:
    if isinstance(v, (int, float)):
        return int(v)
    if not v:
        return int(time.time())
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp())
    except Exception:
        return int(time.time())


def _iso_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def assert_case(user_id: Any, case_id: str) -> dict:
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("cases", {"id": case_id, "user_id": uid}, limit=1)
        if not rows:
            raise HTTPException(404, "Case not found.")
        r = rows[0]
        return {
            "id": r["id"],
            "title": r["title"],
            "description": r.get("description") or "",
            "created_at": _ts(r.get("created_at")),
            "updated_at": _ts(r.get("updated_at")),
        }
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute(
            "SELECT id,title,description,created_at,updated_at FROM cases WHERE id=? AND user_id=?",
            (case_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Case not found.")
    return _row_case(row)


def list_cases(user_id: Any) -> list[dict]:
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("cases", {"user_id": uid}, order="updated_at.desc")
        docs = sb.select("documents", {"user_id": uid}, columns="id,case_id")
        counts: dict[str, int] = {}
        for d in docs:
            counts[d["case_id"]] = counts.get(d["case_id"], 0) + 1
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "description": r.get("description") or "",
                "created_at": _ts(r.get("created_at")),
                "updated_at": _ts(r.get("updated_at")),
                "document_count": counts.get(r["id"], 0),
            }
            for r in rows
        ]
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            """SELECT c.id,c.title,c.description,c.created_at,c.updated_at,
               (SELECT COUNT(*) FROM case_documents d WHERE d.case_id=c.id AND d.user_id=c.user_id)
               FROM cases c WHERE c.user_id=? ORDER BY c.updated_at DESC""",
            (user_id,),
        ).fetchall()
    return [{**_row_case(r[:5]), "document_count": r[5]} for r in rows]


def create_case(user_id: Any, title: str, description: str = "") -> dict:
    if _remote():
        uid = sb.user_uuid(user_id)
        cid = str(uuid.uuid4())
        r = sb.insert("cases", {"id": cid, "user_id": uid, "title": title.strip(), "description": description.strip()})[0]
        return {
            "id": r["id"],
            "title": r["title"],
            "description": r.get("description") or "",
            "created_at": _ts(r.get("created_at")),
            "updated_at": _ts(r.get("updated_at")),
            "document_count": 0,
        }
    now, cid = int(time.time()), uuid.uuid4().hex
    with _lock, sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT INTO cases(id,user_id,title,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (cid, user_id, title.strip(), description.strip(), now, now),
        )
        db.commit()
    (FILES_ROOT / str(user_id) / cid).mkdir(parents=True, exist_ok=True)
    return {**assert_case(user_id, cid), "document_count": 0}


def delete_case(user_id: Any, case_id: str) -> None:
    assert_case(user_id, case_id)
    if _remote():
        uid = sb.user_uuid(user_id)
        docs = sb.select("documents", {"case_id": case_id, "user_id": uid}, columns="id,storage_path")
        sb.delete_objects([d["storage_path"] for d in docs if d.get("storage_path")])
        try:
            sb.cache_delete_case(user_id, case_id)
        except Exception:
            pass
        sb.delete("cases", {"id": case_id, "user_id": uid})
    else:
        with _lock, sqlite3.connect(DB_PATH) as db:
            rows = db.execute(
                "SELECT stored_name FROM case_documents WHERE case_id=? AND user_id=?",
                (case_id, user_id),
            ).fetchall()
            db.execute("DELETE FROM document_chunks WHERE case_id=? AND user_id=?", (case_id, user_id))
            db.execute("DELETE FROM document_pages WHERE case_id=? AND user_id=?", (case_id, user_id))
            db.execute("DELETE FROM case_documents WHERE case_id=? AND user_id=?", (case_id, user_id))
            try:
                db.execute("DELETE FROM case_notes WHERE case_id=? AND user_id=?", (case_id, user_id))
            except sqlite3.OperationalError:
                pass
            db.execute("DELETE FROM cases WHERE id=? AND user_id=?", (case_id, user_id))
            db.commit()
        folder = FILES_ROOT / str(user_id) / case_id
        for (name,) in rows:
            try:
                (folder / name).unlink(missing_ok=True)
            except OSError:
                pass
        try:
            folder.rmdir()
        except OSError:
            pass
    try:
        from private_case_rag import invalidate_case_index
        invalidate_case_index(user_id, case_id)
    except Exception:
        pass


def _format_doc_row(r: dict) -> dict:
    status = (r.get("processing_status") or "uploaded").lower()
    label, pct = DOCUMENT_STAGE_META.get(status, ("Processing...", 50))
    return {
        "id": r["id"],
        "name": r.get("original_filename") or r.get("filename") or r.get("original_name"),
        "size_bytes": r.get("file_size") or r.get("size_bytes") or 0,
        "created_at": _ts(r.get("created_at")),
        "document_type": r.get("document_type") or "OTHER",
        "file_hash": r.get("file_hash"),
        "processing_status": status,
        "stage_label": label,
        "progress_pct": pct,
        "page_count": r.get("page_count") or 0,
        "chunk_count": r.get("chunk_count") or 0,
        "extraction_method": r.get("extraction_method"),
        "index_version": r.get("index_version"),
        "processed_at": _ts(r["processed_at"]) if r.get("processed_at") else None,
        "processing_error": r.get("processing_error"),
    }


def list_documents(user_id: Any, case_id: str) -> list[dict]:
    assert_case(user_id, case_id)
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("documents", {"case_id": case_id, "user_id": uid}, order="created_at.desc")
        return [_format_doc_row(r) for r in rows]
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            """SELECT id, original_name, size_bytes, created_at, file_hash, processing_status,
                      page_count, chunk_count, extraction_method, index_version, processed_at, processing_error
               FROM case_documents WHERE case_id=? AND user_id=? ORDER BY created_at DESC""",
            (case_id, user_id),
        ).fetchall()
    return [
        _format_doc_row(
            {
                "id": r[0],
                "original_name": r[1],
                "size_bytes": r[2],
                "created_at": r[3],
                "file_hash": r[4],
                "processing_status": r[5],
                "page_count": r[6],
                "chunk_count": r[7],
                "extraction_method": r[8],
                "index_version": r[9],
                "processed_at": r[10],
                "processing_error": r[11],
            }
        )
        for r in rows
    ]


def get_document_status(user_id: Any, case_id: str, document_id: str) -> dict:
    assert_case(user_id, case_id)
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("documents", {"id": document_id, "case_id": case_id, "user_id": uid}, limit=1)
        if not rows:
            raise HTTPException(404, "Document not found.")
        return _format_doc_row(rows[0])
    with sqlite3.connect(DB_PATH) as db:
        r = db.execute(
            """SELECT id, original_name, size_bytes, created_at, file_hash, processing_status,
                      page_count, chunk_count, extraction_method, index_version, processed_at, processing_error
               FROM case_documents WHERE id=? AND case_id=? AND user_id=?""",
            (document_id, case_id, user_id),
        ).fetchone()
    if not r:
        raise HTTPException(404, "Document not found.")
    return _format_doc_row(
        {
            "id": r[0],
            "original_name": r[1],
            "size_bytes": r[2],
            "created_at": r[3],
            "file_hash": r[4],
            "processing_status": r[5],
            "page_count": r[6],
            "chunk_count": r[7],
            "extraction_method": r[8],
            "index_version": r[9],
            "processed_at": r[10],
            "processing_error": r[11],
        }
    )


def update_document_state(user_id: Any, case_id: str, document_id: str, **updates: Any) -> None:
    if not updates:
        return
    if _remote():
        uid = sb.user_uuid(user_id)
        patch = {}
        for k, v in updates.items():
            if k in {"processing_started_at", "processed_at"} and isinstance(v, (int, float)):
                from datetime import datetime, timezone
                patch[k] = datetime.fromtimestamp(v, tz=timezone.utc).isoformat()
            else:
                patch[k] = v
        patch["updated_at"] = _iso_now()
        sb.update("documents", {"id": document_id, "case_id": case_id, "user_id": uid}, patch)
        return
    allowed = {
        "file_hash", "processing_status", "page_count", "chunk_count",
        "extraction_method", "index_version", "processing_started_at",
        "processed_at", "processing_error",
    }
    cols = [(k, v) for k, v in updates.items() if k in allowed]
    if not cols:
        return
    sql = ", ".join(f"{k}=?" for k, _ in cols)
    vals = [v for _, v in cols] + [document_id, case_id, user_id]
    with _lock, sqlite3.connect(DB_PATH) as db:
        db.execute(f"UPDATE case_documents SET {sql} WHERE id=? AND case_id=? AND user_id=?", vals)
        db.commit()


def find_document_by_hash(user_id: Any, case_id: str, file_hash: str) -> Optional[dict]:
    """Check if an identical file_hash already exists in this case."""
    for d in list_documents(user_id, case_id):
        if d.get("file_hash") == file_hash and d.get("processing_status") == "ready":
            return d
    return None


def save_document_pages(user_id: Any, case_id: str, document_id: str, pages: list[dict]) -> None:
    if _remote():
        sb.upsert_document_pages(user_id, case_id, document_id, pages)
        return
    with _lock, sqlite3.connect(DB_PATH) as db:
        db.execute("DELETE FROM document_pages WHERE document_id=? AND case_id=? AND user_id=?", (document_id, case_id, user_id))
        db.executemany(
            """INSERT OR REPLACE INTO document_pages
               (document_id, case_id, user_id, page_number, text, extraction_method, quality_ok)
               VALUES (?,?,?,?,?,?,?)""",
            [
                (
                    document_id,
                    case_id,
                    user_id,
                    int(p.get("page", 1)),
                    p.get("text") or "",
                    p.get("extraction_method") or "native",
                    1 if p.get("quality_ok", True) else 0,
                )
                for p in pages
            ],
        )
        db.commit()


def load_document_pages(user_id: Any, case_id: str, document_id: Optional[str] = None) -> list[dict]:
    if _remote():
        rows = sb.get_document_pages(user_id, case_id, document_id)
        return [
            {
                "document_id": r["document_id"],
                "page": r["page_number"],
                "text": r["text"],
                "extraction_method": r.get("extraction_method", "native"),
                "quality_ok": r.get("quality_ok", True),
            }
            for r in rows
        ]
    with sqlite3.connect(DB_PATH) as db:
        if document_id:
            rows = db.execute(
                "SELECT document_id, page_number, text, extraction_method, quality_ok FROM document_pages WHERE document_id=? AND case_id=? AND user_id=? ORDER BY page_number ASC",
                (document_id, case_id, user_id),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT document_id, page_number, text, extraction_method, quality_ok FROM document_pages WHERE case_id=? AND user_id=? ORDER BY document_id, page_number ASC",
                (case_id, user_id),
            ).fetchall()
    return [
        {
            "document_id": r[0],
            "page": r[1],
            "text": r[2],
            "extraction_method": r[3],
            "quality_ok": bool(r[4]),
        }
        for r in rows
    ]


def save_document_chunks(user_id: Any, case_id: str, document_id: str, records: list[dict]) -> None:
    if _remote():
        sb.replace_document_chunks(user_id, case_id, document_id, records)
        return
    with _lock, sqlite3.connect(DB_PATH) as db:
        db.execute("DELETE FROM document_chunks WHERE document_id=? AND case_id=? AND user_id=?", (document_id, case_id, user_id))
        db.executemany(
            """INSERT OR REPLACE INTO document_chunks
               (chunk_id, document_id, case_id, user_id, page_number, chunk_index, text, raw_text, metadata)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            [
                (
                    r["chunk_id"],
                    document_id,
                    case_id,
                    user_id,
                    int(r.get("page") or 1),
                    idx,
                    r["text"],
                    r.get("raw_text") or r["text"],
                    json.dumps(
                        {
                            "source_file": r.get("source_file"),
                            "case_name": r.get("case_name"),
                            "extraction_method": r.get("extraction_method"),
                            "extraction_quality_ok": r.get("extraction_quality_ok", True),
                            "document_policy": r.get("document_policy"),
                            "case_role": r.get("case_role"),
                            "case_role_confidence": r.get("case_role_confidence"),
                            "legal_role": r.get("legal_role"),
                            "legal_role_confidence": r.get("legal_role_confidence"),
                        }
                    ),
                )
                for idx, r in enumerate(records)
                if r.get("document_id") == document_id
            ],
        )
        db.commit()


async def save_documents(user_id: Any, case_id: str, files: list[UploadFile], max_mb: int = 30) -> list[dict]:
    assert_case(user_id, case_id)
    saved = []
    folder = FILES_ROOT / str(user_id) / case_id
    if not _remote():
        folder.mkdir(parents=True, exist_ok=True)
    existing_docs = list_documents(user_id, case_id)
    ready_by_hash = {d["file_hash"]: d for d in existing_docs if d.get("file_hash") and d.get("processing_status") == "ready"}

    for f in files:
        original = Path(f.filename or "document.pdf").name
        if not original.lower().endswith(".pdf"):
            raise HTTPException(400, f"{original}: only PDF files are allowed.")
        if getattr(f, "content_type", None) and f.content_type not in {"application/pdf", "application/octet-stream"}:
            raise HTTPException(400, f"{original}: browser reported an unsupported file type ({f.content_type}).")
        data = await f.read()
        if not data.startswith(b"%PDF"):
            raise HTTPException(400, f"{original}: file is not a valid PDF.")
        if len(data) > max_mb * 1024 * 1024:
            raise HTTPException(413, f"{original}: exceeds {max_mb} MB.")

        file_hash = hashlib.sha256(data).hexdigest()
        now = int(time.time())

        # If exact same content already exists and is ready in this case, return it directly
        # instead of duplicating and reprocessing unchanged bytes.
        if file_hash in ready_by_hash:
            existing_doc = ready_by_hash[file_hash]
            saved.append({**existing_doc, "deduplicated": True})
            continue

        if _remote():
            uid = sb.user_uuid(user_id)
            did = str(uuid.uuid4())
            path = f"users/{uid}/cases/{case_id}/documents/{did}/{original}"
            await sb.aupload_object(path, data, "application/pdf")
            try:
                row = (
                    await sb.ainsert(
                        "documents",
                        {
                            "id": did,
                            "user_id": uid,
                            "case_id": case_id,
                            "filename": original,
                            "original_filename": original,
                            "storage_path": path,
                            "mime_type": "application/pdf",
                            "file_size": len(data),
                            "file_hash": file_hash,
                            "processing_status": "queued",
                        },
                    )
                )[0]
            except Exception:
                try:
                    sb.delete_objects([path])
                except Exception:
                    pass
                raise
            saved.append(
                _format_doc_row(
                    {
                        "id": did,
                        "original_filename": original,
                        "file_size": len(data),
                        "file_hash": file_hash,
                        "processing_status": "queued",
                        "created_at": row.get("created_at"),
                    }
                )
            )
        else:
            did = uuid.uuid4().hex
            stored = f"{did}.pdf"
            (folder / stored).write_bytes(data)
            with _lock, sqlite3.connect(DB_PATH) as db:
                db.execute(
                    """INSERT INTO case_documents
                       (id,case_id,user_id,original_name,stored_name,size_bytes,created_at,file_hash,processing_status)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (did, case_id, user_id, original, stored, len(data), now, file_hash, "queued"),
                )
                db.execute("UPDATE cases SET updated_at=? WHERE id=? AND user_id=?", (now, case_id, user_id))
                db.commit()
            saved.append(
                _format_doc_row(
                    {
                        "id": did,
                        "original_name": original,
                        "size_bytes": len(data),
                        "created_at": now,
                        "file_hash": file_hash,
                        "processing_status": "queued",
                    }
                )
            )
    return saved


def get_document_path(user_id: Any, case_id: str, document_id: str) -> tuple[Path, str]:
    assert_case(user_id, case_id)
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("documents", {"id": document_id, "case_id": case_id, "user_id": uid}, limit=1)
        if not rows:
            raise HTTPException(404, "Document not found.")
        r = rows[0]
        return sb.materialize_object(r["storage_path"]), r.get("original_filename") or r.get("filename")
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute(
            "SELECT original_name,stored_name FROM case_documents WHERE id=? AND case_id=? AND user_id=?",
            (document_id, case_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Document not found.")
    path = FILES_ROOT / str(user_id) / case_id / row[1]
    if not path.exists():
        raise HTTPException(404, "Document file is missing.")
    return path, row[0]


def delete_document(user_id: Any, case_id: str, document_id: str) -> None:
    assert_case(user_id, case_id)
    if _remote():
        uid = sb.user_uuid(user_id)
        rows = sb.select("documents", {"id": document_id, "case_id": case_id, "user_id": uid}, limit=1)
        if not rows:
            raise HTTPException(404, "Document not found.")
        if rows[0].get("storage_path"):
            sb.delete_objects([rows[0]["storage_path"]])
        sb.delete_document_chunks(user_id, case_id, document_id)
        sb.delete("documents", {"id": document_id, "case_id": case_id, "user_id": uid})
    else:
        with _lock, sqlite3.connect(DB_PATH) as db:
            row = db.execute(
                "SELECT stored_name FROM case_documents WHERE id=? AND case_id=? AND user_id=?",
                (document_id, case_id, user_id),
            ).fetchone()
            if not row:
                raise HTTPException(404, "Document not found.")
            db.execute("DELETE FROM document_chunks WHERE document_id=? AND case_id=? AND user_id=?", (document_id, case_id, user_id))
            db.execute("DELETE FROM document_pages WHERE document_id=? AND case_id=? AND user_id=?", (document_id, case_id, user_id))
            db.execute("DELETE FROM case_documents WHERE id=? AND case_id=? AND user_id=?", (document_id, case_id, user_id))
            db.commit()
        try:
            (FILES_ROOT / str(user_id) / case_id / row[0]).unlink(missing_ok=True)
        except OSError:
            pass
    try:
        from private_case_index import remove_document_from_index
        remove_document_from_index(user_id, case_id, document_id)
    except Exception:
        pass
