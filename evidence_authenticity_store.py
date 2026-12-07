"""Persistence & Human Review Store for Evidence Authenticity & Integrity."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from case_workspace import DB_PATH


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_authenticity_db() -> None:
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_authenticity_analysis (
                id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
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
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_review (
                id TEXT PRIMARY KEY,
                analysis_id TEXT NOT NULL,
                evidence_id TEXT NOT NULL,
                case_id TEXT NOT NULL,
                reviewer_user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )


def get_cached_analysis(
    user_id: Any,
    case_id: str,
    evidence_id: str,
    sha256: str,
    analysis_version: str,
) -> Optional[Dict[str, Any]]:
    init_authenticity_db()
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
                case_id,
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
    return analysis_id


def get_latest_analysis(user_id: Any, case_id: str, evidence_id: str) -> Optional[Dict[str, Any]]:
    init_authenticity_db()
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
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


def save_review(
    user_id: Any,
    case_id: str,
    evidence_id: str,
    analysis_id: str,
    action: str,
    note: str = "",
) -> Dict[str, Any]:
    init_authenticity_db()
    rev_id = str(uuid.uuid4())
    now = _iso_now()
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            INSERT INTO evidence_review (id, analysis_id, evidence_id, case_id, reviewer_user_id, action, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (rev_id, analysis_id, evidence_id, case_id, str(user_id), action, note, now),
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
    with sqlite3.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            """
            SELECT id, analysis_id, evidence_id, reviewer_user_id, action, note, created_at
            FROM evidence_review
            WHERE case_id = ? AND evidence_id = ? AND reviewer_user_id = ?
            ORDER BY created_at DESC
            """,
            (case_id, evidence_id, str(user_id)),
        ).fetchall()
    return [dict(r) for r in rows]
