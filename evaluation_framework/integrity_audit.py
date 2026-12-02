"""
Phase 3: Benchmark Integrity Audit.
Validates canonical IDs, document/chunk existence, duplicate IDs,
page numbers, and public/private isolation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from evaluation_framework.corpus_manager import EVAL_DATA_DIR, load_corpus
from evaluation_framework.id_schema import get_document_id, normalize_query
from evaluation_framework.query_generator import load_frozen_queries


def audit_benchmark_integrity(
    eval_dir: Path = EVAL_DATA_DIR,
    md_path: Path = Path("BENCHMARK_INTEGRITY_REPORT.md"),
) -> Dict[str, Any]:
    docs, chunks = load_corpus(eval_dir)
    queries = load_frozen_queries(eval_dir=eval_dir) if "eval_dir" in load_frozen_queries.__code__.co_varnames else load_frozen_queries()

    doc_ids = {get_document_id(d) for d in docs if get_document_id(d)}
    chunk_ids = {str(c.get("chunk_id", "")) for c in chunks if c.get("chunk_id")}

    seen_qids = set()
    duplicate_qids: List[str] = []
    missing_docs: List[str] = []
    orphan_chunks: List[str] = []
    invalid_pages: List[str] = []
    private_leakage: List[str] = []

    for raw_q in queries:
        q = normalize_query(raw_q)
        qid = q["query_id"]
        if not qid or qid in seen_qids:
            duplicate_qids.append(qid or "<empty>")
        seen_qids.add(qid)

        for did in q["relevant_document_ids"]:
            if did not in doc_ids:
                missing_docs.append(f"{qid}:{did}")
        for cid in q["relevant_chunk_ids"]:
            if cid not in chunk_ids:
                orphan_chunks.append(f"{qid}:{cid}")
        for p in q.get("page_numbers") or []:
            if not isinstance(p, int) or p < 1:
                invalid_pages.append(f"{qid}:{p}")
        sf = str(q.get("source_file", "")).lower()
        if "cases_storage" in sf or "private" in sf:
            private_leakage.append(qid)

    severe_errors = len(duplicate_qids) + len(missing_docs) + len(orphan_chunks) + len(private_leakage)
    report = {
        "status": "PASS" if severe_errors == 0 else "FAIL",
        "total_documents": len(docs),
        "total_chunks": len(chunks),
        "total_queries": len(queries),
        "duplicate_query_ids": duplicate_qids[:20],
        "missing_document_refs": missing_docs[:20],
        "orphan_chunk_refs": orphan_chunks[:20],
        "invalid_page_numbers": invalid_pages[:20],
        "private_leakage_refs": private_leakage[:20],
        "severe_error_count": severe_errors,
    }

    (eval_dir / "benchmark_integrity.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_lines = [
        "# BENCHMARK INTEGRITY REPORT",
        "",
        f"- **Status:** `{report['status']}`",
        f"- **Documents:** {report['total_documents']}",
        f"- **Chunks:** {report['total_chunks']}",
        f"- **Queries:** {report['total_queries']}",
        f"- **Duplicate Query IDs:** {len(duplicate_qids)}",
        f"- **Missing Document Refs:** {len(missing_docs)}",
        f"- **Orphan Chunk Refs:** {len(orphan_chunks)}",
        f"- **Invalid Page Numbers:** {len(invalid_pages)}",
        f"- **Private Leakage Refs:** {len(private_leakage)}",
    ]
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report
