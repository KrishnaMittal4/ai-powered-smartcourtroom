"""Persistence & Human Review Store for Evidence Authenticity & Integrity."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import supabase_repository as sb
from case_workspace import DB_PATH


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _owned_case_id(user_id: str, case_id: str) -> str:
    rows = sb.select("cases", {"id": case_id, "user_id": user_id}, limit=1)
    if not rows:
        raise ValueError("Case not found or not owned by this user.")
    return rows[0]["id"]


def _make_case_id_nullable(db: sqlite3.Connection, table: str) -> None:
    columns = db.execute(f"PRAGMA table_info({table})").fetchall()
    case_column = next((column for column in columns if column[1] == "case_id"), None)
    if not case_column or not case_column[3]:
        return

    schema_row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    if not schema_row or not schema_row[0]:
        raise RuntimeError(f"Unable to migrate {table}: table definition is missing.")

    temporary_table = f"{table}_nullable_{uuid.uuid4().hex}"
    schema = schema_row[0]
    schema = schema.replace(f"CREATE TABLE IF NOT EXISTS {table}", f"CREATE TABLE {temporary_table}", 1)
    schema = schema.replace(f"CREATE TABLE {table}", f"CREATE TABLE {temporary_table}", 1)
    schema = schema.replace("case_id TEXT NOT NULL", "case_id TEXT", 1)
    if schema == schema_row[0]:
        raise RuntimeError(f"Unable to migrate {table}: case_id nullability was not found.")

    db.execute(schema)
    names = [column[1] for column in columns]
    quoted_names = ", ".join(f'"{name}"' for name in names)
    select_names = ", ".join(
        "CASE WHEN case_id='standalone' THEN NULL ELSE case_id END" if name == "case_id" else f'"{name}"'
        for name in names
    )
    db.execute(
        f'INSERT INTO "{temporary_table}" ({quoted_names}) '
        f'SELECT {select_names} FROM "{table}"'
    )
    db.execute(f'DROP TABLE "{table}"')
    db.execute(f'ALTER TABLE "{temporary_table}" RENAME TO "{table}"')


def init_authenticity_db() -> None:
    if sb.enabled():
        if not sb.configured():
            raise RuntimeError("LEXAI_STORAGE_BACKEND=supabase but Supabase server credentials are missing.")
        return
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_authenticity_analysis (
                id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL,
                case_id TEXT,
                user_id TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                analysis_version TEXT NOT NULL,
                integrity_status TEXT NOT NULL,
                provenance_status TEXT NOT NULL,
                metadata_status TEXT NOT NULL,
                synthetic_signal TEXT NOT NULL,
                manipulation_signal TEXT NOT NULL,
                corroboration_status TEXT NOT NULL,
                timeline_status TEXT NOT NULL,
                overall_review_status TEXT NOT NULL,
                findings_json TEXT NOT NULL,
                limitations_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_evd_auth_cache ON evidence_authenticity_analysis(case_id, evidence_id, sha256, analysis_version)"
        )
        existing = {row[1] for row in db.execute("PRAGMA table_info(evidence_authenticity_analysis)").fetchall()}
        for col, col_type in {
            "original_sha256": "TEXT",
            "current_sha256": "TEXT",
            "source_type": "TEXT NOT NULL DEFAULT 'CASE_MANAGED'",
            "software_version": "TEXT",
            "findings_json": "TEXT NOT NULL DEFAULT '{}'",
        }.items():
            if col not in existing:
                db.execute(f"ALTER TABLE evidence_authenticity_analysis ADD COLUMN {col} {col_type}")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_review (
                id TEXT PRIMARY KEY,
                analysis_id TEXT NOT NULL,
                evidence_id TEXT NOT NULL,
                case_id TEXT,
                reviewer_user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                note TEXT DEFAULT '',
                review_snapshot_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        review_columns = {row[1] for row in db.execute("PRAGMA table_info(evidence_review)").fetchall()}
        if "review_snapshot_json" not in review_columns:
            db.execute("ALTER TABLE evidence_review ADD COLUMN review_snapshot_json TEXT NOT NULL DEFAULT '{}'")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS human_correction_dataset (
                id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL,
                case_id TEXT,
                ai_assessment TEXT NOT NULL,
                reviewer_action TEXT NOT NULL,
                reason TEXT DEFAULT '',
                analysis_version TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_identity (
                evidence_id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                case_id TEXT,
                user_id TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                validated_mime_type TEXT,
                file_size INTEGER NOT NULL DEFAULT 0,
                original_sha256 TEXT NOT NULL,
                upload_timestamp TEXT NOT NULL,
                uploader_id TEXT NOT NULL,
                storage_reference TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_custody_event (
                event_id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL,
                case_id TEXT,
                user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                analysis_version TEXT,
                details_json TEXT NOT NULL DEFAULT '{}'
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_evd_custody_evidence ON evidence_custody_event(evidence_id, timestamp)"
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS standalone_evidence_analysis (
                id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL UNIQUE,
                user_id TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                analysis_version TEXT NOT NULL,
                findings_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_standalone_owner ON standalone_evidence_analysis(user_id, evidence_id)"
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_report (
                report_id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL,
                analysis_id TEXT,
                case_id TEXT,
                user_id TEXT NOT NULL,
                report_format TEXT NOT NULL,
                report_sha256 TEXT NOT NULL,
                signing_status TEXT NOT NULL DEFAULT 'UNSIGNED',
                generated_at TEXT NOT NULL
            )
            """
        )
        _make_case_id_nullable(db, "evidence_authenticity_analysis")
        _make_case_id_nullable(db, "evidence_review")
        _make_case_id_nullable(db, "human_correction_dataset")
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_evd_auth_cache "
            "ON evidence_authenticity_analysis(case_id, evidence_id, sha256, analysis_version)"
        )


def ensure_evidence_identity(
    user_id: Any,
    evidence_id: str,
    original_sha256: str,
    *,
    source_type: str = "CASE_MANAGED",
    case_id: Optional[str] = None,
    original_filename: str = "",
    validated_mime_type: Optional[str] = None,
    file_size: int = 0,
    uploader_id: Optional[str] = None,
    storage_reference: str = "",
) -> Dict[str, Any]:
    """Create EvidenceIdentity once. Existing identity fields are never overwritten."""
    now = _iso_now()
    identity = {
        "evidence_id": evidence_id,
        "source_type": source_type,
        "case_id": case_id,
        "user_id": str(user_id),
        "original_filename": original_filename,
        "validated_mime_type": validated_mime_type,
        "file_size": int(file_size),
        "original_sha256": original_sha256,
        "upload_timestamp": now,
        "uploader_id": str(uploader_id or user_id),
        "storage_reference": storage_reference,
        "created_at": now,
    }
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select("evidence_identity", {"evidence_id": evidence_id, "user_id": uid}, limit=1)
        if rows:
            return rows[0]
        identity["user_id"] = uid
        if case_id:
            identity["case_id"] = _owned_case_id(uid, case_id)
        return sb.insert("evidence_identity", identity, upsert=False)[0]
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT OR IGNORE INTO evidence_identity (
                evidence_id, source_type, case_id, user_id, original_filename,
                validated_mime_type, file_size, original_sha256, upload_timestamp,
                uploader_id, storage_reference, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                evidence_id, source_type, case_id, str(user_id), original_filename,
                validated_mime_type, int(file_size), original_sha256, now,
                str(uploader_id or user_id), storage_reference, now,
            ),
        )
        db.commit()
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM evidence_identity WHERE evidence_id=? AND user_id=?",
            (evidence_id, str(user_id)),
        ).fetchone()
    return dict(row) if row else identity


def append_custody_event(
    user_id: Any,
    evidence_id: str,
    event_type: str,
    *,
    case_id: Optional[str] = None,
    analysis_version: Optional[str] = None,
    actor_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    init_authenticity_db()
    now = _iso_now()
    event = {
        "event_id": str(uuid.uuid4()),
        "evidence_id": evidence_id,
        "case_id": case_id,
        "user_id": str(user_id),
        "event_type": event_type,
        "timestamp": now,
        "actor_id": str(actor_id or user_id),
        "analysis_version": analysis_version,
        "details_json": json.dumps(details or {}),
    }
    if sb.enabled():
        event["user_id"] = sb.user_uuid(user_id)
        if case_id:
            event["case_id"] = _owned_case_id(event["user_id"], case_id)
        event["details_json"] = details or {}
        rows = sb.insert("evidence_custody_event", event)
        return rows[0] if rows else event
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT INTO evidence_custody_event (
                event_id, evidence_id, case_id, user_id, event_type, timestamp,
                actor_id, analysis_version, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"], evidence_id, case_id, str(user_id), event_type, now,
                str(actor_id or user_id), analysis_version, event["details_json"],
            ),
        )
        db.commit()
    event["details"] = details or {}
    event.pop("details_json", None)
    return event


def get_cached_analysis(
    user_id: Any,
    case_id: str,
    evidence_id: str,
    sha256: str,
    analysis_version: str,
) -> Optional[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "evidence_authenticity_analysis",
            {"user_id": uid, "case_id": case_id, "evidence_id": evidence_id, "sha256": sha256, "analysis_version": analysis_version},
            order="updated_at.desc",
            limit=1,
        )
        if not rows:
            return None
        row = rows[0]
        data = dict(row.get("findings") or row.get("findings_json") or {})
        data["analysis_id"] = row["id"]
        data["cached"] = True
        data["reviews"] = list_reviews(user_id, case_id, evidence_id)
        return data
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """
            SELECT * FROM evidence_authenticity_analysis
            WHERE user_id = ? AND case_id = ? AND evidence_id = ? AND sha256 = ? AND analysis_version = ?
            ORDER BY updated_at DESC LIMIT 1
            """,
            (str(user_id), case_id, evidence_id, sha256, analysis_version),
        ).fetchone()
    if not row:
        return None
    data = json.loads(row["findings_json"])
    data["analysis_id"] = row["id"]
    data["cached"] = True
    return data


def save_analysis(user_id: Any, case_id: str, result: Dict[str, Any]) -> str:
    init_authenticity_db()
    analysis_id = result.get("analysis_id") or str(uuid.uuid4())
    now = _iso_now()
    ensure_evidence_identity(
        user_id,
        result["evidence_id"],
        result.get("original_sha256") or result["sha256"],
        source_type=result.get("source_type", "CASE_MANAGED"),
        case_id=None if case_id == "standalone" else case_id,
        original_filename=result.get("filename", ""),
        validated_mime_type=result.get("mime_type"),
        file_size=result.get("file_size", 0),
        storage_reference=result.get("storage_reference", ""),
    )
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        row = {
            "id": analysis_id,
            "evidence_id": result["evidence_id"],
            "case_id": None if case_id == "standalone" else case_id,
            "user_id": uid,
            "sha256": result["sha256"],
            "analysis_version": result["analysis_version"],
            "integrity_status": result["integrity"],
            "provenance_status": result["provenance"],
            "metadata_status": result["metadata"],
            "synthetic_signal": result["synthetic_content_signal"],
            "manipulation_signal": result["manipulation_signal"],
            "corroboration_status": result["cross_document_corroboration"],
            "timeline_status": result["timeline_consistency"],
            "overall_review_status": result["overall_review_status"],
            "findings": result,
            "limitations": result.get("limitations") or [],
            "created_at": now,
            "updated_at": now,
        }
        if case_id != "standalone":
            row["case_id"] = _owned_case_id(uid, case_id)
        sb.insert("evidence_authenticity_analysis", row)
        append_custody_event(
            user_id, result["evidence_id"], "FORENSIC_ANALYSIS_COMPLETED",
            case_id=None if case_id == "standalone" else case_id,
            analysis_version=result["analysis_version"],
            details={"integrity_status": result["integrity"], "overall_review_status": result["overall_review_status"]},
        )
        return analysis_id
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT INTO evidence_authenticity_analysis (
                id, evidence_id, case_id, user_id, sha256, analysis_version,
                integrity_status, provenance_status, metadata_status,
                synthetic_signal, manipulation_signal, corroboration_status,
                timeline_status, overall_review_status, findings_json, limitations_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                result["evidence_id"],
                None if case_id == "standalone" else case_id,
                str(user_id),
                result["sha256"],
                result["analysis_version"],
                result["integrity"],
                result["provenance"],
                result["metadata"],
                result["synthetic_content_signal"],
                result["manipulation_signal"],
                result["cross_document_corroboration"],
                result["timeline_consistency"],
                result["overall_review_status"],
                json.dumps(result),
                json.dumps(result.get("limitations") or []),
                now,
                now,
            ),
        )
        db.commit()
    append_custody_event(
        user_id, result["evidence_id"], "FORENSIC_ANALYSIS_COMPLETED",
        case_id=None if case_id == "standalone" else case_id,
        analysis_version=result["analysis_version"],
        details={"integrity_status": result["integrity"], "overall_review_status": result["overall_review_status"]},
    )
    return analysis_id


def get_latest_analysis(user_id: Any, case_id: str, evidence_id: str) -> Optional[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "evidence_authenticity_analysis",
            {
                "user_id": uid,
                "case_id": None if case_id == "standalone" else case_id,
                "evidence_id": evidence_id,
            },
            order="updated_at.desc",
            limit=1,
        )
        if not rows:
            return None
        data = dict(rows[0].get("findings") or {})
        data["analysis_id"] = rows[0]["id"]
        data["reviews"] = list_reviews(user_id, case_id, evidence_id)
        return data
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        if case_id == "standalone":
            row = db.execute(
                """
                SELECT * FROM evidence_authenticity_analysis
                WHERE user_id = ? AND case_id IS NULL AND evidence_id = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (str(user_id), evidence_id),
            ).fetchone()
        else:
            row = db.execute(
                """
                SELECT * FROM evidence_authenticity_analysis
                WHERE user_id = ? AND case_id = ? AND evidence_id = ?
                ORDER BY updated_at DESC LIMIT 1
                """,
                (str(user_id), case_id, evidence_id),
            ).fetchone()
    if not row:
        return None
    data = json.loads(row["findings_json"])
    data["analysis_id"] = row["id"]
    data["reviews"] = list_reviews(user_id, case_id, evidence_id)
    return data


def get_analysis_by_id(user_id: Any, analysis_id: str) -> Optional[Dict[str, Any]]:
    """Return one exact immutable analysis snapshot for historical review context."""
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "evidence_authenticity_analysis",
            {"id": analysis_id, "user_id": uid},
            limit=1,
        )
        if not rows:
            return None
        data = dict(rows[0].get("findings") or {})
        data["analysis_id"] = rows[0]["id"]
        return data
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT findings_json FROM evidence_authenticity_analysis WHERE id=? AND user_id=?",
            (analysis_id, str(user_id)),
        ).fetchone()
    if not row:
        return None
    data = json.loads(row["findings_json"])
    data["analysis_id"] = analysis_id
    return data


def save_review(
    user_id: Any,
    case_id: str,
    evidence_id: str,
    analysis_id: str,
    action: str,
    note: str = "",
    ai_assessment: str = "INCONCLUSIVE",
    analysis_version: str = "1.0.0",
) -> Dict[str, Any]:
    init_authenticity_db()
    rev_id = str(uuid.uuid4())
    now = _iso_now()
    analysis_snapshot = get_analysis_by_id(user_id, analysis_id)
    if analysis_snapshot:
        review_snapshot = analysis_snapshot
    else:
        review_snapshot = {
            "analysis_id": analysis_id,
            "analysis_version": analysis_version,
            "overall_review_status": ai_assessment,
            "integrity": "UNAVAILABLE",
            "provenance": "UNAVAILABLE",
            "metadata": "UNAVAILABLE",
            "pixel_synthetic_signal": {"executed": False, "signal": "INCONCLUSIVE"},
            "pretrained_ml_signal": {"executed": False, "signal": "INCONCLUSIVE"},
            "manipulation_signal": "INCONCLUSIVE",
            "detector_agreement": {"status": "INSUFFICIENT_SIGNALS"},
            "reasons": [],
            "limitations": [],
        }
    snapshot_json = json.dumps(review_snapshot, sort_keys=True)
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        if case_id != "standalone":
            _owned_case_id(uid, case_id)
        sb.insert("evidence_review", {
            "id": rev_id,
            "analysis_id": analysis_id,
            "evidence_id": evidence_id,
            "case_id": None if case_id == "standalone" else case_id,
            "reviewer_user_id": uid,
            "action": action,
            "note": note,
            "review_snapshot": review_snapshot,
            "created_at": now,
        })
        if action in {"DISMISS_CONCERN", "CONFIRM_CONCERN"}:
            sb.insert("human_correction_dataset", {
                "id": str(uuid.uuid4()),
                "evidence_id": evidence_id,
                "case_id": None if case_id == "standalone" else case_id,
                "ai_assessment": ai_assessment,
                "reviewer_action": action,
                "reason": note,
                "analysis_version": analysis_version,
                "created_at": now,
            })
        append_custody_event(
            user_id, evidence_id,
            "CONCERN_DISMISSED" if action == "DISMISS_CONCERN"
            else "CONCERN_CONFIRMED" if action == "CONFIRM_CONCERN"
            else "HUMAN_REVIEWED",
            case_id=None if case_id == "standalone" else case_id,
            analysis_version=analysis_version,
            details={"action": action, "note": note, "analysis_id": analysis_id, "ai_assessment": ai_assessment},
        )
        return {
            "id": rev_id,
            "analysis_id": analysis_id,
            "evidence_id": evidence_id,
            "reviewer_user_id": str(user_id),
            "action": action,
            "note": note,
            "created_at": now,
        }
    stored_case_id = None if case_id == "standalone" else case_id
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT INTO evidence_review (
                id, analysis_id, evidence_id, case_id, reviewer_user_id,
                action, note, review_snapshot_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rev_id, analysis_id, evidence_id, stored_case_id, str(user_id),
                action, note, snapshot_json, now,
            ),
        )
        if action in {"DISMISS_CONCERN", "CONFIRM_CONCERN"}:
            db.execute(
                """
                INSERT INTO human_correction_dataset (id, evidence_id, case_id, ai_assessment, reviewer_action, reason, analysis_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), evidence_id, stored_case_id, ai_assessment, action, note, analysis_version, now),
            )
        db.commit()
    append_custody_event(
        user_id, evidence_id,
        "CONCERN_DISMISSED" if action == "DISMISS_CONCERN"
        else "CONCERN_CONFIRMED" if action == "CONFIRM_CONCERN"
        else "HUMAN_REVIEWED",
        case_id=None if case_id == "standalone" else case_id,
        analysis_version=analysis_version,
        details={"action": action, "note": note, "analysis_id": analysis_id, "ai_assessment": ai_assessment},
    )
    return {
        "id": rev_id,
        "analysis_id": analysis_id,
        "evidence_id": evidence_id,
        "reviewer_user_id": str(user_id),
        "action": action,
        "note": note,
        "created_at": now,
    }


def list_reviews(user_id: Any, case_id: str, evidence_id: str) -> List[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        filters = {
            "evidence_id": evidence_id,
            "reviewer_user_id": uid,
            "case_id": None if case_id == "standalone" else case_id,
        }
        rows = sb.select("evidence_review", filters, order="created_at.desc")
        return [dict(r) for r in rows]
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        if case_id == "standalone":
            rows = db.execute(
                """
                SELECT id, analysis_id, evidence_id, reviewer_user_id, action, note,
                       review_snapshot_json, created_at
                FROM evidence_review
                WHERE case_id IS NULL AND evidence_id = ? AND reviewer_user_id = ?
                ORDER BY created_at DESC
                """,
                (evidence_id, str(user_id)),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT id, analysis_id, evidence_id, reviewer_user_id, action, note,
                       review_snapshot_json, created_at
                FROM evidence_review
                WHERE case_id = ? AND evidence_id = ? AND reviewer_user_id = ?
                ORDER BY created_at DESC
                """,
                (case_id, evidence_id, str(user_id)),
            ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        try:
            item["review_snapshot"] = json.loads(item.pop("review_snapshot_json", "{}") or "{}")
        except Exception:
            item["review_snapshot"] = {}
        results.append(item)
    return results


def save_standalone_analysis(user_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    """Persist an authenticated standalone snapshot without asserting a case."""
    init_authenticity_db()
    result = dict(result)
    analysis_id = save_analysis(user_id, "standalone", result)
    result["analysis_id"] = analysis_id
    now = _iso_now()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        sb.insert("standalone_evidence_analysis", {
            "id": analysis_id,
            "evidence_id": result["evidence_id"],
            "user_id": uid,
            "sha256": result["sha256"],
            "analysis_version": result["analysis_version"],
            "findings": result,
            "created_at": now,
            "updated_at": now,
        })
    else:
        with sqlite3.connect(DB_PATH) as db:
            db.execute(
                """
                INSERT INTO standalone_evidence_analysis (
                    id, evidence_id, user_id, sha256, analysis_version, findings_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id, result["evidence_id"], str(user_id), result["sha256"],
                    result["analysis_version"], json.dumps(result), now, now,
                ),
            )
            db.commit()
    result["reviews"] = []
    return result


def get_standalone_analysis(user_id: Any, evidence_id: str) -> Optional[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "standalone_evidence_analysis",
            {"user_id": uid, "evidence_id": evidence_id},
            order="updated_at.desc",
            limit=1,
        )
        if not rows:
            return None
        data = dict(rows[0].get("findings") or {})
        data["analysis_id"] = rows[0]["id"]
        data["reviews"] = list_standalone_reviews(user_id, evidence_id)
        return data
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """
            SELECT * FROM standalone_evidence_analysis
            WHERE user_id=? AND evidence_id=?
            ORDER BY updated_at DESC LIMIT 1
            """,
            (str(user_id), evidence_id),
        ).fetchone()
    if not row:
        return None
    data = json.loads(row["findings_json"])
    data["analysis_id"] = row["id"]
    data["reviews"] = list_standalone_reviews(user_id, evidence_id)
    return data


def list_standalone_reviews(user_id: Any, evidence_id: str) -> List[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        rows = sb.select(
            "evidence_review",
            {"evidence_id": evidence_id, "reviewer_user_id": uid, "case_id": None},
            order="created_at.desc",
        )
        return [dict(r) for r in rows]
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT id, analysis_id, evidence_id, reviewer_user_id, action, note,
                   review_snapshot_json, created_at
            FROM evidence_review
            WHERE case_id IS NULL AND evidence_id=? AND reviewer_user_id=?
            ORDER BY created_at DESC
            """,
            (evidence_id, str(user_id)),
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        try:
            item["review_snapshot"] = json.loads(item.pop("review_snapshot_json", "{}") or "{}")
        except Exception:
            item["review_snapshot"] = {}
        results.append(item)
    return results


def list_custody_events(
    user_id: Any,
    evidence_id: str,
    *,
    case_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    init_authenticity_db()
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        filters = {"evidence_id": evidence_id, "user_id": uid, "case_id": case_id}
        rows = sb.select("evidence_custody_event", filters, order="timestamp.asc")
        return [dict(r) for r in rows]
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        if case_id:
            rows = db.execute(
                """
                SELECT * FROM evidence_custody_event
                WHERE evidence_id=? AND user_id=? AND case_id=?
                ORDER BY timestamp ASC
                """,
                (evidence_id, str(user_id), case_id),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT * FROM evidence_custody_event
                WHERE evidence_id=? AND user_id=? AND case_id IS NULL
                ORDER BY timestamp ASC
                """,
                (evidence_id, str(user_id)),
            ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        try:
            item["details"] = json.loads(item.pop("details_json", "{}") or "{}")
        except Exception:
            item["details"] = {}
        result.append(item)
    return result


def save_audit_report(
    user_id: Any,
    *,
    report_id: str,
    evidence_id: str,
    analysis_id: Optional[str],
    case_id: Optional[str],
    report_format: str,
    report_sha256: str,
    signing_status: str = "UNSIGNED",
    generated_at: Optional[str] = None,
) -> Dict[str, Any]:
    init_authenticity_db()
    generated_at = generated_at or _iso_now()
    record = {
        "report_id": report_id,
        "evidence_id": evidence_id,
        "analysis_id": analysis_id,
        "case_id": None if case_id == "standalone" else case_id,
        "user_id": str(user_id),
        "report_format": report_format,
        "report_sha256": report_sha256,
        "signing_status": signing_status,
        "generated_at": generated_at,
    }
    if sb.enabled():
        uid = sb.user_uuid(user_id)
        record["user_id"] = uid
        if record["case_id"]:
            record["case_id"] = _owned_case_id(uid, record["case_id"])
        sb.insert("audit_report", record)
        return record
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT OR REPLACE INTO audit_report (
                report_id, evidence_id, analysis_id, case_id, user_id,
                report_format, report_sha256, signing_status, generated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id, evidence_id, analysis_id, record["case_id"], str(user_id),
                report_format, report_sha256, signing_status, generated_at,
            ),
        )
        db.commit()
    return record
