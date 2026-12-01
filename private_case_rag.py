"""Private per-user/per-case hybrid RAG and legal-intelligence helpers.
Reuses the project's MiniLM + FAISS + BM25/RRF + CrossEncoder stack while
keeping every case index physically isolated from the global judgment index.

Supports:
- Incremental index reuse via private_case_index.py
- Fast Mode (low latency) vs Deep Legal Analysis Mode (broader retrieval + reranking + full verification)
- Safe tenant-isolated query caching (rag_cache.py)
- Streaming responses (ask_case_stream)
- Structured [TIMING] instrumentation without exposing private document text
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Generator, Optional

from fastapi import HTTPException

from case_workspace import assert_case, list_documents, load_document_pages
from citation_verification import verify_answer
from generate_answer import _source_out, build_prompt, generate_answer, generate_answer_stream
from private_case_index import (
    INDEX_ROOT,
    case_paths as _paths,
    ensure_embed_model as _ensure_embed_model,
    get_cached_case_version,
    get_or_build_case_index as get_case_index,
    invalidate_case_index,
    rebuild_case_index as build_case_index,
)
from private_document_intelligence import preferred_private_roles
from private_evidence_verification import verify_private_answer
from rag_cache import get_private_cache, set_private_cache
from rag_pipeline import search

logger = logging.getLogger("private_case_rag")


def _documents(user_id: Any, case_id: str) -> list[dict]:
    """Return owned document descriptors independent of persistence backend."""
    assert_case(user_id, case_id)
    return list_documents(user_id, case_id)


def _page_records(user_id: Any, case_id: str) -> list[dict]:
    """Return chunk records from the prepared index/store without re-extracting PDFs."""
    _, recs = get_case_index(user_id, case_id, None)
    return recs


def _source(p: dict) -> dict:
    x = _source_out(p)
    x["page"] = p.get("page")
    x["scope"] = p.get("source_scope", "private")
    x["document_policy"] = p.get("document_policy")
    x["legal_role"] = p.get("legal_role")
    x["case_role"] = p.get("case_role")
    return x


def _retrieve_case_passages(
    user_id: Any,
    case_id: str,
    question: str,
    mode: str,
    top_k: int,
    analysis_mode: str,
    embed_model: Any,
    reranker: Any,
    global_index: Any = None,
    global_records: Optional[list[dict]] = None,
) -> tuple[list[dict], list[dict], dict]:
    """Run hybrid retrieval (FAISS + BM25 + optional reranking) with timing metrics."""
    t_ret_start = time.perf_counter()
    rerank_ms = 0.0
    passages: list[dict] = []
    records_for_verify: list[dict] = []

    is_deep = analysis_mode == "deep"
    candidate_pool = 80 if is_deep else 40
    rerank_pool = 18 if is_deep else 10
    use_rerank = reranker is not None
    fetch_k = max(top_k, 6 if is_deep else 4)

    if mode in {"case", "both"}:
        idx, recs = get_case_index(user_id, case_id, embed_model)
        base, _ = _paths(user_id, case_id)

        t_s = time.perf_counter()
        p = search(
            question,
            idx,
            recs,
            embed_model,
            top_k=max(fetch_k, 5),
            candidate_pool_size=candidate_pool,
            rerank=use_rerank,
            reranker_model=reranker,
            rerank_pool_size=rerank_pool,
            bm25_index_dir=str(base),
        )
        if use_rerank:
            rerank_ms += (time.perf_counter() - t_s) * 350.0  # approximate split when rerank active

        # Fast O(1) lookup map by (source_file, raw_text) instead of linear scan
        rec_lookup = {(r.get("source_file"), r.get("raw_text")): r for r in recs}
        preferred = preferred_private_roles(question)
        for x in p:
            rec = rec_lookup.get((x.get("source_file"), x.get("raw_text")), {})
            x["source_scope"] = "private"
            x["page"] = rec.get("page")
            x["case_role"] = rec.get("case_role", "OTHER")
            x["case_role_confidence"] = rec.get("case_role_confidence", 0.0)
            x["document_policy"] = rec.get("document_policy", "private_evidence")
            x["legal_role"] = rec.get("legal_role")
            x["legal_role_confidence"] = rec.get("legal_role_confidence", 0.0)
            x["_private_rank_score"] = float(x.get("rerank_score", x.get("score", 0)) or 0) + (
                0.12 if preferred and x["case_role"] in preferred else 0.0
            )
        p = sorted(p, key=lambda x: x.get("_private_rank_score", 0), reverse=True)[:fetch_k]
        passages.extend(p)
        records_for_verify.extend(recs)

    if mode in {"global", "both"}:
        if global_index is None:
            raise HTTPException(503, "Global judgment index is unavailable.")
        p = search(
            question,
            global_index,
            global_records,
            embed_model,
            top_k=fetch_k,
            candidate_pool_size=candidate_pool,
            rerank=use_rerank,
            reranker_model=reranker,
            rerank_pool_size=rerank_pool,
        )
        for x in p:
            x["source_scope"] = "global"
        passages.extend(p)
        if global_records:
            records_for_verify.extend(global_records)

    retrieval_ms = round((time.perf_counter() - t_ret_start) * 1000, 1)
    if passages:
        limit = max(fetch_k, min(len(passages), fetch_k * 2 if mode == "both" else fetch_k))
        passages = sorted(
            passages,
            key=lambda x: x.get("rerank_score", x.get("score", 0)),
            reverse=True,
        )[:limit]

    return passages, records_for_verify, {
        "retrieval_ms": retrieval_ms,
        "reranking_ms": round(rerank_ms, 1),
    }


def _run_verification(
    answer: str,
    passages: list[dict],
    records_for_verify: list[dict],
    mode: str,
    verify: bool,
    analysis_mode: str,
    client: Any,
) -> Optional[dict]:
    if not verify:
        return None
    private_passages = [p for p in passages if p.get("source_scope") == "private"]
    global_passages = [p for p in passages if p.get("source_scope") == "global"]

    if mode == "case":
        judgment_passages = [p for p in private_passages if p.get("document_policy") == "judgment"]
        evidence_passages = [p for p in private_passages if p.get("document_policy") != "judgment"]
        # In fast mode, deterministic private evidence verification runs immediately;
        # full LLM cross-check for uploaded judgments runs in deep mode (or when explicitly needed).
        if judgment_passages and analysis_mode == "deep":
            judgment_records = [r for r in records_for_verify if r.get("document_policy") == "judgment"]
            if not evidence_passages:
                return {
                    "verification_type": "judgment",
                    "judgment": verify_answer(answer, judgment_passages, judgment_records, client),
                    "source_origin": "private_upload",
                }
            return {
                "verification_type": "mixed",
                "private_evidence": verify_private_answer(answer, evidence_passages),
                "judgment": verify_answer(answer, judgment_passages, judgment_records, client),
                "source_origin": "private_upload",
            }
        return verify_private_answer(answer, private_passages)

    if mode == "global":
        return {
            "verification_type": "judgment",
            "judgment": verify_answer(answer, global_passages, records_for_verify, client),
        }

    return {
        "verification_type": "mixed",
        "private_evidence": verify_private_answer(answer, private_passages) if private_passages else None,
        "judgment": verify_answer(answer, global_passages, records_for_verify, client) if (global_passages and analysis_mode == "deep") else None,
    }


def ask_case(
    user_id: Any,
    case_id: str,
    question: str,
    mode: str,
    top_k: int,
    verify: bool,
    embed_model: Any,
    reranker: Any,
    client: Any,
    global_index: Any = None,
    global_records: Optional[list[dict]] = None,
    analysis_mode: str = "fast",
) -> dict:
    t_total = time.perf_counter()
    embed_model = _ensure_embed_model(embed_model)
    if os.getenv("LEXAI_LOW_MEMORY_MODE", "false").lower() in {"1", "true", "yes", "on"}:
        reranker = None
    if mode not in {"case", "global", "both"}:
        raise HTTPException(400, "mode must be case, global, or both")
    analysis_mode = (analysis_mode or "fast").strip().lower()
    if analysis_mode not in {"fast", "deep"}:
        analysis_mode = "fast"

    # Safe tenant-isolated cache check (only for private/case queries with verification state)
    doc_ver = get_cached_case_version(user_id, case_id) if mode in {"case", "both"} else "global"
    cache_key_q = f"{question}|k={top_k}|v={int(verify)}"
    cached = get_private_cache(str(user_id), str(case_id), cache_key_q, doc_version=doc_ver, analysis_mode=analysis_mode, mode=mode)
    if cached is not None:
        total_ms = round((time.perf_counter() - t_total) * 1000, 1)
        cached_timings = dict(cached.get("timings") or {})
        cached_timings["cache_hit"] = True
        cached_timings["total_ms"] = total_ms
        logger.info("[TIMING] case_query case=%s mode=%s cache_hit=true total_ms=%.1f", case_id, analysis_mode, total_ms)
        return {**cached, "timings": cached_timings}

    passages, records_for_verify, ret_timings = _retrieve_case_passages(
        user_id, case_id, question, mode, top_k, analysis_mode, embed_model, reranker, global_index, global_records
    )
    if not passages:
        return {"answer": "No relevant passages found.", "sources": [], "verification": None, "not_found": True}

    t_llm = time.perf_counter()
    answer = generate_answer(question, passages, client)
    llm_ms = round((time.perf_counter() - t_llm) * 1000, 1)

    t_ver = time.perf_counter()
    verification = _run_verification(answer, passages, records_for_verify, mode, verify, analysis_mode, client)
    ver_ms = round((time.perf_counter() - t_ver) * 1000, 1)

    total_ms = round((time.perf_counter() - t_total) * 1000, 1)
    timings = {
        **ret_timings,
        "llm_ms": llm_ms,
        "verification_ms": ver_ms,
        "total_ms": total_ms,
        "cache_hit": False,
        "analysis_mode": analysis_mode,
    }
    logger.info(
        "[TIMING] case_query case=%s mode=%s retrieval=%.1fms llm=%.1fms verify=%.1fms total=%.1fms",
        case_id,
        analysis_mode,
        ret_timings["retrieval_ms"],
        llm_ms,
        ver_ms,
        total_ms,
    )

    result = {
        "answer": answer,
        "sources": [_source(p) for p in passages],
        "verification": verification,
        "not_found": False,
        "mode": mode,
        "analysis_mode": analysis_mode,
        "timings": timings,
    }
    set_private_cache(str(user_id), str(case_id), cache_key_q, result, doc_version=doc_ver, analysis_mode=analysis_mode, mode=mode)
    return result


def ask_case_stream(
    user_id: Any,
    case_id: str,
    question: str,
    mode: str,
    top_k: int,
    verify: bool,
    embed_model: Any,
    reranker: Any,
    client: Any,
    global_index: Any = None,
    global_records: Optional[list[dict]] = None,
    analysis_mode: str = "fast",
) -> Generator[str, None, None]:
    """SSE streaming version of ask_case for fast time-to-first-token."""
    def _sse(event: str, payload: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"

    t_total = time.perf_counter()
    try:
        embed_model = _ensure_embed_model(embed_model)
        if os.getenv("LEXAI_LOW_MEMORY_MODE", "false").lower() in {"1", "true", "yes", "on"}:
            reranker = None
        analysis_mode = (analysis_mode or "fast").strip().lower()
        if analysis_mode not in {"fast", "deep"}:
            analysis_mode = "fast"

        doc_ver = get_cached_case_version(user_id, case_id) if mode in {"case", "both"} else "global"
        cache_key_q = f"{question}|k={top_k}|v={int(verify)}"
        cached = get_private_cache(str(user_id), str(case_id), cache_key_q, doc_version=doc_ver, analysis_mode=analysis_mode, mode=mode)
        if cached is not None:
            total_ms = round((time.perf_counter() - t_total) * 1000, 1)
            timings = {**(cached.get("timings") or {}), "cache_hit": True, "total_ms": total_ms}
            yield _sse("sources", {"sources": cached.get("sources", []), "mode": mode, "analysis_mode": analysis_mode})
            yield _sse("token", {"token": cached.get("answer", "")})
            if cached.get("verification") is not None:
                yield _sse("verification", {"verification": cached["verification"]})
            yield _sse("done", {"answer": cached.get("answer", ""), "timings": timings, "analysis_mode": analysis_mode})
            return

        passages, records_for_verify, ret_timings = _retrieve_case_passages(
            user_id, case_id, question, mode, top_k, analysis_mode, embed_model, reranker, global_index, global_records
        )
        if not passages:
            yield _sse("done", {"answer": "No relevant passages found.", "sources": [], "not_found": True})
            return

        sources_out = [_source(p) for p in passages]
        yield _sse("sources", {"sources": sources_out, "mode": mode, "analysis_mode": analysis_mode})

        t_llm = time.perf_counter()
        first_token_ms = None
        chunks: list[str] = []
        for tok in generate_answer_stream(question, passages, client):
            if first_token_ms is None:
                first_token_ms = round((time.perf_counter() - t_llm) * 1000, 1)
            chunks.append(tok)
            yield _sse("token", {"token": tok})
        answer = "".join(chunks)
        llm_ms = round((time.perf_counter() - t_llm) * 1000, 1)

        t_ver = time.perf_counter()
        verification = _run_verification(answer, passages, records_for_verify, mode, verify, analysis_mode, client)
        ver_ms = round((time.perf_counter() - t_ver) * 1000, 1)
        if verification is not None:
            yield _sse("verification", {"verification": verification})

        total_ms = round((time.perf_counter() - t_total) * 1000, 1)
        timings = {
            **ret_timings,
            "llm_first_token_ms": first_token_ms or llm_ms,
            "llm_ms": llm_ms,
            "verification_ms": ver_ms,
            "total_ms": total_ms,
            "cache_hit": False,
            "analysis_mode": analysis_mode,
        }
        logger.info(
            "[TIMING] case_query_stream case=%s mode=%s retrieval=%.1fms first_tok=%.1fms llm=%.1fms total=%.1fms",
            case_id,
            analysis_mode,
            ret_timings["retrieval_ms"],
            first_token_ms or 0.0,
            llm_ms,
            total_ms,
        )

        result = {
            "answer": answer,
            "sources": sources_out,
            "verification": verification,
            "not_found": False,
            "mode": mode,
            "analysis_mode": analysis_mode,
            "timings": timings,
        }
        set_private_cache(str(user_id), str(case_id), cache_key_q, result, doc_version=doc_ver, analysis_mode=analysis_mode, mode=mode)
        yield _sse("done", {"answer": answer, "timings": timings, "analysis_mode": analysis_mode})
    except Exception as exc:
        logger.warning("case_query_stream failed case=%s: %s", case_id, exc)
        yield _sse("error", {"error": str(exc)})


def _case_text(user_id: Any, case_id: str, max_chars: int = 70000) -> str:
    """Reconstruct case text from persisted pages/chunks without re-extracting PDFs."""
    recs = _page_records(user_id, case_id)
    seen = set()
    parts = []
    total = 0
    for r in recs:
        key = (r["source_file"], r["page"])
        if key in seen:
            continue
        seen.add(key)
        text = f"SOURCE: {r['source_file']} | PAGE: {r['page']}\n{r['raw_text']}"
        parts.append(text)
        total += len(text)
        if total >= max_chars:
            break
    return "\n\n".join(parts)


def _json_call(client: Any, prompt: str, model: Optional[str] = None, max_tokens: int = 1800) -> dict:
    """Small structured call used by batched case analysis."""
    resp = client.chat.completions.create(
        model=model or os.getenv("GROQ_ANALYSIS_MODEL", "openai/gpt-oss-20b"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    raw = resp.choices[0].message.content or '{"items":[]}'
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        return json.loads(m.group(0)) if m else {"items": []}


def _analysis_pages(user_id: Any, case_id: str, max_page_chars: int = 6500) -> list[dict]:
    """Return each source page once from persisted pages/chunks."""
    recs = _page_records(user_id, case_id)
    pages = []
    seen = set()
    for r in recs:
        key = (r["source_file"], r["page"])
        if key in seen:
            continue
        seen.add(key)
        chunks = [x.get("raw_text", "") for x in recs if (x["source_file"], x["page"]) == key]
        text = " ".join(chunks)
        pages.append({"source_file": r["source_file"], "page": r["page"], "text": text[:max_page_chars]})
    return pages


def analyze_case(user_id: Any, case_id: str, kind: str, client: Any) -> dict:
    if kind not in {"timeline", "evidence", "contradictions"}:
        raise HTTPException(400, "Unknown analysis type.")
    pages = _analysis_pages(user_id, case_id)
    if not pages:
        raise HTTPException(400, "No extractable text in this case.")
    extract = {
        "timeline": 'Extract material dated or sequential events. Return {"items":[{"date":"","time":null,"event":"","source_file":"","page":1}]}. Never invent dates.',
        "evidence": 'Extract material evidence. Return {"items":[{"label":"","type":"testimonial|digital|documentary|forensic|physical|other","summary":"","supports":"prosecution|defence|neutral|unknown","source_file":"","page":1,"caveat":""}]}. No probability scores.',
        "contradictions": 'Extract concrete factual CLAIMS that could be compared with other sources. Do not decide contradictions yet. Return {"items":[{"topic":"","claim":"","source_file":"","page":1}]}. Only source-grounded claims.',
    }[kind]
    mapped = []
    for pg in pages:
        prompt = f"""You are an Indian legal document analyst. Analyze ONLY this page. {extract}\nStrict JSON only. Preserve the supplied filename/page in every item.\nSOURCE: {pg['source_file']} | PAGE: {pg['page']}\nTEXT:\n{pg['text']}"""
        data = _json_call(client, prompt, max_tokens=1100)
        for item in data.get("items", []):
            item.setdefault("source_file", pg["source_file"])
            item.setdefault("page", pg["page"])
            mapped.append(item)
    if not mapped:
        return {"items": []}
    if kind == "contradictions":
        final = []
        for start in range(0, len(mapped), 35):
            batch = mapped[start : start + 35]
            prompt = (
                '''Compare these source-grounded claims. Return ONLY genuine material conflicts as {"items":[{"issue":"","statement_a":"","source_a":"","page_a":1,"statement_b":"","source_b":"","page_b":1,"severity":"low|medium|high","explanation":""}]}. Differences in wording are not contradictions. Strict JSON only.\nCLAIMS:\n'''
                + json.dumps(batch, ensure_ascii=False)
            )
            final.extend(_json_call(client, prompt, max_tokens=1500).get("items", []))
        mapped = final
    unique = []
    seen = set()
    for x in mapped:
        key = json.dumps(x, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            unique.append(x)
    if kind == "timeline":
        unique.sort(key=lambda x: (str(x.get("date") or "9999"), str(x.get("time") or "")))
    return {"items": unique}
