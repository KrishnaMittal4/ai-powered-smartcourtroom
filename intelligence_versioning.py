"""Case Intelligence Versioning & Structural Change Tracker (Phase 5).

Persists completed Case Intelligence versions and computes deterministic,
fingerprint-based diffs across:
- claims (new, removed, strengthened, weakened)
- evidence & contradictions (new, resolved)
- timeline events & date changes
- evidence gaps (new, resolved)
- statutory transitions
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional

from case_workspace import DB_PATH, assert_case
import supabase_repository as sb


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").lower())).strip()


def _stable_fp(prefix: str, *parts: Any) -> str:
    joined = "|".join(_norm(str(p or "")) for p in parts)
    return f"{prefix}_{hashlib.sha256(joined.encode('utf-8')).hexdigest()[:12]}"


def init_version_db() -> None:
    if sb.enabled():
        return
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS case_intelligence_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                version_num INTEGER NOT NULL,
                document_fingerprint TEXT NOT NULL,
                payload TEXT NOT NULL,
                diff_summary TEXT,
                created_at INTEGER NOT NULL
            )"""
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_ci_ver_case ON case_intelligence_versions(case_id, user_id, version_num)")
        db.commit()


def _index_claims(intel: Dict[str, Any], gaps: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
    evidence = list(intel.get("evidence") or [])
    gap_list = list((gaps or {}).get("gaps") or [])
    out: Dict[str, Dict[str, Any]] = {}

    for idx, c in enumerate(intel.get("claims") or []):
        if not isinstance(c, dict):
            continue
        txt = str(c.get("claim") or c.get("topic") or "").strip()
        if not txt:
            continue
        fp = _stable_fp("clm", txt[:80])
        toks = set(_norm(txt).split())
        supp_docs = {
            str(e.get("source_file") or "")
            for e in evidence
            if isinstance(e, dict) and (toks & set(_norm(f"{e.get('label', '')} {e.get('summary', '')}").split()))
        }
        supp_docs.discard("")
        claim_gaps = [g for g in gap_list if g.get("claim_id") == f"claim_{idx + 1}"]
        out[fp] = {
            "fp": fp,
            "claim": txt,
            "source_file": c.get("source_file"),
            "page": c.get("page"),
            "support_count": len(supp_docs),
            "gap_severity": claim_gaps[0]["severity"] if claim_gaps else "none",
        }
    return out


def compute_intelligence_diff(
    prev_intel: Optional[Dict[str, Any]],
    curr_intel: Dict[str, Any],
    *,
    prev_gaps: Optional[Dict[str, Any]] = None,
    curr_gaps: Optional[Dict[str, Any]] = None,
    new_document_names: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Compute a deterministic before/after structural diff using stable content fingerprints."""
    if not prev_intel:
        return {
            "has_previous": False,
            "summary_counts": {
                "new_claims": len(curr_intel.get("claims") or []),
                "removed_claims": 0,
                "strengthened_claims": 0,
                "weakened_claims": 0,
                "new_evidence": len(curr_intel.get("evidence") or []),
                "removed_evidence": 0,
                "new_timeline_events": len(curr_intel.get("timeline") or []),
                "removed_timeline_events": 0,
                "new_contradictions": len(curr_intel.get("contradictions") or []),
                "resolved_contradictions": 0,
                "new_gaps": len((curr_gaps or {}).get("gaps") or []),
                "resolved_gaps": 0,
            },
            "details": {},
            "new_documents": new_document_names or [],
        }

    # 1. Claims + Strength changes
    p_claims = _index_claims(prev_intel, prev_gaps)
    c_claims = _index_claims(curr_intel, curr_gaps)
    new_claims = [v for k, v in c_claims.items() if k not in p_claims]
    removed_claims = [v for k, v in p_claims.items() if k not in c_claims]
    strengthened_claims = []
    weakened_claims = []
    sev_rank = {"none": 0, "low": 1, "medium": 2, "high": 3}
    for k, cur in c_claims.items():
        if k not in p_claims:
            continue
        prv = p_claims[k]
        if cur["support_count"] > prv["support_count"] or sev_rank.get(cur["gap_severity"], 0) < sev_rank.get(prv["gap_severity"], 0):
            strengthened_claims.append({"before": prv, "after": cur, "reason": f"Supporting sources changed from {prv['support_count']} to {cur['support_count']}; gap: {prv['gap_severity']} → {cur['gap_severity']}."})
        elif cur["support_count"] < prv["support_count"] or sev_rank.get(cur["gap_severity"], 0) > sev_rank.get(prv["gap_severity"], 0):
            weakened_claims.append({"before": prv, "after": cur, "reason": f"Supporting sources changed from {prv['support_count']} to {cur['support_count']}; gap: {prv['gap_severity']} → {cur['gap_severity']}."})

    # 2. Evidence
    p_ev = {_stable_fp("ev", e.get("label"), e.get("source_file")): e for e in (prev_intel.get("evidence") or []) if isinstance(e, dict)}
    c_ev = {_stable_fp("ev", e.get("label"), e.get("source_file")): e for e in (curr_intel.get("evidence") or []) if isinstance(e, dict)}
    new_ev = [v for k, v in c_ev.items() if k not in p_ev]
    rem_ev = [v for k, v in p_ev.items() if k not in c_ev]

    # 3. Timeline Events
    p_tl = {_stable_fp("tl", e.get("event"), e.get("date")): e for e in (prev_intel.get("timeline") or []) if isinstance(e, dict)}
    c_tl = {_stable_fp("tl", e.get("event"), e.get("date")): e for e in (curr_intel.get("timeline") or []) if isinstance(e, dict)}
    new_tl = [v for k, v in c_tl.items() if k not in p_tl]
    rem_tl = [v for k, v in p_tl.items() if k not in c_tl]

    # 4. Contradictions
    p_con = {_stable_fp("con", c.get("issue"), c.get("statement_a"), c.get("statement_b")): c for c in (prev_intel.get("contradictions") or []) if isinstance(c, dict)}
    c_con = {_stable_fp("con", c.get("issue"), c.get("statement_a"), c.get("statement_b")): c for c in (curr_intel.get("contradictions") or []) if isinstance(c, dict)}
    new_con = [v for k, v in c_con.items() if k not in p_con]
    res_con = [v for k, v in p_con.items() if k not in c_con]

    # 5. Evidence Gaps
    p_gaps = {g.get("gap_id"): g for g in ((prev_gaps or {}).get("gaps") or []) if g.get("gap_id")}
    c_gaps = {g.get("gap_id"): g for g in ((curr_gaps or {}).get("gaps") or []) if g.get("gap_id")}
    new_gaps = [v for k, v in c_gaps.items() if k not in p_gaps]
    res_gaps = [v for k, v in p_gaps.items() if k not in c_gaps]

    return {
        "has_previous": True,
        "new_documents": new_document_names or [],
        "summary_counts": {
            "new_claims": len(new_claims),
            "removed_claims": len(removed_claims),
            "strengthened_claims": len(strengthened_claims),
            "weakened_claims": len(weakened_claims),
            "new_evidence": len(new_ev),
            "removed_evidence": len(rem_ev),
            "new_timeline_events": len(new_tl),
            "removed_timeline_events": len(rem_tl),
            "new_contradictions": len(new_con),
            "resolved_contradictions": len(res_con),
            "new_gaps": len(new_gaps),
            "resolved_gaps": len(res_gaps),
        },
        "details": {
            "new_claims": new_claims,
            "removed_claims": removed_claims,
            "strengthened_claims": strengthened_claims,
            "weakened_claims": weakened_claims,
            "new_evidence": new_ev,
            "removed_evidence": rem_ev,
            "new_timeline_events": new_tl,
            "removed_timeline_events": rem_tl,
            "new_contradictions": new_con,
            "resolved_contradictions": res_con,
            "new_gaps": new_gaps,
            "resolved_gaps": res_gaps,
        },
    }


def record_intelligence_version(
    user_id: Any,
    case_id: str,
    fingerprint: str,
    curr_intel: Dict[str, Any],
    *,
    curr_gaps: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Persist a new Case Intelligence version and compute structural diff against previous version."""
    now = int(time.time())
    if sb.enabled():
        row = sb.cache_get(user_id, case_id, "case_intelligence_history")
        history: List[Dict[str, Any]] = list((row or {}).get("payload") or []) if isinstance((row or {}).get("payload"), list) else []
        prev_entry = history[-1] if history else None
        prev_intel = prev_entry.get("intelligence") if prev_entry else None
        prev_gaps = prev_entry.get("gaps") if prev_entry else None
        diff = compute_intelligence_diff(prev_intel, curr_intel, prev_gaps=prev_gaps, curr_gaps=curr_gaps)
        ver_num = (prev_entry["version_num"] + 1) if prev_entry else 1
        entry = {
            "version_num": ver_num,
            "document_fingerprint": fingerprint,
            "created_at": now,
            "intelligence": curr_intel,
            "gaps": curr_gaps,
            "diff": diff,
        }
        history = (history + [entry])[-10:]  # Keep latest 10 versions bounded
        sb.cache_set(user_id, case_id, "case_intelligence_history", fingerprint, history)
        return {"version_num": ver_num, "diff": diff}

    init_version_db()
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            "SELECT version_num, payload FROM case_intelligence_versions WHERE case_id=? AND user_id=? ORDER BY version_num DESC LIMIT 1",
            (case_id, user_id),
        ).fetchall()
        prev_entry = None
        if rows:
            try:
                prev_entry = {"version_num": rows[0][0], **json.loads(rows[0][1])}
            except Exception:
                prev_entry = None
        prev_intel = prev_entry.get("intelligence") if prev_entry else None
        prev_gaps = prev_entry.get("gaps") if prev_entry else None
        diff = compute_intelligence_diff(prev_intel, curr_intel, prev_gaps=prev_gaps, curr_gaps=curr_gaps)
        ver_num = (prev_entry["version_num"] + 1) if prev_entry else 1
        stored_payload = json.dumps({"intelligence": curr_intel, "gaps": curr_gaps}, ensure_ascii=False)
        db.execute(
            "INSERT INTO case_intelligence_versions (case_id, user_id, version_num, document_fingerprint, payload, diff_summary, created_at) VALUES (?,?,?,?,?,?,?)",
            (case_id, user_id, ver_num, fingerprint, stored_payload, json.dumps(diff, ensure_ascii=False), now),
        )
        db.commit()
    return {"version_num": ver_num, "diff": diff}


def get_intelligence_versions(user_id: Any, case_id: str) -> Dict[str, Any]:
    assert_case(user_id, case_id)
    if sb.enabled():
        row = sb.cache_get(user_id, case_id, "case_intelligence_history")
        history = list((row or {}).get("payload") or []) if isinstance((row or {}).get("payload"), list) else []
        versions = [
            {
                "version_num": h.get("version_num"),
                "document_fingerprint": h.get("document_fingerprint"),
                "created_at": h.get("created_at"),
                "diff": h.get("diff"),
                "provider": (h.get("intelligence") or {}).get("_generation", {}).get("provider"),
                "model": (h.get("intelligence") or {}).get("_generation", {}).get("model"),
            }
            for h in reversed(history)
        ]
        return {"versions": versions, "latest_diff": versions[0]["diff"] if versions else None}

    init_version_db()
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            "SELECT version_num, document_fingerprint, diff_summary, created_at FROM case_intelligence_versions WHERE case_id=? AND user_id=? ORDER BY version_num DESC LIMIT 10",
            (case_id, user_id),
        ).fetchall()
    versions = []
    for r in rows:
        try:
            diff = json.loads(r[2]) if r[2] else None
        except Exception:
            diff = None
        versions.append({"version_num": r[0], "document_fingerprint": r[1], "diff": diff, "created_at": r[3]})
    return {"versions": versions, "latest_diff": versions[0]["diff"] if versions else None}
