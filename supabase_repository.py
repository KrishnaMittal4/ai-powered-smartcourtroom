"""Server-side Supabase persistence for LEXAI with connection pooling & async support.

Uses Supabase PostgREST + Storage HTTP APIs via a shared httpx.Client /
httpx.AsyncClient with connection pooling, timeouts, and exponential backoff
for transient network/5xx/429 errors.
No Supabase credential is ever sent to the browser or logged.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import tempfile
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import HTTPException

logger = logging.getLogger("supabase_repository")

_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_sync_client: Optional[httpx.Client] = None
_async_client: Optional[httpx.AsyncClient] = None
_client_lock = threading.Lock()
_user_uuid_cache: dict[str, str] = {}
_user_uuid_lock = threading.Lock()


def enabled() -> bool:
    return os.getenv("LEXAI_STORAGE_BACKEND", "local").lower() == "supabase"


def configured() -> bool:
    return bool(
        os.getenv("SUPABASE_URL")
        and (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SECRET_KEY"))
    )


def _base() -> str:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    if not url:
        raise RuntimeError("SUPABASE_URL is not configured")
    return url


def _key() -> str:
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SECRET_KEY") or ""
    if not key:
        raise RuntimeError("Supabase server secret is not configured")
    return key


def _headers(extra: Optional[dict[str, str]] = None) -> dict[str, str]:
    key = _key()
    h = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if extra:
        h.update(extra)
    return h


def _get_sync_client() -> httpx.Client:
    global _sync_client
    if _sync_client is not None and not _sync_client.is_closed:
        return _sync_client
    with _client_lock:
        if _sync_client is None or _sync_client.is_closed:
            _sync_client = httpx.Client(
                limits=httpx.Limits(max_connections=30, max_keepalive_connections=15),
                timeout=httpx.Timeout(30.0, connect=5.0),
                http2=False,
            )
        return _sync_client


def _get_async_client() -> httpx.AsyncClient:
    global _async_client
    if _async_client is not None and not _async_client.is_closed:
        return _async_client
    with _client_lock:
        if _async_client is None or _async_client.is_closed:
            _async_client = httpx.AsyncClient(
                limits=httpx.Limits(max_connections=40, max_keepalive_connections=20),
                timeout=httpx.Timeout(30.0, connect=5.0),
                http2=False,
            )
        return _async_client


async def aclose_clients() -> None:
    """Close shared httpx clients cleanly on shutdown."""
    global _sync_client, _async_client
    if _sync_client is not None and not _sync_client.is_closed:
        _sync_client.close()
        _sync_client = None
    if _async_client is not None and not _async_client.is_closed:
        await _async_client.aclose()
        _async_client = None


def _parse_response(resp: httpx.Response, method: str) -> Any:
    if resp.status_code >= 400:
        detail = resp.text[:1200]
        raise RuntimeError(f"Supabase {method} failed ({resp.status_code}): {detail}")
    raw = resp.content
    if not raw:
        return None
    ctype = resp.headers.get("content-type", "")
    if "json" in ctype:
        return resp.json()
    return raw


def _request(method: str, url: str, data: Any = None, headers: Optional[dict[str, str]] = None, timeout: float = 30.0, retries: int = 3) -> Any:
    client = _get_sync_client()
    content: Optional[bytes] = None
    if data is not None:
        content = bytes(data) if isinstance(data, (bytes, bytearray)) else json.dumps(data).encode("utf-8")
    req_headers = headers or _headers()
    last_exc: Optional[Exception] = None

    for attempt in range(retries):
        try:
            resp = client.request(method, url, content=content, headers=req_headers, timeout=timeout)
            if resp.status_code in _TRANSIENT_STATUS and attempt < retries - 1:
                time.sleep((2 ** attempt) * 0.3 + random.uniform(0.0, 0.15))
                continue
            return _parse_response(resp, method)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < retries - 1:
                time.sleep((2 ** attempt) * 0.3 + random.uniform(0.0, 0.15))
                continue
            raise RuntimeError(f"Supabase {method} network error: {exc}") from exc
    if last_exc:
        raise last_exc
    return None


async def _arequest(method: str, url: str, data: Any = None, headers: Optional[dict[str, str]] = None, timeout: float = 30.0, retries: int = 3) -> Any:
    client = _get_async_client()
    content: Optional[bytes] = None
    if data is not None:
        content = bytes(data) if isinstance(data, (bytes, bytearray)) else json.dumps(data).encode("utf-8")
    req_headers = headers or _headers()
    last_exc: Optional[Exception] = None

    for attempt in range(retries):
        try:
            resp = await client.request(method, url, content=content, headers=req_headers, timeout=timeout)
            if resp.status_code in _TRANSIENT_STATUS and attempt < retries - 1:
                await asyncio.sleep((2 ** attempt) * 0.3 + random.uniform(0.0, 0.15))
                continue
            return _parse_response(resp, method)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < retries - 1:
                await asyncio.sleep((2 ** attempt) * 0.3 + random.uniform(0.0, 0.15))
                continue
            raise RuntimeError(f"Supabase {method} network error: {exc}") from exc
    if last_exc:
        raise last_exc
    return None


def _rest(table: str, query: str = "") -> str:
    return f"{_base()}/rest/v1/{table}{('?' + query) if query else ''}"


def _eq(value: Any) -> str:
    if value is None:
        return "is.null"
    return urllib.parse.quote(f"eq.{value}", safe="")


def select(table: str, filters: Optional[dict[str, Any]] = None, columns: str = "*", order: Optional[str] = None, limit: Optional[int] = None) -> list[dict]:
    parts = [f"select={urllib.parse.quote(columns, safe='*,()')}"]
    for k, v in (filters or {}).items():
        parts.append(f"{urllib.parse.quote(k)}={_eq(v)}")
    if order:
        parts.append(f"order={urllib.parse.quote(order, safe='.,')}")
    if limit:
        parts.append(f"limit={int(limit)}")
    return _request("GET", _rest(table, "&".join(parts))) or []


async def aselect(table: str, filters: Optional[dict[str, Any]] = None, columns: str = "*", order: Optional[str] = None, limit: Optional[int] = None) -> list[dict]:
    parts = [f"select={urllib.parse.quote(columns, safe='*,()')}"]
    for k, v in (filters or {}).items():
        parts.append(f"{urllib.parse.quote(k)}={_eq(v)}")
    if order:
        parts.append(f"order={urllib.parse.quote(order, safe='.,')}")
    if limit:
        parts.append(f"limit={int(limit)}")
    return await _arequest("GET", _rest(table, "&".join(parts))) or []


def insert(table: str, row: Any, upsert: bool = False, on_conflict: Optional[str] = None) -> list[dict]:
    q = f"on_conflict={urllib.parse.quote(on_conflict)}" if on_conflict else ""
    prefer = "return=representation" + (",resolution=merge-duplicates" if upsert else "")
    return _request("POST", _rest(table, q), row, _headers({"Prefer": prefer})) or []


async def ainsert(table: str, row: Any, upsert: bool = False, on_conflict: Optional[str] = None) -> list[dict]:
    q = f"on_conflict={urllib.parse.quote(on_conflict)}" if on_conflict else ""
    prefer = "return=representation" + (",resolution=merge-duplicates" if upsert else "")
    return await _arequest("POST", _rest(table, q), row, _headers({"Prefer": prefer})) or []


def update(table: str, filters: dict[str, Any], patch: dict[str, Any]) -> list[dict]:
    q = "&".join(f"{urllib.parse.quote(k)}={_eq(v)}" for k, v in filters.items())
    return _request("PATCH", _rest(table, q), patch, _headers({"Prefer": "return=representation"})) or []


async def aupdate(table: str, filters: dict[str, Any], patch: dict[str, Any]) -> list[dict]:
    q = "&".join(f"{urllib.parse.quote(k)}={_eq(v)}" for k, v in filters.items())
    return await _arequest("PATCH", _rest(table, q), patch, _headers({"Prefer": "return=representation"})) or []


def delete(table: str, filters: dict[str, Any]) -> list[dict]:
    q = "&".join(f"{urllib.parse.quote(k)}={_eq(v)}" for k, v in filters.items())
    return _request("DELETE", _rest(table, q), None, _headers({"Prefer": "return=representation"})) or []


async def adelete(table: str, filters: dict[str, Any]) -> list[dict]:
    q = "&".join(f"{urllib.parse.quote(k)}={_eq(v)}" for k, v in filters.items())
    return await _arequest("DELETE", _rest(table, q), None, _headers({"Prefer": "return=representation"})) or []


def storage_bucket() -> str:
    return os.getenv("SUPABASE_STORAGE_BUCKET", "lexai-private")


def upload_object(path: str, data: bytes, content_type: str = "application/pdf") -> Any:
    quoted = urllib.parse.quote(path, safe="/")
    url = f"{_base()}/storage/v1/object/{storage_bucket()}/{quoted}"
    h = _headers({"Content-Type": content_type, "x-upsert": "true"})
    return _request("POST", url, data, h, 60.0)


async def aupload_object(path: str, data: bytes, content_type: str = "application/pdf") -> Any:
    quoted = urllib.parse.quote(path, safe="/")
    url = f"{_base()}/storage/v1/object/{storage_bucket()}/{quoted}"
    h = _headers({"Content-Type": content_type, "x-upsert": "true"})
    return await _arequest("POST", url, data, h, 60.0)


def download_object(path: str) -> bytes:
    quoted = urllib.parse.quote(path, safe="/")
    return _request("GET", f"{_base()}/storage/v1/object/{storage_bucket()}/{quoted}", None, _headers(), 60.0)


def delete_objects(paths: list[str]) -> None:
    if not paths:
        return
    _request("DELETE", f"{_base()}/storage/v1/object/{storage_bucket()}", {"prefixes": list(paths)}, _headers(), 30.0)


def materialize_object(path: str, suffix: str = ".pdf") -> Path:
    root = Path(os.getenv("LEXAI_TEMP_ROOT", tempfile.gettempdir())) / "lexai_supabase_cache"
    root.mkdir(parents=True, exist_ok=True)
    dest = root / f"{uuid.uuid5(uuid.NAMESPACE_URL, path).hex}{suffix}"
    if not dest.exists():
        dest.write_bytes(download_object(path))
    return dest


def ensure_user(external_user_id: Any, email: Optional[str] = None, name: Optional[str] = None) -> dict:
    ext = str(external_user_id)
    rows = select("lexai_users", {"external_user_id": ext}, limit=1)
    if rows:
        patch = {}
        if email and rows[0].get("email") != email:
            patch["email"] = email
        if name and rows[0].get("name") != name:
            patch["name"] = name
        if patch:
            update("lexai_users", {"id": rows[0]["id"]}, patch)
            rows[0].update(patch)
        with _user_uuid_lock:
            _user_uuid_cache[ext] = rows[0]["id"]
        return rows[0]
    row = {"external_user_id": ext, "email": email, "name": name}
    created = insert("lexai_users", row)[0]
    with _user_uuid_lock:
        _user_uuid_cache[ext] = created["id"]
    return created


def user_uuid(external_user_id: Any) -> str:
    ext = str(external_user_id)
    with _user_uuid_lock:
        cached = _user_uuid_cache.get(ext)
    if cached:
        return cached
    rows = select("lexai_users", {"external_user_id": ext}, limit=1)
    if not rows:
        raise HTTPException(401, "User persistence record is missing.")
    uid = rows[0]["id"]
    with _user_uuid_lock:
        _user_uuid_cache[ext] = uid
    return uid


def health() -> dict:
    if not enabled():
        return {"backend": "local", "configured": True}
    if not configured():
        return {"backend": "supabase", "configured": False}
    try:
        select("lexai_users", limit=1)
        return {"backend": "supabase", "configured": True, "reachable": True, "bucket": storage_bucket()}
    except Exception as e:
        return {"backend": "supabase", "configured": True, "reachable": False, "error": str(e)[:240], "bucket": storage_bucket()}


def cache_get(external_user_id: Any, case_id: str, kind: str) -> Optional[dict]:
    uid = user_uuid(external_user_id)
    rows = select("case_runtime_cache", {"user_id": uid, "case_id": case_id, "kind": kind}, limit=1)
    return rows[0] if rows else None


def cache_set(external_user_id: Any, case_id: str, kind: str, fingerprint: str, payload: Any) -> dict:
    uid = user_uuid(external_user_id)
    row = {"user_id": uid, "case_id": case_id, "kind": kind, "fingerprint": fingerprint, "payload": payload}
    rows = insert("case_runtime_cache", row, upsert=True, on_conflict="user_id,case_id,kind")
    return rows[0] if rows else row


def cache_delete_case(external_user_id: Any, case_id: str) -> list[dict]:
    uid = user_uuid(external_user_id)
    return delete("case_runtime_cache", {"user_id": uid, "case_id": case_id})


# ── Targeted Document Page & Chunk Persistence (Incremental) ─────────────────

def upsert_document_pages(external_user_id: Any, case_id: str, document_id: str, pages: list[dict]) -> None:
    """Persist extracted pages for a single document without touching other documents."""
    if not enabled() or not pages:
        return
    uid = user_uuid(external_user_id)
    rows = [
        {
            "user_id": uid,
            "case_id": case_id,
            "document_id": document_id,
            "page_number": int(p.get("page", 1)),
            "text": p.get("text") or "",
            "extraction_method": p.get("extraction_method") or "native",
            "quality_ok": bool(p.get("quality_ok", True)),
        }
        for p in pages
    ]
    for start in range(0, len(rows), 100):
        insert("document_pages", rows[start : start + 100], upsert=True, on_conflict="document_id,page_number")


def get_document_pages(external_user_id: Any, case_id: str, document_id: Optional[str] = None) -> list[dict]:
    if not enabled():
        return []
    uid = user_uuid(external_user_id)
    filters: dict[str, Any] = {"user_id": uid, "case_id": case_id}
    if document_id:
        filters["document_id"] = document_id
    return select("document_pages", filters, order="page_number.asc")


def replace_document_chunks(external_user_id: Any, case_id: str, document_id: str, records: list[dict]) -> None:
    """Replace chunks ONLY for `document_id` — leaves all other documents in the case untouched."""
    if not enabled():
        return
    uid = user_uuid(external_user_id)
    delete("document_chunks", {"user_id": uid, "case_id": case_id, "document_id": document_id})
    rows = []
    for i, r in enumerate(records):
        if r.get("document_id") != document_id:
            continue
        rows.append({
            "user_id": uid,
            "case_id": case_id,
            "document_id": document_id,
            "page_number": r.get("page"),
            "chunk_index": i,
            "text": r.get("raw_text") or r.get("text") or "",
            "case_role": r.get("case_role") or "OTHER",
            "role_confidence": r.get("case_role_confidence"),
            "metadata": {
                "chunk_id": r.get("chunk_id"),
                "source_file": r.get("source_file"),
                "extraction_method": r.get("extraction_method"),
                "quality_ok": r.get("extraction_quality_ok"),
                "document_policy": r.get("document_policy"),
                "legal_role": r.get("legal_role"),
                "legal_role_confidence": r.get("legal_role_confidence"),
            },
        })
    for start in range(0, len(rows), 150):
        _request(
            "POST",
            _rest("document_chunks"),
            rows[start : start + 150],
            _headers({"Prefer": "return=minimal"}),
            60.0,
        )


def delete_document_chunks(external_user_id: Any, case_id: str, document_id: str) -> None:
    if not enabled():
        return
    uid = user_uuid(external_user_id)
    delete("document_chunks", {"user_id": uid, "case_id": case_id, "document_id": document_id})
    try:
        delete("document_pages", {"user_id": uid, "case_id": case_id, "document_id": document_id})
    except Exception:
        pass


def get_case_chunks(external_user_id: Any, case_id: str) -> list[dict]:
    if not enabled():
        return []
    uid = user_uuid(external_user_id)
    return select("document_chunks", {"user_id": uid, "case_id": case_id}, order="chunk_index.asc")


def replace_case_chunks(external_user_id: Any, case_id: str, records: list[dict]) -> None:
    """Persist all private chunks for a case (full rebuild fallback)."""
    if not enabled():
        return
    uid = user_uuid(external_user_id)
    delete("document_chunks", {"user_id": uid, "case_id": case_id})
    rows = []
    for i, r in enumerate(records):
        did = r.get("document_id")
        if not did:
            continue
        rows.append({
            "user_id": uid,
            "case_id": case_id,
            "document_id": did,
            "page_number": r.get("page"),
            "chunk_index": i,
            "text": r.get("raw_text") or r.get("text") or "",
            "case_role": r.get("case_role") or "OTHER",
            "role_confidence": r.get("case_role_confidence"),
            "metadata": {
                "chunk_id": r.get("chunk_id"),
                "source_file": r.get("source_file"),
                "extraction_method": r.get("extraction_method"),
                "quality_ok": r.get("extraction_quality_ok"),
                "document_policy": r.get("document_policy"),
                "legal_role": r.get("legal_role"),
                "legal_role_confidence": r.get("legal_role_confidence"),
            },
        })
    for start in range(0, len(rows), 150):
        _request(
            "POST",
            _rest("document_chunks"),
            rows[start : start + 150],
            _headers({"Prefer": "return=minimal"}),
            60.0,
        )
