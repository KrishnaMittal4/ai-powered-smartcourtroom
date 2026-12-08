from fastapi.responses import FileResponse
"""
FastAPI Backend
================
Exposes the RAG pipeline (retrieval -> generation -> citation verification)
as a REST API for the React frontend.

Setup:
    pip install -r requirements.txt
    cp .env.example .env   # add your GROQ_API_KEY
    python rag_pipeline.py # builds the FAISS index once (needed before this)

Run:
    uvicorn main:app --reload --port 8000

Then open http://localhost:8000/docs for interactive API docs, or point
the React frontend at http://localhost:8000.
"""

import json
import hashlib
import logging
import os
import glob
import threading
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from observability import init_sentry, set_request_id, get_request_id, setup_logging

logger = logging.getLogger("main")

from llm_router import provider_status, call_groq, call_gemini, gemini_configured
from fastapi import Depends, FastAPI, HTTPException, Query, Request, UploadFile, File, Form, BackgroundTasks
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
try:
    import faiss
except (ImportError, Exception):
    faiss = None
import groq
import numpy as np
from groq import Groq

from legal_judgment_intelligence import annotate_record
from rag_pipeline import (
    load_index, load_embedding_model, load_reranker_model, save_index,
    INDEX_DIR, JUDGMENTS_DIR, extract_text_and_head, clean_text,
    extract_metadata, chunk_text, build_contextual_header, build_or_load_bm25,
    build_faiss_index
)
from generate_answer import answer_query, answer_query_stream
from feedback_store import FeedbackStore
from feedback_learning import query_type as feedback_query_type, profile_adjustment as feedback_profile_adjustment
from similar_cases import find_similar, UnknownDocument
from moot_court import run_moot_court_debate, answer_interlocutory_query, run_human_counsel_debate, reply_human_counsel
from security import rate_limited, require_admin
from auth import init_auth_db, create_user, authenticate, make_token, current_user
from case_workspace import init_case_db, list_cases, create_case, delete_case, list_documents as list_case_documents, get_document_path, get_document_status, save_documents, delete_document as delete_case_document
from private_case_rag import ask_case, ask_case_stream, analyze_case
from private_case_index import enqueue_document_processing, process_document_incremental
from case_intelligence import init_intelligence_db, list_notes, add_note, delete_note, overview, build_argument
from case_engine import init_case_engine_db, get_intelligence, analyze_once, section as intelligence_section, brief as intelligence_brief
from case_law_mapping import init_issue_map_db, get_issue_map, build_issue_map
from rag_evaluation import inspect_query, evaluate as evaluate_retrieval, generate_benchmark, generate_realistic_benchmark
from benchmark_runner import start as start_benchmark_job, get as get_benchmark_job, cancel as cancel_benchmark_job, result as benchmark_job_result
from case_analysis_jobs import start as start_case_analysis_job, get as get_case_analysis_job
from redis_client import redis_health, get_redis
from rag_cache import get_public_cache, set_public_cache, cache_stats, invalidate_private_case
import supabase_repository as supabase_repo


load_dotenv()

# Holds the loaded index/model/client so they're loaded ONCE at startup,
# not on every request (loading the embedding model per-request would be
# far too slow).
state = {}
feedback = FeedbackStore()
index_lock = threading.RLock()   # serialises admin changes to the index (upload / delete)

LEXAI_ENV = os.getenv("LEXAI_ENV", "development").strip().lower()
RENDER_FREE_MODE = os.getenv("LEXAI_RENDER_FREE_MODE", "false").strip().lower() in {"1","true","yes","on"}
LOW_MEMORY_MODE = os.getenv("LEXAI_LOW_MEMORY_MODE", "true" if RENDER_FREE_MODE else "false").strip().lower() in {"1","true","yes","on"}
MAX_UPLOAD_FILES = int(os.getenv("MAX_UPLOAD_FILES", "5" if RENDER_FREE_MODE else "20"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "8" if RENDER_FREE_MODE else "30"))

# Render Free is a public/demo profile: research-only assets must never become a
# startup dependency even if a stale environment variable says otherwise.
GLOBAL_CORPUS_ENABLED = False if RENDER_FREE_MODE else os.getenv("GLOBAL_JUDGMENT_CORPUS_ENABLED", "true" if LEXAI_ENV != "production" else "false").strip().lower() in {"1","true","yes","on"}
DEVELOPER_TOOLS_ENABLED = False if RENDER_FREE_MODE else os.getenv("ENABLE_DEVELOPER_TOOLS", "true" if LEXAI_ENV != "production" else "false").strip().lower() in {"1","true","yes","on"}

def _require_global_corpus():
    pass

def _require_developer_tools():
    if not DEVELOPER_TOOLS_ENABLED:
        raise HTTPException(status_code=404, detail="Developer tools are disabled in this deployment.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---
    init_sentry()
    init_auth_db()
    init_case_db()
    init_intelligence_db()
    init_case_engine_db()
    init_issue_map_db()
    groq_key = os.getenv("GROQ_API_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY")
    if not groq_key and not gemini_key:
        raise RuntimeError("Set at least one AI provider key: GROQ_API_KEY or GEMINI_API_KEY.")

    index, records = None, []
    model_name = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    if GLOBAL_CORPUS_ENABLED:
        print("Loading global research FAISS index...")
        index, records, model_name = load_index(INDEX_DIR)
    else:
        print("Production mode: global 848-judgment research corpus is disabled.")

    if LOW_MEMORY_MODE:
        from rag_pipeline import _USE_GEMINI_EMBED
        if _USE_GEMINI_EMBED and os.getenv("GEMINI_API_KEY"):
            print("Low-memory mode: initializing zero-RAM GeminiEmbedder at startup.")
            embed_model = load_embedding_model(model_name)
        else:
            print(f"Low-memory mode: embedding model '{model_name}' will lazy-load on first private RAG use.")
            embed_model = None
        reranker = None
        print("Low-memory mode: resident Cross-Encoder disabled; hybrid FAISS+BM25 fusion remains enabled.")
    else:
        print(f"Loading embedding model '{model_name}' for private-case RAG...")
        embed_model = load_embedding_model(model_name)
        print("Loading Cross-Encoder re-ranker (cross-encoder/ms-marco-MiniLM-L-6-v2)...")
        reranker = load_reranker_model()
        if reranker is None:
            print("  Re-ranker unavailable -- falling back to RRF-only ranking.")

    state["index"] = index
    state["records"] = records
    state["embed_model"] = embed_model
    state["model_name"] = model_name
    state["reranker"] = reranker
    if groq_key:
        try:
            import httpx
            state["groq_client"] = Groq(api_key=groq_key, http_client=httpx.Client())
        except Exception:
            state["groq_client"] = None
    else:
        state["groq_client"] = None
    print("Startup complete. API ready.")

    yield
    # --- shutdown ---
    await supabase_repo.aclose_clients()
    state.clear()


from product_readiness import runtime_diagnostics

app = FastAPI(title="Legal RAG API", lifespan=lifespan)

# Allow the React dev server (Vite default port 5173) to call this API
# from the browser during local development.
_cors_env = os.getenv("CORS_ORIGINS", "").strip()

# Handle wildcard "*" explicitly — Starlette requires allow_all_origins=True
# for a true wildcard, not allow_origins=["*"]
if _cors_env == "*":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
elif _cors_env:
    _cors_origins = [o.strip() for o in _cors_env.split(",") if o.strip()]
    for _local in ("http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174"):
        if _local not in _cors_origins:
            _cors_origins.append(_local)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_origin_regex=None,
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    # Development / first-time setup: allow localhost + any *.vercel.app
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173", "http://127.0.0.1:5173",
            "http://localhost:5174", "http://127.0.0.1:5174",
            "http://localhost:5175", "http://127.0.0.1:5175",
        ],
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_methods=["*"],
        allow_headers=["*"],
    )



# Structured Logging Setup
setup_logging(
    level=os.getenv("LOG_LEVEL", "INFO"),
    json_format=os.getenv("LOG_JSON", "true" if LEXAI_ENV == "production" else "false").lower() in {"1", "true", "yes"}
)

@app.middleware("http")
async def request_correlation_and_logging_middleware(request: Request, call_next):
    req_id = request.headers.get("x-request-id") or f"req_{uuid.uuid4().hex[:12]}"
    set_request_id(req_id)
    start_time = time.monotonic()
    
    response = await call_next(request)
    
    latency_ms = round((time.monotonic() - start_time) * 1000, 2)
    response.headers["X-Request-ID"] = req_id
    
    # Avoid log flooding from periodic ping/liveness checks unless an error occurs
    if request.url.path not in ("/ping", "/health/live") or response.status_code >= 400:
        logger.info(
            f"{request.method} {request.url.path} -> {response.status_code} ({latency_ms}ms)",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "latency_ms": latency_ms,
                "client_ip": request.client.host if request.client else "unknown",
            }
        )
    return response


@app.middleware("http")
async def require_signed_in_user(request: Request, call_next):
    path = request.url.path
    public = (
        path in {"/", "/health", "/health/live", "/health/ready", "/ping", "/docs", "/openapi.json", "/redoc"}
        or path.startswith("/auth/")
    )
    if not public and request.method != "OPTIONS":
        try:
            current_user(request)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)

# ---------------------------------------------------------------------------
# GROQ ERRORS -> clean HTTP responses (never leak raw provider errors)
# ---------------------------------------------------------------------------
@app.exception_handler(groq.RateLimitError)
async def _groq_rate_limit(request: Request, exc: groq.RateLimitError):
    retry = "60"
    try:
        retry = str(int(float(exc.response.headers.get("retry-after", "60"))) + 1)
    except Exception:
        pass
    print(f"  Groq rate limit hit: {exc}")
    return JSONResponse(
        status_code=429,
        content={"detail": "The AI service is busy right now (rate limit reached). Please try again in a minute."},
        headers={"Retry-After": retry},
    )


@app.exception_handler(groq.APIStatusError)
@app.exception_handler(groq.APIConnectionError)
async def _groq_error(request: Request, exc: Exception):
    print(f"  Groq error: {type(exc).__name__}: {exc}")
    return JSONResponse(status_code=502, content={"detail": "The AI service had a problem. Please try again."})


class AuthSignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)


@app.post("/auth/signup")
def auth_signup(req: AuthSignupRequest):
    if "@" not in req.email or "." not in req.email.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    user = create_user(req.name, req.email, req.password)
    return {"token": make_token(user), "user": user}


@app.post("/auth/login")
def auth_login(req: AuthLoginRequest):
    user = authenticate(req.email, req.password)
    return {"token": make_token(user), "user": user}


@app.get("/auth/me")
def auth_me(user: dict = Depends(current_user)):
    return {"user": user}


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    description: str = Field('', max_length=1000)


@app.get("/cases")
def cases_list(user: dict = Depends(current_user)):
    return {"cases": list_cases(user["id"])}


@app.post("/cases")
def cases_create(req: CaseCreateRequest, user: dict = Depends(current_user)):
    return {"case": create_case(user["id"], req.title, req.description)}


@app.delete("/cases/{case_id}")
def cases_delete(case_id: str, user: dict = Depends(current_user)):
    delete_case(user["id"], case_id)
    return {"ok": True}


@app.get("/cases/{case_id}/documents")
def case_documents(case_id: str, user: dict = Depends(current_user)):
    return {"documents": list_case_documents(user["id"], case_id)}


@app.post("/cases/{case_id}/documents")
async def case_documents_upload(case_id: str, files: list[UploadFile] = File(...), user: dict = Depends(current_user)):
    if len(files) > MAX_UPLOAD_FILES: raise HTTPException(400, f"Upload at most {MAX_UPLOAD_FILES} files at once.")
    docs = await save_documents(user["id"], case_id, files, MAX_UPLOAD_MB)
    # Enqueue background incremental extraction + chunking + embedding + indexing
    pending_ids = [d["id"] for d in docs if not d.get("deduplicated") and d.get("processing_status") != "ready"]
    if pending_ids:
        enqueue_document_processing(user["id"], case_id, pending_ids, state.get("embed_model"))
    try:
        invalidate_private_case(user["id"], case_id)
    except Exception:
        pass
    return {"documents": docs}


@app.get("/cases/{case_id}/documents/{document_id}/status")
@app.get("/api/cases/{case_id}/documents/{document_id}/status")
def case_document_status(case_id: str, document_id: str, user: dict = Depends(current_user)):
    return get_document_status(user["id"], case_id, document_id)


@app.post("/cases/{case_id}/documents/{document_id}/retry")
def case_document_retry(case_id: str, document_id: str, user: dict = Depends(current_user)):
    doc = get_document_status(user["id"], case_id, document_id)
    enqueue_document_processing(user["id"], case_id, [document_id], state.get("embed_model"))
    return {**doc, "processing_status": "queued", "stage_label": "Queued for processing...", "progress_pct": 15}


@app.post("/cases/load-sample")
async def case_load_sample(user: dict = Depends(current_user)):
    """Loads a pre-packaged sample NI Act §138 Cheque Bounce judgment PDF into a new private case workspace."""
    import io
    sample_path = os.path.join(os.path.dirname(__file__), "judgments", "case1_cheque_bounce.pdf")
    if not os.path.exists(sample_path):
        raise HTTPException(404, "Sample judgment PDF not found on server.")
    with open(sample_path, "rb") as f:
        pdf_bytes = f.read()
    case = create_case(user["id"], "Sample Matter: NI Act §138 Dishonour", "Demonstration case featuring Section 138 Negotiable Instruments Act cheque dishonour.")
    upload_file = UploadFile(filename="case1_cheque_bounce.pdf", file=io.BytesIO(pdf_bytes))
    docs = await save_documents(user["id"], case["id"], [upload_file], MAX_UPLOAD_MB)
    try:
        from private_case_rag import build_case_index
        build_case_index(user["id"], case["id"], state.get("embed_model"))
    except Exception as e:
        logger.warning(f"Error indexing sample case: {e}")
    return {"status": "ok", "case": case, "documents": docs}



@app.get("/cases/{case_id}/documents/{document_id}/file")
def case_document_file(case_id: str, document_id: str, user: dict = Depends(current_user)):
    path, original_name = get_document_path(user["id"], case_id, document_id)
    return FileResponse(path, media_type="application/pdf", filename=original_name, content_disposition_type="inline")

@app.delete("/cases/{case_id}/documents/{document_id}")
def case_documents_delete(case_id: str, document_id: str, user: dict = Depends(current_user)):
    delete_case_document(user["id"], case_id, document_id)
    return {"ok": True}


class CaseQueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    mode: str = Field("case", pattern="^(case|global|both)$")
    top_k: int = Field(3, ge=1, le=8)
    verify: bool = True
    analysis_mode: str = Field("fast", pattern="^(fast|deep)$")

@app.post("/cases/{case_id}/query")
async def case_query(case_id: str, req: CaseQueryRequest, user: dict = Depends(current_user), _rl: None = Depends(rate_limited("case_query", "CASE_QUERY_PER_MIN", "CASE_QUERY_PER_DAY", 12, 200, use_global=False))):
    return await run_in_threadpool(ask_case, user["id"], case_id, req.question, req.mode, req.top_k, req.verify,
        state.get("embed_model"), state.get("reranker"), state["groq_client"],
        state.get("index"), state.get("records"), req.analysis_mode)


@app.post("/cases/{case_id}/query/stream")
def case_query_stream(case_id: str, req: CaseQueryRequest, user: dict = Depends(current_user), _rl: None = Depends(rate_limited("case_query", "CASE_QUERY_PER_MIN", "CASE_QUERY_PER_DAY", 12, 200, use_global=False))):
    from case_workspace import assert_case
    assert_case(user["id"], case_id)
    return StreamingResponse(
        ask_case_stream(
            user["id"], case_id, req.question, req.mode, req.top_k, req.verify,
            state.get("embed_model"), state.get("reranker"), state["groq_client"],
            state.get("index"), state.get("records"), req.analysis_mode,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.get("/cases/{case_id}/intelligence")
def case_intelligence_get(case_id: str, user: dict = Depends(current_user)):
    return get_intelligence(user["id"], case_id)

@app.post("/cases/{case_id}/intelligence/analyze", status_code=202)
def case_intelligence_analyze(case_id: str, user: dict = Depends(current_user), _rl: None = Depends(rate_limited("case_intelligence", "CASE_INTELLIGENCE_PER_MIN", "CASE_INTELLIGENCE_PER_DAY", 2, 20, use_global=False))):
    # Validate ownership before returning a job id. The existing saved analysis is
    # intentionally preserved until the replacement analysis completes successfully.
    from case_workspace import assert_case
    assert_case(user["id"], case_id)
    logger.info("[CASE-INTEL] request received case=%s", case_id)
    return start_case_analysis_job(
        user["id"], case_id,
        lambda progress: analyze_once(user["id"], case_id, state["groq_client"], state.get("embed_model"), state.get("reranker"), progress=progress),
    )

@app.get("/cases/{case_id}/intelligence/status/{job_id}")
def case_intelligence_status(case_id: str, job_id: str, user: dict = Depends(current_user)):
    job = get_case_analysis_job(user["id"], case_id, job_id)
    if not job:
        raise HTTPException(404, "Analysis job not found.")
    return job

@app.post("/cases/{case_id}/analysis/{kind}")
def case_analysis(case_id: str, kind: str, user: dict = Depends(current_user)):
    return intelligence_section(user["id"], case_id, kind)

@app.get("/cases/{case_id}/issue-map")
def case_issue_map_get(case_id: str, user: dict = Depends(current_user)):
    return get_issue_map(user["id"], case_id)

@app.post("/cases/{case_id}/issue-map/build")
async def case_issue_map_build(case_id: str, user: dict = Depends(current_user), _rl: None = Depends(rate_limited("case_issue_map", "CASE_ISSUE_MAP_PER_MIN", "CASE_ISSUE_MAP_PER_DAY", 2, 20, use_global=False))):
    return await run_in_threadpool(build_issue_map, user["id"], case_id, state["groq_client"], state.get("embed_model"), state.get("reranker"), state.get("index"), state.get("records", []))

# ── Feature 1: Legal Evidence & Claim Graph ──────────────────────────────────
@app.get("/cases/{case_id}/evidence-graph")
def case_evidence_graph_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_evidence_graph
    return get_or_build_evidence_graph(user["id"], case_id, client=state.get("groq_client"))


@app.get("/cases/{case_id}/evidence-gaps")
def case_evidence_gaps_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_evidence_gaps
    return get_or_build_evidence_gaps(user["id"], case_id)


@app.get("/cases/{case_id}/evidence-matrix")
def case_evidence_matrix_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_evidence_matrix
    return get_or_build_evidence_matrix(user["id"], case_id)


class ReviewMatrixRequest(BaseModel):
    custom_parameters: list[str] = Field(default_factory=list)


@app.get("/cases/{case_id}/review-matrix")
def case_review_matrix_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_review_matrix
    return get_or_build_review_matrix(user["id"], case_id)


@app.post("/cases/{case_id}/review-matrix")
def case_review_matrix_post(case_id: str, req: ReviewMatrixRequest, user: dict = Depends(current_user)):
    from case_engine import get_or_build_review_matrix
    return get_or_build_review_matrix(user["id"], case_id, custom_parameters=req.custom_parameters)


class EvidenceReviewRequest(BaseModel):
    action: str = Field(..., min_length=2, max_length=64)
    note: str = Field(default="", max_length=2000)


@app.post("/cases/{case_id}/evidence/{evidence_id}/analyze-authenticity")
def analyze_evidence_authenticity(case_id: str, evidence_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case, get_document_path, list_documents
    from evidence_authenticity import ANALYSIS_VERSION, analyze_evidence_file, compute_sha256_file
    from evidence_authenticity_store import get_cached_analysis, save_analysis

    assert_case(user["id"], case_id)
    docs = list_documents(user["id"], case_id)
    doc = next((d for d in docs if str(d.get("id")) == evidence_id), None)
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence document not found")

    file_path, original_name = get_document_path(user["id"], case_id, evidence_id)
    current_sha = compute_sha256_file(file_path)
    cached = get_cached_analysis(user["id"], case_id, evidence_id, current_sha, ANALYSIS_VERSION)
    if cached:
        return cached

    result = analyze_evidence_file(
        evidence_id=evidence_id,
        case_id=case_id,
        user_id=user["id"],
        filename=original_name,
        file_path=file_path,
        original_sha256=doc.get("file_hash"),
    )
    analysis_id = save_analysis(user["id"], case_id, result)
    result["analysis_id"] = analysis_id
    return result


@app.get("/cases/{case_id}/evidence/{evidence_id}/authenticity")
def get_evidence_authenticity(case_id: str, evidence_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case
    from evidence_authenticity_store import get_latest_analysis

    assert_case(user["id"], case_id)
    res = get_latest_analysis(user["id"], case_id, evidence_id)
    if not res:
        raise HTTPException(status_code=404, detail="Authenticity analysis not yet run for this evidence")
    return res


@app.post("/cases/{case_id}/evidence/{evidence_id}/verify-integrity")
def verify_evidence_integrity(case_id: str, evidence_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case, get_document_path, list_documents
    from evidence_authenticity import compute_sha256_file, verify_integrity

    assert_case(user["id"], case_id)
    docs = list_documents(user["id"], case_id)
    doc = next((d for d in docs if str(d.get("id")) == evidence_id), None)
    if not doc:
        raise HTTPException(status_code=404, detail="Evidence document not found")
    file_path, _ = get_document_path(user["id"], case_id, evidence_id)
    current_sha = compute_sha256_file(file_path)
    result = {
        "evidence_id": evidence_id,
        "original_sha256": doc.get("file_hash"),
        "current_sha256": current_sha,
        **verify_integrity(doc.get("file_hash"), current_sha, source_type="CASE_MANAGED"),
    }
    from evidence_authenticity_store import append_custody_event
    append_custody_event(
        user["id"], evidence_id,
        "HASH_MISMATCH" if result["status"] == "MISMATCH" else "HASH_VERIFIED",
        case_id=case_id,
        details={"original_sha256": doc.get("file_hash"), "current_sha256": current_sha, "status": result["status"]},
    )
    return result


@app.post("/cases/{case_id}/evidence/{evidence_id}/review")
def review_evidence_authenticity(case_id: str, evidence_id: str, req: EvidenceReviewRequest, user: dict = Depends(current_user)):
    from case_workspace import assert_case
    from evidence_authenticity_store import get_latest_analysis, save_review

    assert_case(user["id"], case_id)
    latest = get_latest_analysis(user["id"], case_id, evidence_id)
    if not latest:
        raise HTTPException(status_code=404, detail="Evidence analysis not found")
    analysis_id = latest["analysis_id"]
    ai_assessment = latest.get("overall_review_status", "INCONCLUSIVE")
    analysis_version = latest.get("analysis_version", "1.0.0")
    return save_review(
        user["id"], case_id, evidence_id, analysis_id, req.action, req.note,
        ai_assessment=ai_assessment, analysis_version=analysis_version,
    )


@app.post("/evidence/{evidence_id}/review")
def review_standalone_evidence(evidence_id: str, req: EvidenceReviewRequest, user: dict = Depends(current_user)):
    from evidence_authenticity_store import get_standalone_analysis, save_review

    latest = get_standalone_analysis(user["id"], evidence_id)
    if not latest:
        raise HTTPException(status_code=404, detail="Standalone evidence analysis not found")
    ai_assessment = latest.get("overall_review_status", "INCONCLUSIVE")
    analysis_version = latest.get("analysis_version", "1.0.0")
    return save_review(
        user["id"], "standalone", evidence_id, latest["analysis_id"], req.action, req.note,
        ai_assessment=ai_assessment, analysis_version=analysis_version,
    )


@app.get("/cases/{case_id}/evidence/{evidence_id}/custody")
def get_case_evidence_custody(case_id: str, evidence_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case
    from evidence_authenticity_store import list_custody_events

    assert_case(user["id"], case_id)
    return {"events": list_custody_events(user["id"], evidence_id, case_id=case_id)}


@app.get("/evidence/{evidence_id}/custody")
def get_standalone_evidence_custody(evidence_id: str, user: dict = Depends(current_user)):
    from evidence_authenticity_store import get_standalone_analysis, list_custody_events

    if not get_standalone_analysis(user["id"], evidence_id):
        raise HTTPException(status_code=404, detail="Standalone evidence analysis not found")
    return {"events": list_custody_events(user["id"], evidence_id)}


@app.post("/cases/{case_id}/evidence/{evidence_id}/audit-report/json")
def export_case_evidence_audit_json(case_id: str, evidence_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case
    from evidence_authenticity_store import get_latest_analysis, list_custody_events, append_custody_event, save_audit_report
    from audit_report import build_canonical_audit_report, finalize_report_hash

    assert_case(user["id"], case_id)
    analysis = get_latest_analysis(user["id"], case_id, evidence_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Evidence analysis not found")
    report = finalize_report_hash(build_canonical_audit_report(
        analysis=analysis,
        custody_events=list_custody_events(user["id"], evidence_id, case_id=case_id),
        case_id=case_id,
        generated_by=user["id"],
    ))
    append_custody_event(
        user["id"], evidence_id, "REPORT_EXPORTED",
        case_id=case_id,
        analysis_version=analysis.get("analysis_version"),
        details={"format": "JSON", "report_sha256": report["report_sha256"]},
    )
    save_audit_report(
        user["id"], report_id=report["report_id"], evidence_id=evidence_id,
        analysis_id=analysis.get("analysis_id"), case_id=case_id,
        report_format="JSON", report_sha256=report["report_sha256"],
        generated_at=report["generated_at"],
    )
    return JSONResponse(content=report)


@app.post("/evidence/{evidence_id}/audit-report/json")
def export_standalone_evidence_audit_json(evidence_id: str, user: dict = Depends(current_user)):
    from evidence_authenticity_store import get_standalone_analysis, list_custody_events, append_custody_event, save_audit_report
    from audit_report import build_canonical_audit_report, finalize_report_hash

    analysis = get_standalone_analysis(user["id"], evidence_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Standalone evidence analysis not found")
    report = finalize_report_hash(build_canonical_audit_report(
        analysis=analysis,
        custody_events=list_custody_events(user["id"], evidence_id),
        case_id="standalone",
        generated_by=user["id"],
    ))
    append_custody_event(
        user["id"], evidence_id, "REPORT_EXPORTED",
        analysis_version=analysis.get("analysis_version"),
        details={"format": "JSON", "report_sha256": report["report_sha256"]},
    )
    save_audit_report(
        user["id"], report_id=report["report_id"], evidence_id=evidence_id,
        analysis_id=analysis.get("analysis_id"), case_id="standalone",
        report_format="JSON", report_sha256=report["report_sha256"],
        generated_at=report["generated_at"],
    )
    return JSONResponse(content=report)


@app.post("/cases/{case_id}/evidence/{evidence_id}/audit-report/pdf")
def export_case_evidence_audit_pdf(case_id: str, evidence_id: str, background_tasks: BackgroundTasks, user: dict = Depends(current_user)):
    import tempfile
    from case_workspace import assert_case
    from evidence_authenticity_store import get_latest_analysis, list_custody_events, append_custody_event, save_audit_report
    from audit_report import build_canonical_audit_report, finalize_report_hash, render_audit_pdf

    assert_case(user["id"], case_id)
    analysis = get_latest_analysis(user["id"], case_id, evidence_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Evidence analysis not found")
    report = finalize_report_hash(build_canonical_audit_report(
        analysis=analysis,
        custody_events=list_custody_events(user["id"], evidence_id, case_id=case_id),
        case_id=case_id,
        generated_by=user["id"],
    ))
    fd, temp_name = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    pdf_path = Path(temp_name)
    report = render_audit_pdf(report, pdf_path)
    save_audit_report(
        user["id"], report_id=report["report_id"], evidence_id=evidence_id,
        analysis_id=analysis.get("analysis_id"), case_id=case_id,
        report_format="PDF", report_sha256=report["report_sha256"],
        generated_at=report["generated_at"],
    )
    append_custody_event(
        user["id"], evidence_id, "REPORT_EXPORTED",
        case_id=case_id,
        analysis_version=analysis.get("analysis_version"),
        details={"format": "PDF", "report_id": report["report_id"], "report_sha256": report["report_sha256"]},
    )
    background_tasks.add_task(pdf_path.unlink, missing_ok=True)
    return FileResponse(pdf_path, media_type="application/pdf", filename=f"evidence-audit-{evidence_id}.pdf")


@app.post("/evidence/{evidence_id}/audit-report/pdf")
def export_standalone_evidence_audit_pdf(evidence_id: str, background_tasks: BackgroundTasks, user: dict = Depends(current_user)):
    import tempfile
    from evidence_authenticity_store import get_standalone_analysis, list_custody_events, append_custody_event, save_audit_report
    from audit_report import build_canonical_audit_report, finalize_report_hash, render_audit_pdf

    analysis = get_standalone_analysis(user["id"], evidence_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Standalone evidence analysis not found")
    report = finalize_report_hash(build_canonical_audit_report(
        analysis=analysis,
        custody_events=list_custody_events(user["id"], evidence_id),
        case_id="standalone",
        generated_by=user["id"],
    ))
    fd, temp_name = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    pdf_path = Path(temp_name)
    report = render_audit_pdf(report, pdf_path)
    save_audit_report(
        user["id"], report_id=report["report_id"], evidence_id=evidence_id,
        analysis_id=analysis.get("analysis_id"), case_id="standalone",
        report_format="PDF", report_sha256=report["report_sha256"],
        generated_at=report["generated_at"],
    )
    append_custody_event(
        user["id"], evidence_id, "REPORT_EXPORTED",
        analysis_version=analysis.get("analysis_version"),
        details={"format": "PDF", "report_id": report["report_id"], "report_sha256": report["report_sha256"]},
    )
    background_tasks.add_task(pdf_path.unlink, missing_ok=True)
    return FileResponse(pdf_path, media_type="application/pdf", filename=f"evidence-audit-{evidence_id}.pdf")


@app.get("/cases/{case_id}/evidence-authenticity-summary")
def get_case_evidence_authenticity_summary(case_id: str, user: dict = Depends(current_user)):
    from case_workspace import assert_case, list_documents
    from evidence_authenticity_store import get_latest_analysis

    assert_case(user["id"], case_id)
    docs = list_documents(user["id"], case_id)
    items = []
    for idx, d in enumerate(docs, start=1):
        evd_id = str(d.get("id"))
        latest = get_latest_analysis(user["id"], case_id, evd_id)
        items.append({
            "document_id": evd_id,
            "filename": d.get("name"),
            "file_hash": d.get("file_hash"),
            "analysis": latest,
        })
    return {"case_id": case_id, "items": items}


@app.post("/evidence/analyze-standalone")
async def analyze_standalone_evidence(file: UploadFile = File(...), user: dict = Depends(current_user)):
    """Screen a single uploaded evidence file directly from the front screen without creating a case."""
    import tempfile
    from pathlib import Path
    from evidence_authenticity import analyze_evidence_file, compute_sha256_bytes, make_evidence_id

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File exceeds 30 MB limit")

    safe_name = Path(file.filename or "evidence.bin").name
    upload_sha = compute_sha256_bytes(raw)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / safe_name
        tmp_path.write_bytes(raw)
        result = analyze_evidence_file(
            evidence_id=make_evidence_id("QUICK", (uuid.uuid4().int % 999999) + 1),
            case_id="standalone",
            user_id=user["id"],
            filename=safe_name,
            file_path=tmp_path,
            mime_type=file.content_type,
            source_type="STANDALONE",
        )
        from evidence_authenticity_store import save_standalone_analysis
        return save_standalone_analysis(user["id"], result)


@app.get("/cases/{case_id}/transitions")
def case_transitions_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_transitions
    return get_or_build_transitions(user["id"], case_id)


@app.get("/cases/{case_id}/intelligence/versions")
@app.get("/cases/{case_id}/intelligence/changes")
def case_intelligence_versions_get(case_id: str, user: dict = Depends(current_user)):
    from intelligence_versioning import get_intelligence_versions
    return get_intelligence_versions(user["id"], case_id)

# ── Feature 4: Automatic Case Timeline ───────────────────────────────────────
@app.get("/cases/{case_id}/timeline")
def case_timeline_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_timeline
    return get_or_build_timeline(user["id"], case_id, client=state.get("groq_client"))

# ── Feature 5: Cross-Document Contradiction Detector ─────────────────────────
@app.get("/cases/{case_id}/contradictions")
def case_contradictions_get(case_id: str, user: dict = Depends(current_user)):
    from case_engine import get_or_build_contradictions
    return get_or_build_contradictions(user["id"], case_id, client=state.get("groq_client"))

class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000, description="The legal question to ask")
    top_k: int = Field(3, ge=1, le=10, description="Number of passages to retrieve")
    verify: bool = Field(True, description="Whether to run citation verification")
    use_graph: bool = Field(False, description="Whether to use LangGraph StateGraph Corrective RAG with citation self-correction")


class SourceOut(BaseModel):
    case_name: str
    source_file: str
    score: float
    case_no: str | None = None
    text: str = ""  # the retrieved passage, so the UI can show/highlight it


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceOut]
    verification: dict | None = None
    not_found: bool = False      # best passage was below MIN_RETRIEVAL_SCORE
    statutory_fallback: bool = False  # answered using general statutory principles when not in corpus
    top_score: float | None = None
    threshold: float | None = None  # MIN_RETRIEVAL_SCORE in force
    weak_match: bool = False     # answered, but best score was below WEAK_RETRIEVAL_SCORE
    rewritten_query: str | None = None  # the LLM-rewritten search query (if different from original)
    graph_execution: dict | None = None  # LangGraph node trace and metadata if graph mode was used
    confidence_details: dict | None = None  # Calibrated Adaptive Confidence signals
    telemetry: dict | None = None           # Safe pipeline telemetry for RAG Explainability UI


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def root_status():
    return {"service": "LEXAI API", "status": "ok", "environment": LEXAI_ENV}


@app.get("/health")
def health():
    from rag_pipeline import _USE_GEMINI_EMBED
    embedding_mode = "gemini-embedding-001" if _USE_GEMINI_EMBED else "all-MiniLM-L6-v2"
    return {"status": "ok", "environment": LEXAI_ENV, "render_free_mode": RENDER_FREE_MODE,
            "embedding_mode": embedding_mode,
            "cache": cache_stats(),
            "redis": redis_health(),
            "storage": {"persistent": bool(supabase_repo.enabled() and supabase_repo.configured()) or not RENDER_FREE_MODE, "mode": "supabase" if supabase_repo.enabled() else ("ephemeral-demo" if RENDER_FREE_MODE else "local"), "supabase": supabase_repo.health()}, "limits": {"max_upload_files": MAX_UPLOAD_FILES, "max_upload_mb": MAX_UPLOAD_MB}, "capabilities": {"global_judgment_corpus": bool(GLOBAL_CORPUS_ENABLED and state.get("index") is not None), "private_case_rag": True, "developer_tools": DEVELOPER_TOOLS_ENABLED, "cross_encoder": bool(state.get("reranker") is not None), "low_memory_mode": LOW_MEMORY_MODE, "ocr": os.getenv("OCR_ENABLED","true").lower() in {"1","true","yes","on"}}, **runtime_diagnostics(len(state.get("records", [])), provider_status())}


@app.get("/health/live")
def health_live():
    """Liveness probe: verifies the FastAPI process is alive and receiving HTTP requests.
    Zero disk, DB, or AI calls."""
    return {"status": "alive", "timestamp": time.time(), "environment": LEXAI_ENV}


@app.get("/health/ready")
def health_ready():
    """Readiness probe: validates local storage, database accessibility, and configurations
    without invoking external LLMs or burning quota."""
    readiness = {
        "status": "ready",
        "database": True,
        "storage": True,
        "environment": LEXAI_ENV,
        "render_free_mode": RENDER_FREE_MODE,
    }
    checks = {}

    # 1. Check storage writable
    test_dir = os.path.join(os.getcwd(), "cases_storage")
    try:
        os.makedirs(test_dir, exist_ok=True)
        test_file = os.path.join(test_dir, ".health_check_tmp")
        with open(test_file, "w") as f:
            f.write("ok")
        os.remove(test_file)
        checks["storage_write"] = "ok"
    except Exception as e:
        checks["storage_write"] = f"error: {e}"
        readiness["storage"] = False
        readiness["status"] = "degraded"

    # 2. Check Database connectivity
    try:
        if supabase_repo.enabled() and supabase_repo.configured():
            db_health = supabase_repo.health()
            checks["database"] = db_health
            if db_health.get("status") == "error":
                readiness["database"] = False
                readiness["status"] = "degraded"
        else:
            import sqlite3
            conn = sqlite3.connect(os.getenv("CASE_DB_PATH", "cases.db"))
            conn.cursor().execute("SELECT 1")
            conn.close()
            checks["database"] = "sqlite_connected"
    except Exception as e:
        checks["database"] = f"error: {e}"
        readiness["database"] = False
        readiness["status"] = "degraded"

    # 3. Check Redis (optional — degraded, not failed, if unavailable)
    checks["redis"] = redis_health()

    readiness["checks"] = checks
    status_code = 200 if readiness["status"] in ("ready", "degraded") else 503
    return JSONResponse(status_code=status_code, content=readiness)


@app.api_route("/ping", methods=["GET", "HEAD"])
def ping():
    """Ultra-lightweight endpoint for uptime monitors and Vercel warm-up pings.
    Returns instantly without touching state, DB, or AI providers.
    Use this URL in UptimeRobot (free) to keep Render from sleeping.
    """
    return {"ok": True}


class RagRelevanceItem(BaseModel):
    judgment: str
    grade: int = Field(3, ge=0, le=3)

class RagEvalItem(BaseModel):
    query: str = Field(..., min_length=3, max_length=1600)
    relevant_files: list[str] = []
    relevant_cases: list[str] = []
    relevance: list[RagRelevanceItem] = []
    category: str | None = None
    difficulty: str | None = None
    auto_generated: bool = False
    needs_human_review: bool = False

class RagExperimentSettings(BaseModel):
    dense_candidates: int = Field(40, ge=5, le=200)
    bm25_candidates: int = Field(40, ge=5, le=200)
    rrf_candidates: int = Field(20, ge=5, le=100)
    final_k: int = Field(5, ge=1, le=20)
    rrf_k: int = Field(60, ge=1, le=200)
    rerank: bool = True

class RagEvalRequest(BaseModel):
    questions: list[RagEvalItem] = Field(..., min_length=1, max_length=200)
    top_k: int = Field(5, ge=1, le=20)
    settings: RagExperimentSettings | None = None

@app.get("/rag/inspect")
def rag_inspect(q: str = Query(..., min_length=3, max_length=1000), top_k: int = Query(5, ge=1, le=20), dense_candidates: int = Query(40, ge=5, le=200), bm25_candidates: int = Query(40, ge=5, le=200), rrf_candidates: int = Query(20, ge=5, le=100), rrf_k: int = Query(60, ge=1, le=200), rerank: bool = Query(True), user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    return inspect_query(q, state["index"], state["records"], state["embed_model"], state.get("reranker"), top_k, {"dense_candidates":dense_candidates,"bm25_candidates":bm25_candidates,"rrf_candidates":rrf_candidates,"final_k":top_k,"rrf_k":rrf_k,"rerank":rerank})

@app.get("/rag/benchmark/generate")
def rag_benchmark_generate(count: int = Query(100, ge=10, le=200), seed: int = Query(42, ge=0, le=999999), user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    if "records" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    return generate_benchmark(state["records"], count=count, seed=seed)

@app.get("/rag/benchmark/generate-realistic")
def rag_benchmark_generate_realistic(count: int = Query(100, ge=20, le=100), seed: int = Query(84, ge=0, le=999999), user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    if "records" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    return generate_realistic_benchmark(state["records"], count=count, seed=seed)

@app.post("/rag/evaluate")
def rag_evaluate(req: RagEvalRequest, user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    questions=[x.model_dump() for x in req.questions]
    return evaluate_retrieval(questions, state["index"], state["records"], state["embed_model"], state.get("reranker"), req.top_k, req.settings.model_dump() if req.settings else None)

@app.post("/rag/evaluate/jobs")
def rag_evaluate_start(req: RagEvalRequest, user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    questions=[x.model_dump() for x in req.questions]
    return start_benchmark_job(user["id"], questions, state["index"], state["records"], state["embed_model"], state.get("reranker"), req.top_k, req.settings.model_dump() if req.settings else None)

@app.get("/rag/evaluate/jobs/{job_id}")
def rag_evaluate_status(job_id: str, user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    job=get_benchmark_job(user["id"], job_id)
    if not job: raise HTTPException(status_code=404, detail="Benchmark job not found.")
    return job

@app.post("/rag/evaluate/jobs/{job_id}/cancel")
def rag_evaluate_cancel(job_id: str, user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    job=cancel_benchmark_job(user["id"], job_id)
    if not job: raise HTTPException(status_code=404, detail="Benchmark job not found.")
    return job

@app.get("/rag/evaluate/jobs/{job_id}/result")
def rag_evaluate_result(job_id: str, user: dict = Depends(current_user)):
    _require_developer_tools()
    _require_global_corpus()
    job=get_benchmark_job(user["id"], job_id)
    if not job: raise HTTPException(status_code=404, detail="Benchmark job not found.")
    if job["status"] != "completed": raise HTTPException(status_code=409, detail=f"Benchmark is {job['status']}.")
    return benchmark_job_result(user["id"], job_id)

@app.post("/query/general", response_model=QueryResponse)
def query_general(req: QueryRequest, _rl: None = Depends(rate_limited())):
    """General AI mode: deliberately bypass the indexed judgment corpus.

    This endpoint does NOT run FAISS, BM25, RRF, cross-encoder retrieval or
    corpus citation verification. The 848 indexed judgments remain untouched.
    """
    system_prompt = (
        "You are LEXAI in General AI mode. Answer the user's legal question clearly, authoritatively, and cautiously. "
        "The indexed judgment knowledge base is intentionally disabled for this request. "
        "Do not invent case citations or claim that a proposition was verified against the local corpus. "
        "Distinguish general legal information from professional legal advice and encourage checking current authoritative law when appropriate.\n\n"
        "PRESENTATION FORMAT:\n"
        "- Structure your answer cleanly with Markdown headings (## Executive Summary, ## Statutory Framework, ## Judicial Principles, ## Practical Takeaways).\n"
        "- Use bullet points for tests and essential requirements.\n"
        "- Present statutory provisions or comparative rules in a clean Markdown table (| Subject / Provision | Relevant Law | Key Principle |) whenever explaining multiple elements."
    )
    primary = call_groq(
        state.get("groq_client"), req.question, system_prompt=system_prompt,
        max_tokens=1800, temperature=0.15
    )
    result = primary
    if not result.get("ok"):
        gem = call_gemini(f"{system_prompt}\n\nUSER QUESTION:\n{req.question}", purpose="reason")
        if gem.get("ok"):
            result = gem
    if not result.get("ok"):
        raise HTTPException(status_code=502, detail="General AI provider is temporarily unavailable. Please try again shortly.")
    return QueryResponse(
        answer=result["text"], sources=[], verification=None, not_found=False,
        statutory_fallback=True, top_score=None, threshold=None, weak_match=False, rewritten_query=None
    )


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest, _rl: None = Depends(rate_limited())):
    if not GLOBAL_CORPUS_ENABLED or state.get("index") is None:
        return query_general(req, _rl)

    if req.use_graph:
        from graphs.rag_graph import run_legal_rag_graph
        return run_legal_rag_graph(
            query=req.question,
            index=state["index"],
            records=state["records"],
            embed_model=state["embed_model"],
            client=state["groq_client"],
            top_k=req.top_k,
            verify=req.verify,
            rerank=state.get("reranker") is not None,
            reranker_model=state.get("reranker"),
        )

    result = answer_query(
        query=req.question,
        index=state["index"],
        records=state["records"],
        embed_model=state["embed_model"],
        client=state["groq_client"],
        top_k=req.top_k,
        verify=req.verify,
        rerank=state.get("reranker") is not None,
        reranker_model=state.get("reranker"),
    )
    return result


@app.post("/query/graph", response_model=QueryResponse)
def query_graph(req: QueryRequest, _rl: None = Depends(rate_limited())):
    """Executes the Corrective Legal RAG (CRAG) workflow orchestrated via LangGraph StateGraph,
    including an Evaluator-Optimizer feedback loop for citation self-correction.
    """
    _require_global_corpus()
    from graphs.rag_graph import run_legal_rag_graph
    return run_legal_rag_graph(
        query=req.question,
        index=state["index"],
        records=state["records"],
        embed_model=state["embed_model"],
        client=state["groq_client"],
        top_k=req.top_k,
        verify=req.verify,
        rerank=state.get("reranker") is not None,
        reranker_model=state.get("reranker"),
    )


# ---------------------------------------------------------------------------
# STREAMING ENDPOINT (SSE)
# ---------------------------------------------------------------------------
@app.post("/query/stream")
def query_stream(req: QueryRequest, _rl: None = Depends(rate_limited())):
    """Stream the RAG answer token-by-token via Server-Sent Events."""
    if not GLOBAL_CORPUS_ENABLED or state.get("index") is None:
        def general_stream_fallback():
            res = query_general(req, _rl)
            yield f"event: token\ndata: {json.dumps(res.answer)}\n\n"
            yield f"event: done\ndata: {json.dumps({'answer': res.answer, 'not_found': False, 'statutory_fallback': True})}\n\n"
        return StreamingResponse(general_stream_fallback(), media_type="text/event-stream")

    def event_generator():
        yield from answer_query_stream(
            query=req.question,
            index=state["index"],
            records=state["records"],
            embed_model=state["embed_model"],
            client=state["groq_client"],
            top_k=req.top_k,
            verify=req.verify,
            rerank=state.get("reranker") is not None,
            reranker_model=state.get("reranker"),
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable nginx buffering if proxied
        },
    )


# ---------------------------------------------------------------------------
# FEEDBACK ENDPOINTS
# ---------------------------------------------------------------------------
class FeedbackRequest(BaseModel):
    question: str = Field(..., max_length=1000)
    answer: str = Field(..., max_length=30000)
    rating: int = Field(..., ge=-1, le=1, description="1 = thumbs up, -1 = thumbs down")
    comment: str | None = Field(None, max_length=2000)
    top_score: float | None = None
    weak_match: bool = False
    not_found: bool = False
    sources: list[dict] = []
    correct_source: str | None = Field(None, max_length=500)
    event_type: str = Field("answer_rating", pattern="^(answer_rating|correct_source)$")


class FeedbackResponse(BaseModel):
    status: str
    id: int


@app.post("/feedback", response_model=FeedbackResponse)
def submit_feedback(
    req: FeedbackRequest,
    _rl: None = Depends(rate_limited("feedback", "FEEDBACK_RATE_PER_MIN", "FEEDBACK_RATE_PER_DAY",
                                     20, 200, use_global=False)),
):
    """Submit thumbs up/down feedback on an answer."""
    fid = feedback.add(
        question=req.question,
        answer=req.answer,
        rating=req.rating,
        comment=req.comment,
        top_score=req.top_score,
        weak_match=req.weak_match,
        not_found=req.not_found,
        sources=req.sources,
        query_type=feedback_query_type(req.question),
        correct_source=req.correct_source,
        event_type=req.event_type,
    )
    return {"status": "ok", "id": fid}


@app.get("/feedback/summary", dependencies=[Depends(require_admin)])
def feedback_summary():
    """Aggregate feedback stats."""
    return feedback.summary()


@app.get("/feedback/recent", dependencies=[Depends(require_admin)])
def feedback_recent(limit: int = Query(50, ge=1, le=500)):
    """Recent feedback entries (for admin/debug)."""
    return feedback.recent(limit)


@app.get("/feedback/learning", dependencies=[Depends(require_admin)])
def feedback_learning(q: str = Query("general legal question", max_length=1000)):
    """Explain the bounded contextual-bandit adjustment for diagnostics."""
    return feedback_profile_adjustment(q)


# ---------------------------------------------------------------------------
# DOCUMENT MANAGEMENT ENDPOINTS
# ---------------------------------------------------------------------------
class DocumentOut(BaseModel):
    filename: str
    case_name: str | None = None
    court: str | None = None
    case_no: str | None = None
    chunk_count: int = 0


@app.get("/documents", response_model=list[DocumentOut])
def list_documents():
    _require_global_corpus()
    """List all indexed documents with their metadata and chunk counts."""
    records = state.get("records", [])

    # Aggregate metadata per source file
    doc_map: dict[str, dict] = {}
    for r in records:
        fname = r.get("source_file", "")
        if fname not in doc_map:
            doc_map[fname] = {
                "filename": fname,
                "case_name": r.get("case_name"),
                "court": r.get("court"),
                "case_no": r.get("case_no"),
                "chunk_count": 0,
            }
        doc_map[fname]["chunk_count"] += 1

    # Also include any PDFs in the judgments/ folder that aren't indexed yet
    if os.path.isdir(JUDGMENTS_DIR):
        for pdf_path in glob.glob(os.path.join(JUDGMENTS_DIR, "*.pdf")) + glob.glob(os.path.join(JUDGMENTS_DIR, "*.PDF")):
            fname = os.path.basename(pdf_path)
            if fname not in doc_map:
                doc_map[fname] = {
                    "filename": fname,
                    "case_name": None,
                    "court": None,
                    "case_no": None,
                    "chunk_count": 0,
                }

    return sorted(doc_map.values(), key=lambda d: d["filename"])


class SimilarRequest(BaseModel):
    source_file: str | None = Field(None, max_length=300, description="Judgment to find neighbours of (excluded from results)")
    text: str | None = Field(None, max_length=4000, description="Optional passage; if given, search by this text instead of the whole judgment")
    limit: int = Field(8, ge=1, le=20)


class SimilarCaseOut(BaseModel):
    source_file: str
    case_name: str | None = None
    case_no: str | None = None
    court: str | None = None
    decision_date: str | None = None
    score: float                    # similarity of the document's best-matching chunk
    matched_chunks: int             # how many of the top-500 chunk hits fall in this document
    snippet: str = ""
    text: str = ""


class SimilarResponse(BaseModel):
    basis: str                      # "passage" or "document"
    source_file: str | None = None
    results: list[SimilarCaseOut]


@app.post("/similar", response_model=SimilarResponse)
def similar_cases(
    req: SimilarRequest,
    _rl: None = Depends(rate_limited("similar", "SIMILAR_RATE_PER_MIN", "SIMILAR_RATE_PER_DAY",
                                     30, 500, use_global=False)),
):
    _require_global_corpus()
    """Judgments similar to a passage or to a whole judgment, grouped by document
    (one row per case, ranked by its best-matching passage). No LLM call."""
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    if not (req.text and req.text.strip()) and not req.source_file:
        raise HTTPException(status_code=422, detail="Provide `text` or `source_file`.")
    try:
        return find_similar(
            state["index"], state["records"], state["embed_model"],
            source_file=req.source_file, text=req.text, limit=req.limit,
        )
    except UnknownDocument:
        raise HTTPException(status_code=404, detail=f"'{req.source_file}' is not in the index.")


@app.get("/documents/{filename}/chunks")
def get_document_chunks(filename: str):
    """Return all indexed chunks for a specific document."""
    records = state.get("records", [])
    chunks = [
        {
            "chunk_id": r["chunk_id"],
            "text": r.get("raw_text", r.get("text", "")),
            "case_name": r.get("case_name"),
            "case_no": r.get("case_no"),
            "legal_role": annotate_record(r).get("legal_role", "UNKNOWN"),
            "legal_role_confidence": r.get("legal_role_confidence", 0.0),
        }
        for r in records
        if r.get("source_file") == filename
    ]
    if not chunks:
        raise HTTPException(status_code=404, detail=f"No chunks found for '{filename}'")
    return {"filename": filename, "chunk_count": len(chunks), "chunks": chunks}


@app.delete("/documents/{filename}", dependencies=[Depends(require_admin)])
def delete_document(filename: str):
    """Remove a document from the index (admin only).

    The stored vectors of the remaining chunks are kept (FAISS reconstruct),
    so nothing is re-embedded -- deleting from a 60,000-chunk index takes
    seconds, not minutes. The new index is saved BEFORE it replaces the
    in-memory one, so a failed save leaves the running server unchanged.
    """
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")

    with index_lock:
        records = state["records"]
        old_index = state["index"]
        if old_index.ntotal != len(records):
            raise HTTPException(status_code=500, detail="Index and records are out of sync; restart the server.")

        keep_rows = [i for i, r in enumerate(records) if r.get("source_file") != filename]
        removed_count = len(records) - len(keep_rows)
        if removed_count == 0:
            raise HTTPException(status_code=404, detail=f"No indexed chunks found for '{filename}'")

        if keep_rows:
            vectors = old_index.reconstruct_n(0, old_index.ntotal)
            new_index = build_faiss_index(np.ascontiguousarray(vectors[keep_rows], dtype="float32"))
        else:
            new_index = faiss.IndexFlatIP(old_index.d)
        new_records = [records[i] for i in keep_rows]

        stale_bm25 = os.path.join(INDEX_DIR, "bm25.pkl")
        if os.path.exists(stale_bm25):
            os.remove(stale_bm25)
        save_index(new_index, new_records, state.get("model_name", "all-MiniLM-L6-v2"))
        state["index"], state["records"] = new_index, new_records

    pdf_path = os.path.join(JUDGMENTS_DIR, os.path.basename(filename))
    pdf_deleted = False
    if os.path.exists(pdf_path):
        try:
            os.remove(pdf_path)
            pdf_deleted = True
        except Exception:
            pass

    return {
        "status": "ok",
        "message": f"Removed {removed_count} chunks for '{filename}'.",
        "chunks_removed": removed_count,
        "total_chunks": len(new_records),
        "pdf_deleted": pdf_deleted,
    }


# ---------------------------------------------------------------------------
# UPLOAD ENDPOINT (existing, preserved)
# ---------------------------------------------------------------------------
class UploadResponse(BaseModel):
    status: str
    message: str
    uploaded_files: list[str]
    new_chunks_count: int
    total_chunks: int
    skipped: list[str] = []
    suggested_questions: list[str] = []
    source_filename: str = ""


def generate_sample_questions_for_doc(text_sample: str, meta: dict, client) -> list[str]:
    """Generate 4 focused legal questions directly answerable from this uploaded judgment."""
    case_name = meta.get("case_name") or "the judgment"
    court = meta.get("court") or "Court"
    prompt = (
        f"You are a senior Indian legal advocate and researcher.\n"
        f"Review this judgment text excerpt from '{case_name}' ({court}):\n\n"
        f"\"\"\"{text_sample[:3200]}\"\"\"\n\n"
        f"Generate exactly 4 insightful, specific legal questions that an advocate or researcher would ask "
        f"about this exact case. The questions should focus on the core legal issues decided, statutory provisions interpreted, "
        f"or the court's core ratio decidendi.\n"
        f"Return ONLY a valid JSON array of 4 question strings. Example:\n"
        f"[\"What was the court's finding on...?\", \"How did the court interpret Section...?\", ...]"
    )
    try:
        completion = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": "You are a legal research assistant. Always output a pure JSON list of strings."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=400,
        )
        raw = completion.choices[0].message.content.strip()
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()
        questions = json.loads(raw)
        if isinstance(questions, list) and len(questions) >= 2:
            return [str(q).strip() for q in questions[:4] if str(q).strip()]
    except Exception as e:
        logger.warning(f"Error in LLM question generation: {e}")

    # Fallback based on metadata
    clean_name = meta.get("case_name") or "this case"
    return [
        f"What was the core ratio decidendi and final decision in {clean_name}?",
        f"Which statutory provisions and precedents were primarily relied upon in {clean_name}?",
        f"What were the key submissions and arguments raised by the parties?",
        f"What legal doctrine or standard of proof was reaffirmed by the court in {clean_name}?",
    ]


def _ingest_pdf(contents: bytes, filename: str):
    """Save one uploaded PDF and turn it into chunk records. Runs in a worker
    thread (PDF parsing is CPU-bound). Returns (records, skip_reason)."""
    save_path = os.path.join(JUDGMENTS_DIR, filename)
    with open(save_path, "wb") as f:
        f.write(contents)
    from ocr_extraction import extract_text_and_head_with_ocr
    raw_full, raw_head, page_records, extraction_summary = extract_text_and_head_with_ocr(save_path)
    cleaned = clean_text(raw_full)
    if not cleaned:
        os.remove(save_path)
        return [], "no extractable text (scanned image?)"

    meta = extract_metadata(cleaned, filename, raw_head=raw_head)
    header = build_contextual_header(meta)
    records = []
    for i, chunk in enumerate(chunk_text(cleaned)):
        rec = {
            "chunk_id": f"{filename}::chunk{i}",
            "text": f"{header}\n{chunk}" if header else chunk,
            "raw_text": chunk,
            "case_name": meta["case_name"],
            "court": meta["court"],
            "case_no": meta["case_no"],
            "neutral_citation": meta.get("neutral_citation"),
            "decision_date": meta.get("decision_date"),
            "bench": meta.get("bench"),
            "scr_citation": meta.get("scr_citation"),
            "source_file": filename,
            "extraction_method": extraction_summary.get("method", "native"),
            "ocr_pages": extraction_summary.get("ocr_pages", 0),
            "extraction_failed_pages": extraction_summary.get("failed_pages", []),
        }
        records.append(annotate_record(rec))
    return records, None


def _commit_records(new_records: list):
    """Embed and add new chunks to the live index (admin only, one at a time)."""
    with index_lock:
        embeddings = state["embed_model"].encode(
            [r["text"] for r in new_records], batch_size=64, show_progress_bar=False,
            convert_to_numpy=True, normalize_embeddings=True,
        ).astype("float32")

        index = state["index"]
        all_records = list(state["records"]) + new_records

        # Rebuild BM25 for the new record list BEFORE publishing it, so queries
        # arriving mid-upload hit the cache instead of rebuilding it themselves.
        stale_bm25 = os.path.join(INDEX_DIR, "bm25.pkl")
        if os.path.exists(stale_bm25):
            os.remove(stale_bm25)
        build_or_load_bm25(all_records, index_dir=INDEX_DIR)

        # Publish records first, vectors second: a query that races in between
        # sees records without vectors (harmless, they only match via BM25)
        # rather than vectors without records (an IndexError).
        state["records"] = all_records
        index.add(embeddings)
        save_index(index, all_records, state.get("model_name", "all-MiniLM-L6-v2"))
        return len(all_records)


@app.post("/upload", response_model=UploadResponse)
async def upload_files(files: list[UploadFile] = File(...), replace_existing: bool = Query(False)):
    """Upload judgment PDFs and index them incrementally.

    Rejects non-PDFs, files over MAX_UPLOAD_MB, more than MAX_UPLOAD_FILES per
    call, and filenames that are already indexed (delete the old one first --
    re-adding the same name would silently duplicate its chunks).
    """
    if "index" not in state:
        raise HTTPException(status_code=503, detail="Index not loaded yet.")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(status_code=413, detail=f"At most {MAX_UPLOAD_FILES} files per upload.")

    os.makedirs(JUDGMENTS_DIR, exist_ok=True)
    existing = {r["source_file"] for r in state["records"]}
    saved, skipped, new_records = [], [], []

    for file in files:
        filename = os.path.basename(file.filename or "")
        if not filename.lower().endswith(".pdf") or filename.startswith("."):
            skipped.append(f"{filename or '(no name)'}: not a PDF")
            continue
        if filename in saved:
            skipped.append(f"{filename}: selected more than once")
            continue
        if filename in existing and not replace_existing:
            skipped.append(f"{filename}: already indexed")
            continue
        contents = await file.read()
        if len(contents) > MAX_UPLOAD_MB * 1024 * 1024:
            skipped.append(f"{filename}: larger than {MAX_UPLOAD_MB} MB")
            continue
        if not contents.startswith(b"%PDF"):
            skipped.append(f"{filename}: not a valid PDF file")
            continue
        records, reason = await run_in_threadpool(_ingest_pdf, contents, filename)
        if reason:
            skipped.append(f"{filename}: {reason}")
            continue
        saved.append(filename)
        new_records.extend(records)

    if not new_records:
        return UploadResponse(
            status="ok",
            message="Nothing was indexed." + (" See 'skipped' for why." if skipped else ""),
            uploaded_files=saved, new_chunks_count=0,
            total_chunks=len(state["records"]), skipped=skipped,
        )

    # Replacement is explicit: remove old chunks only after the replacement PDF
    # has been parsed successfully, so a bad upload cannot destroy a good index.
    if replace_existing:
        replacing = {name for name in saved if name in existing}
        if replacing:
            with index_lock:
                records = state["records"]
                old_index = state["index"]
                keep_rows = [i for i, r in enumerate(records) if r.get("source_file") not in replacing]
                if keep_rows:
                    vectors = old_index.reconstruct_n(0, old_index.ntotal)
                    new_index = build_faiss_index(np.ascontiguousarray(vectors[keep_rows], dtype="float32"))
                else:
                    new_index = faiss.IndexFlatIP(old_index.d)
                new_base_records = [records[i] for i in keep_rows]
                stale_bm25 = os.path.join(INDEX_DIR, "bm25.pkl")
                if os.path.exists(stale_bm25):
                    os.remove(stale_bm25)
                save_index(new_index, new_base_records, state.get("model_name", "all-MiniLM-L6-v2"))
                state["index"], state["records"] = new_index, new_base_records

    suggested_questions = []
    if new_records and state.get("groq_client"):
        sample_text = "\n".join([r.get("raw_text", "") for r in new_records[:3]])
        meta_info = {
            "case_name": new_records[0].get("case_name"),
            "court": new_records[0].get("court")
        }
        suggested_questions = await run_in_threadpool(
            generate_sample_questions_for_doc, sample_text, meta_info, state["groq_client"]
        )

    total = await run_in_threadpool(_commit_records, new_records)
    return UploadResponse(
        status="ok",
        message=f"Indexed {len(saved)} file(s)" + (f", skipped {len(skipped)}." if skipped else "."),
        uploaded_files=saved, new_chunks_count=len(new_records),
        total_chunks=total, skipped=skipped,
        suggested_questions=suggested_questions,
        source_filename=saved[0] if saved else "",
    )


# ---------------------------------------------------------------------------
# LEGAL INTELLIGENCE ENDPOINTS
# ---------------------------------------------------------------------------
from legal_intelligence import (
    check_precedent_status,
    extract_ratio_and_obiter,
    generate_legal_draft,
    DRAFT_TEMPLATES,
    analyze_citizen_incident,
)


@app.get("/precedent/check")
def check_precedent(case_name: str = Query(..., min_length=2, max_length=300),
                     _rl: None = Depends(rate_limited())):
    """Check if a case is Good Law, Distinguished, or Overruled."""
    client = state.get("groq_client")
    return check_precedent_status(case_name, client)


class RatioObiterRequest(BaseModel):
    case_name: str = Field(..., max_length=300)
    passage: str = Field(..., max_length=8000)


@app.post("/analyze/ratio-obiter")
def analyze_ratio_obiter(req: RatioObiterRequest, _rl: None = Depends(rate_limited())):
    """Dissect a judgment passage into binding Ratio Decidendi and non-binding Obiter Dicta."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    return extract_ratio_and_obiter(req.case_name, req.passage, client)


@app.get("/draft/templates")
def list_draft_templates():
    """List available court-ready legal draft templates."""
    return [
        {"id": k, "title": v["title"], "description": v["description"], "forum": v["forum"]}
        for k, v in DRAFT_TEMPLATES.items()
    ]


class DraftRequest(BaseModel):
    draft_type: str = Field("ni_act_138", description="Template key from /draft/templates")
    facts: str = Field(..., max_length=8000, description="Factual background or client instructions")
    citations: list[str] = Field(default_factory=list, max_length=20, description="List of precedents to incorporate")
    petitioner: str | None = Field(None, max_length=200, description="Complainant / Petitioner name")
    respondent: str | None = Field(None, max_length=200, description="Accused / Respondent name")


@app.post("/draft/generate")
def generate_court_draft(req: DraftRequest, _rl: None = Depends(rate_limited())):
    """Generate a structured, court-ready Indian legal draft (Section 138, Bail, Recovery, etc.)."""
    if req.draft_type not in DRAFT_TEMPLATES:
        raise HTTPException(status_code=400, detail=f"Unknown draft_type. Choose one of: {sorted(DRAFT_TEMPLATES)}")
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    parties = {"petitioner": req.petitioner, "respondent": req.respondent}
    return generate_legal_draft(
        draft_type=req.draft_type,
        facts=req.facts,
        citations=req.citations,
        client=client,
        parties=parties,
    )


class CitizenAdviceRequest(BaseModel):
    incident: str = Field(..., min_length=10, max_length=5000, description="Everyday citizen incident or grievance")
    lang: str = Field("en", description="Language for advice: 'en' (English) or 'hi' (Hindi)")


@app.post("/citizen-advice")
def get_citizen_advice(req: CitizenAdviceRequest, _rl: None = Depends(rate_limited())):
    """Analyze everyday citizen legal problems and return applicable laws, rights, and action roadmap."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    return analyze_citizen_incident(
        incident=req.incident,
        client=client,
        index=state.get("index"),
        records=state.get("records"),
        embed_model=state.get("embed_model"),
        lang=req.lang,
    )


# ─── BNS ↔ IPC Transition Lens ──────────────────────────────────────────────

class BnsAnalyzeRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)

@app.get("/bns-lens/quick")
def bns_quick_search(q: str = Query("", max_length=200)):
    """Fast local transition search between IPC/CrPC/IEA and BNS/BNSS/BSA."""
    from bns_lens import quick_search_transition
    return {"status": "ok", "query": q, "results": quick_search_transition(q)}

@app.post("/bns-lens/analyze")
def bns_deep_analyze(req: BnsAnalyzeRequest, _rl: None = Depends(rate_limited())):
    """Deep-dive comparative analysis between old criminal law and new 2024 statutes."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    from bns_lens import analyze_transition_with_llm
    return analyze_transition_with_llm(req.query, groq_client=client)


# ─── Scan My Notice / Contract Analyzer ─────────────────────────────────────

@app.post("/analyze-document")
async def analyze_document_upload(
    file: UploadFile = File(...),
    _rl: None = Depends(rate_limited()),
):
    """Scan and analyze an uploaded legal notice, contract, or agreement (PDF/TXT)."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")

    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large (limit: 15MB)")

    from document_analyzer import extract_text_from_file_bytes, analyze_legal_document
    extracted_text = extract_text_from_file_bytes(content, file.filename or "doc.pdf")
    if not extracted_text:
        raise HTTPException(status_code=400, detail="Could not extract readable text from document.")

    return analyze_legal_document(extracted_text, filename=file.filename or "notice.pdf", groq_client=client)





class CaseNoteRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=20000)
    kind: str = Field('note', max_length=40)

class ArgumentRequest(BaseModel):
    side: str = Field(..., pattern='^(prosecution|defence|petitioner|respondent)$')
    issue: str = Field(..., min_length=3, max_length=2000)

@app.get('/cases/{case_id}/overview')
def case_overview(case_id: str, user: dict = Depends(current_user)):
    return overview(user['id'],case_id)

@app.get('/cases/{case_id}/notes')
def case_notes(case_id: str, user: dict = Depends(current_user)):
    return {'notes':list_notes(user['id'],case_id)}

@app.post('/cases/{case_id}/notes')
def case_note_add(case_id: str, req: CaseNoteRequest, user: dict = Depends(current_user)):
    return {'note':add_note(user['id'],case_id,req.title,req.content,req.kind)}

@app.delete('/cases/{case_id}/notes/{note_id}')
def case_note_delete(case_id: str, note_id: str, user: dict = Depends(current_user)):
    delete_note(user['id'],case_id,note_id); return {'ok':True}

@app.post('/cases/{case_id}/argument')
def case_argument(case_id: str, req: ArgumentRequest, user: dict = Depends(current_user), _rl: None = Depends(rate_limited('case_argument', 'CASE_ARGUMENT_PER_MIN', 'CASE_ARGUMENT_PER_DAY', 6, 80, use_global=False))):
    # build_argument calls ask_case which lazy-loads embed_model; pass None if not resident.
    # When global index is unavailable, ask_case gracefully falls back to case-only mode inside build_argument.
    return build_argument(user['id'],case_id,req.side,req.issue,state['groq_client'],state.get('embed_model'),state.get('reranker'),state.get('index'),state.get('records') or [])

@app.post('/cases/{case_id}/brief')
def case_brief(case_id: str, user: dict = Depends(current_user), _rl: None = Depends(rate_limited('case_brief', 'CASE_BRIEF_PER_MIN', 'CASE_BRIEF_PER_DAY', 4, 40, use_global=False))):
    return intelligence_brief(user['id'],case_id)

class CaseMootRequest(BaseModel):
    issue: str = Field(..., min_length=3, max_length=3000)

@app.post('/cases/{case_id}/moot-court')
def case_moot(case_id: str, req: CaseMootRequest, user: dict = Depends(current_user), _rl: None = Depends(rate_limited('case_moot', 'CASE_MOOT_PER_MIN', 'CASE_MOOT_PER_DAY', 3, 30, use_global=False))):
    """Moot Court grounded on private case documents.
    Uses the FULL global corpus pipeline (FAISS + BM25 + Hybrid RRF + CrossEncoder)
    running on the user's private case index — isolated per user/case, same stack."""
    from private_case_rag import get_case_index

    client = state.get('groq_client')
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail='Configure GEMINI_API_KEY or GROQ_API_KEY')

    # 1. Load private case FAISS+BM25 index (builds it on first call, cached after)
    try:
        private_index, private_records = get_case_index(user['id'], case_id, state.get('embed_model'))
    except HTTPException:
        raise
    except Exception as ex:
        logger.warning(f'Private case index load failed for case {case_id}: {ex}')
        private_index, private_records = None, []

    # 2. Retrieve grounded passages using private corpus (+ global if available)
    _mode = 'both' if state.get('index') is not None else 'case'
    grounded = ask_case(
        user['id'], case_id, req.issue, _mode, 5, True,
        state.get('embed_model'), state.get('reranker'), client,
        state.get('index'), state.get('records') or []
    )
    context = '\n'.join(
        f"- {s.get('scope')}: {s.get('source_file')} p.{s.get('page') or '-'}: {s.get('text','')[:450]}"
        for s in grounded.get('sources', [])
    )
    dispute = f"{req.issue}\n\nCASE-SPECIFIC VERIFIED RETRIEVAL CONTEXT:\n{context}"

    # 3. Run full LangGraph moot court debate with private index as the RAG backbone.
    #    Priority: private case index > global index > text-only (never 503)
    active_index = private_index if private_records else state.get('index')
    active_records = private_records if private_records else (state.get('records') or [])

    result = run_moot_court_debate(
        dispute,
        active_index,
        active_records,
        state.get('embed_model'),
        client,
    )
    result['case_sources'] = grounded.get('sources', [])
    result['retrieval_mode'] = (
        'private_case_index' if private_records
        else 'global_index' if state.get('index')
        else 'text_only'
    )
    return result


class MootCourtRequest(BaseModel):
    dispute: str = Field(..., min_length=10, max_length=4000, description="Legal proposition or case facts to debate")
    use_graph: bool = Field(True, description="Whether to orchestrate the debate via LangGraph StateGraph multi-agent workflow")


@app.post("/moot-court")
def simulate_moot_court(
    req: MootCourtRequest,
    _rl: None = Depends(rate_limited("moot", "MOOT_RATE_PER_MIN", "MOOT_RATE_PER_DAY", 6, 100, use_global=False)),
):
    """Run an adversarial moot court debate: Petitioner vs Respondent vs Bench."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    try:
        return run_moot_court_debate(
            dispute=req.dispute,
            index=state.get("index"),
            records=state.get("records") or [],
            embed_model=state.get("embed_model"),
            groq_client=client,
            use_graph=req.use_graph,
        )
    except Exception as e:
        logger.error(f"Moot court debate failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Moot court simulation failed: {str(e)}")


@app.post("/moot-court/graph")
def simulate_moot_court_graph(
    req: MootCourtRequest,
    _rl: None = Depends(rate_limited("moot", "MOOT_RATE_PER_MIN", "MOOT_RATE_PER_DAY", 6, 100, use_global=False)),
):
    """Explicit endpoint to execute the LangGraph StateGraph multi-agent courtroom debate."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    try:
        from graphs.moot_court_graph import run_moot_court_graph
        return run_moot_court_graph(
            dispute=req.dispute,
            index=state.get("index"),
            records=state.get("records") or [],
            embed_model=state.get("embed_model"),
            groq_client=client,
        )
    except Exception as e:
        logger.error(f"LangGraph Moot court execution failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Moot court simulation failed: {str(e)}")


class InterlocutoryRequest(BaseModel):
    dispute: str = Field(..., max_length=4000)
    target_counsel: str = Field("respondent", description="petitioner or respondent")
    counsel_argument: str = Field(..., max_length=8000)
    judge_question: str = Field(..., min_length=3, max_length=2000)
    citations: list[dict] = Field(default_factory=list)


@app.post("/moot-court/interlocutory")
def interlocutory_question(
    req: InterlocutoryRequest,
    _rl: None = Depends(rate_limited("moot_q", "MOOT_Q_PER_MIN", "MOOT_Q_PER_DAY", 15, 200, use_global=False)),
):
    """Answer a judicial question posed from the Bench to either counsel."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    try:
        return answer_interlocutory_query(
            dispute=req.dispute,
            target_counsel=req.target_counsel,
            counsel_argument=req.counsel_argument,
            judge_question=req.judge_question,
            citations=req.citations,
            groq_client=client,
        )
    except Exception as e:
        logger.error(f"Interlocutory Q&A failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to query counsel: {str(e)}")


class HumanCounselRequest(BaseModel):
    dispute: str = Field(..., min_length=10, max_length=4000, description="Legal proposition or facts to debate")
    user_role: str = Field("petitioner", description="petitioner or respondent")
    user_argument: str = Field(..., min_length=15, max_length=8000, description="Oral submission drafted by human advocate")


@app.post("/moot-court/human-counsel")
def human_vs_ai_moot_court(
    req: HumanCounselRequest,
    _rl: None = Depends(rate_limited("moot_h", "MOOT_H_PER_MIN", "MOOT_H_PER_DAY", 6, 100, use_global=False)),
):
    """Run an interactive Human vs AI debate: Human Counsel vs AI Opponent vs Bench Scorecard & Verdict."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    try:
        return run_human_counsel_debate(
            dispute=req.dispute,
            user_role=req.user_role,
            user_argument=req.user_argument,
            index=state.get("index"),
            records=state.get("records") or [],
            embed_model=state.get("embed_model"),
            groq_client=client,
        )
    except Exception as e:
        logger.error(f"Human vs AI moot court failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Human counsel session failed: {str(e)}")


class HumanReplyRequest(BaseModel):
    dispute: str = Field(..., min_length=10, max_length=4000)
    user_role: str = Field("petitioner", description="petitioner or respondent")
    user_reply: str = Field(..., min_length=5, max_length=4000, description="Human counsel's follow-up submission")
    round_number: int = Field(2, ge=2, le=10, description="Which round of the debate this is")
    prior_exchange: list[dict] = Field(default_factory=list, description="Previous turns for conversational context")


@app.post("/moot-court/human-reply")
def human_counsel_reply(
    req: HumanReplyRequest,
    _rl: None = Depends(rate_limited("moot_r", "MOOT_R_PER_MIN", "MOOT_R_PER_DAY", 12, 200, use_global=False)),
):
    """Handle a follow-up rebuttal from the Human Advocate in a live multi-turn debate."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    try:
        return reply_human_counsel(
            dispute=req.dispute,
            user_role=req.user_role,
            user_reply=req.user_reply,
            round_number=req.round_number,
            prior_exchange=req.prior_exchange,
            index=state.get("index"),
            records=state.get("records") or [],
            embed_model=state.get("embed_model"),
            groq_client=client,
        )
    except Exception as e:
        logger.error(f"Human counsel reply failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Debate reply failed: {str(e)}")


# ── Feature 3: Interactive Moot Court Upgrades (Scorecard, Objections, Human Judge) ───

class MootScorecardRequest(BaseModel):
    dispute: str = Field(..., min_length=10)
    human_argument: str = Field(..., min_length=10)
    opponent_argument: str = Field(default="")
    judicial_order: str = Field(default="")
    user_role: str = Field("petitioner")


@app.post("/moot-court/scorecard")
def moot_court_scorecard(
    req: MootScorecardRequest,
    _rl: None = Depends(rate_limited("moot_sc", "MOOT_SC_PER_MIN", "MOOT_SC_PER_DAY", 10, 100, use_global=False)),
):
    """Generates the official 8-Category Moot Performance Scorecard with evidence-based justifications."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    from moot_court import generate_eight_category_scorecard
    return generate_eight_category_scorecard(
        dispute=req.dispute,
        human_argument=req.human_argument,
        opponent_argument=req.opponent_argument,
        judicial_order=req.judicial_order,
        user_role=req.user_role,
        groq_client=client,
    )


class MootObjectionRequest(BaseModel):
    dispute: str = Field(..., min_length=5)
    objecting_party: str = Field("Human Advocate")
    ground: str = Field(..., min_length=2)
    target_statement: str = Field(..., min_length=2)


@app.post("/moot-court/objection")
def moot_court_objection(
    req: MootObjectionRequest,
    _rl: None = Depends(rate_limited("moot_obj", "MOOT_OBJ_PER_MIN", "MOOT_OBJ_PER_DAY", 15, 150, use_global=False)),
):
    """Handles an in-courtroom objection with immediate Bench ruling (Sustained/Overruled)."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    from moot_court import handle_courtroom_objection
    return handle_courtroom_objection(
        dispute=req.dispute,
        objecting_party=req.objecting_party,
        ground=req.ground,
        target_statement=req.target_statement,
        groq_client=client,
    )


class MootJudgeTurnRequest(BaseModel):
    dispute: str = Field(..., min_length=10)
    petitioner_argument: str = Field(default="")
    respondent_argument: str = Field(default="")
    judge_action: str = Field(..., min_length=5)


@app.post("/moot-court/judge-turn")
def moot_court_judge_turn(
    req: MootJudgeTurnRequest,
    _rl: None = Depends(rate_limited("moot_jt", "MOOT_JT_PER_MIN", "MOOT_JT_PER_DAY", 10, 100, use_global=False)),
):
    """Handles Human Judge Mode where the user acts as Presiding Judge."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY")
    from moot_court import run_human_judge_session
    return run_human_judge_session(
        dispute=req.dispute,
        petitioner_argument=req.petitioner_argument,
        respondent_argument=req.respondent_argument,
        judge_action=req.judge_action,
        groq_client=client,
    )


# ── PDF-Grounded Moot Court Endpoint ─────────────────────────────────────────

@app.post("/moot-court/pdf-preview")
async def moot_court_pdf_preview(
    file: UploadFile = File(...),
    user: dict = Depends(current_user),
):
    """Fast PDF metadata preview — called immediately on file drop (before trial starts).
    Returns case_title, court, page_count, suggested_dispute, dispute_chips in <300ms.
    Does NOT run the full trial — just extracts headnote metadata."""
    contents = await file.read()
    if not contents[:4] == b"%PDF":
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF.")
    if len(contents) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="PDF must be under 30 MB.")
    try:
        from moot_court_pdf_engine import preview_judgment_pdf
        return preview_judgment_pdf(contents, file.filename or "judgment.pdf")
    except Exception as ex:
        logger.error(f"PDF preview failed: {ex}", exc_info=True)
        raise HTTPException(status_code=422, detail=f"Could not read PDF metadata: {str(ex)}")

@app.post("/moot-court/with-pdf")
async def moot_court_with_pdf(
    file: UploadFile = File(...),
    dispute: str = Form(""),
    trial_mode: str = Form("ai_vs_ai"),
    user_role: str = Form("petitioner"),
    user_argument: str = Form(""),
    _rl: None = Depends(rate_limited("moot", "MOOT_RATE_PER_MIN", "MOOT_RATE_PER_DAY", 6, 100, use_global=False)),
    user: dict = Depends(current_user),
):
    """Moot Court grounded entirely on an uploaded judgment PDF — zero global corpus dependency.
    Uses PyMuPDF for fast in-memory extraction, BM25 dual retrieval, and LangGraph StateGraph."""
    client = state.get("groq_client")
    if not client and not gemini_configured():
        raise HTTPException(status_code=503, detail="Configure GEMINI_API_KEY or GROQ_API_KEY to use the Moot Court.")

    # 1. Read and validate PDF
    contents = await file.read()
    if not contents[:4] == b"%PDF":
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF.")
    if len(contents) > 30 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="PDF must be under 30 MB.")

    # 2. Fast in-memory text extraction via PyMuPDF
    try:
        from moot_court_pdf_engine import fast_extract_judgment_pdf
        pdf_data = fast_extract_judgment_pdf(contents, file.filename or "judgment.pdf")
    except Exception as ex:
        logger.error(f"PDF extraction failed: {ex}", exc_info=True)
        raise HTTPException(status_code=422, detail=f"Could not extract text from PDF: {str(ex)}")

    judgment_chunks = pdf_data.get("chunks", [])
    judgment_meta = {
        "filename": pdf_data.get("filename"),
        "case_title": pdf_data.get("case_title"),
        "court": pdf_data.get("court"),
        "page_count": pdf_data.get("page_count"),
        "total_chars": pdf_data.get("total_chars", 0),
        "suggested_dispute": pdf_data.get("suggested_dispute", ""),
    }

    # 3. Determine effective dispute (use PDF-detected if none provided)
    effective_dispute = dispute.strip() or pdf_data.get("suggested_dispute", "")
    if not effective_dispute or len(effective_dispute) < 10:
        raise HTTPException(
            status_code=400,
            detail="Could not detect a legal dispute from the PDF. Please enter the dispute question manually.",
        )

    logger.info(
        f"PDF-grounded moot court | file={file.filename} | pages={pdf_data.get('page_count')} | "
        f"chunks={len(judgment_chunks)} | mode={trial_mode} | dispute={effective_dispute[:80]}"
    )

    try:
        is_human_advocate = trial_mode in {"human_vs_ai", "human_vs_ai_petitioner", "human_vs_ai_respondent", "practice_mode"}
        if is_human_advocate:
            actual_role = "respondent" if trial_mode == "human_vs_ai_respondent" else user_role
            if not user_argument or len(user_argument.strip()) < 15:
                raise HTTPException(
                    status_code=400,
                    detail="Human argument must be at least 15 characters for Counsel Mode.",
                )
            res = run_human_counsel_debate(
                dispute=effective_dispute,
                user_role=actual_role,
                user_argument=user_argument.strip(),
                index=state.get("index"),
                records=state.get("records") or [],
                embed_model=state.get("embed_model"),
                groq_client=client,
                judgment_chunks=judgment_chunks,
                judgment_meta=judgment_meta,
                raw_judgment_text=pdf_data.get("raw_text"),
            )
            # Generate 8-category scorecard if human argued
            from moot_court import generate_eight_category_scorecard
            sc8 = generate_eight_category_scorecard(
                dispute=effective_dispute,
                human_argument=user_argument.strip(),
                opponent_argument=res.get("respondent", {}).get("argument", "") if actual_role == "petitioner" else res.get("petitioner", {}).get("argument", ""),
                judicial_order=res.get("bench", {}).get("verdict", ""),
                user_role=actual_role,
                groq_client=client,
            )
            if "scorecard" in res and isinstance(res["scorecard"], dict):
                res["scorecard"]["eight_categories"] = sc8.get("categories")
                res["scorecard"]["overall_score"] = sc8.get("overall_score")
                res["scorecard"]["executive_critique"] = sc8.get("executive_critique")
            return res
        else:
            res = run_moot_court_debate(
                dispute=effective_dispute,
                index=state.get("index"),
                records=state.get("records") or [],
                embed_model=state.get("embed_model"),
                groq_client=client,
                judgment_chunks=judgment_chunks,
                judgment_meta=judgment_meta,
                raw_judgment_text=pdf_data.get("raw_text"),
            )
            if trial_mode == "human_judge":
                res["mode"] = "human_judge"
            return res
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"PDF-grounded moot court failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Moot court simulation failed: {str(e)}")


# ==============================================================================
# PUBLIC RESEARCH BENCHMARK & RAG EVALUATION FRAMEWORK ENDPOINTS
# (Strictly separated from Private User Document Analysis)
# ==============================================================================

@app.get("/api/eval/summary")
async def get_eval_summary():
    """Return the latest evaluation_summary.json if available, plus verification stats."""
    from evaluation_framework.runner import RESULTS_DIR
    from evaluation_framework.query_generator import verification_stats

    summary_path = RESULTS_DIR / "evaluation_summary.json"
    summary: Dict[str, Any] = {}
    if summary_path.exists():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"Failed to read evaluation_summary.json: {e}")

    return {
        "has_results": bool(summary),
        "summary": summary,
        "verification_stats": verification_stats(),
    }


@app.post("/api/eval/run")
async def trigger_eval_run(
    target_count: int = 100,
    queries_per_doc: int = 5,
    run_scalability: bool = True,
):
    """Build/load benchmark corpus & queries if needed, then run the full evaluation."""
    from evaluation_framework.corpus_manager import build_benchmark_corpus, load_corpus
    from evaluation_framework.query_generator import generate_benchmark_queries, load_frozen_queries
    from evaluation_framework.runner import run_full_evaluation

    try:
        docs, chunks = load_corpus()
        if not docs or not chunks:
            build_benchmark_corpus(target_count=target_count, download_missing=False)
            docs, chunks = load_corpus()

        queries = load_frozen_queries()
        if not queries:
            generate_benchmark_queries(docs, chunks, queries_per_doc=queries_per_doc, freeze=True)

        summary = run_full_evaluation(
            embed_model=state.get("embed_model"),
            reranker_model=state.get("reranker"),
            run_scalability=run_scalability,
        )
        return {"status": "completed", "summary": summary}
    except Exception as e:
        logger.error(f"Evaluation run failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Evaluation run failed: {str(e)}")


@app.get("/api/eval/queries")
async def get_eval_queries(split: str | None = None, status: str | None = None, limit: int = 100):
    """List frozen benchmark queries for human verification and inspection."""
    from evaluation_framework.query_generator import load_frozen_queries, verification_stats

    queries = load_frozen_queries(split=split)
    if status:
        queries = [q for q in queries if q.get("verification_status") == status]
    return {
        "total": len(queries),
        "stats": verification_stats(queries),
        "queries": queries[: max(1, min(limit, 500))],
    }


@app.post("/api/eval/queries/{query_id}/verify")
async def verify_eval_query(query_id: str, payload: dict):
    """Human-in-the-loop verification: approve, edit, or reject a benchmark query."""
    from evaluation_framework.query_generator import verify_query

    action = str(payload.get("action", "")).strip().lower()
    if action not in {"approve", "edit", "reject"}:
        raise HTTPException(status_code=400, detail="action must be approve, edit, or reject")
    try:
        updated = verify_query(
            query_id,
            action,
            edited_query=payload.get("edited_query"),
            edited_answer=payload.get("edited_answer"),
        )
        return {"status": "ok", "query": updated}
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/eval/export/{filename}")
async def export_eval_artifact(filename: str):
    """Download raw CSV/JSON evaluation exports."""
    from fastapi.responses import FileResponse
    from evaluation_framework.runner import RESULTS_DIR, DEFAULT_REPORT_PATH

    allowed = {
        "retrieval_results.csv",
        "query_level_results.csv",
        "rag_results.csv",
        "citation_results.csv",
        "scalability_results.csv",
        "failure_analysis.json",
        "experiment_config.json",
        "evaluation_summary.json",
        "SMARTCOURTROOM_EVALUATION_REPORT.md",
    }
    if filename not in allowed:
        raise HTTPException(status_code=400, detail="Invalid export filename")

    path = DEFAULT_REPORT_PATH if filename == "SMARTCOURTROOM_EVALUATION_REPORT.md" else (RESULTS_DIR / filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{filename} not generated yet")
    return FileResponse(path=str(path), filename=filename)


@app.post("/api/precedent-graph")
async def generate_precedent_graph(payload: dict):
    """Build an Indian Legal Precedent Graph (FOLLOWED, DISTINGUISHED, REVERSED, OVERRULED, CITED)."""
    from precedent_graph import build_precedent_graph

    documents = payload.get("documents") or []
    if not isinstance(documents, list) or not documents:
        raise HTTPException(status_code=400, detail="documents list is required")
    return build_precedent_graph(documents)


@app.get("/ready")
async def readiness_check():
    """Lightweight readiness probe checking core subsystems without exposing secrets."""
    embed_ready = state.get("embed_model") is not None
    reranker_ready = state.get("reranker") is not None
    supabase_configured = bool(os.getenv("SUPABASE_URL") and (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_KEY")))
    llm_configured = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY"))

    status = "READY" if (supabase_configured and llm_configured) else "DEGRADED"
    return {
        "status": status,
        "subsystems": {
            "backend": "READY",
            "embedding_model": "READY" if embed_ready else "DEGRADED",
            "reranker": "READY" if reranker_ready else "DEGRADED",
            "supabase": "READY" if supabase_configured else "NOT_CONFIGURED",
            "llm_provider": "READY" if llm_configured else "NOT_CONFIGURED",
        },
    }
