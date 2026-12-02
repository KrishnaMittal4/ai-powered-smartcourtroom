https://ai-powered-smartcourtroom.vercel.app/
# Smart Courtroom: Legal RAG with Checked Citations

A research tool over Indian court judgments. Every answer is written **only from
retrieved passages**, then every case it names is checked against the source text.

```
PDFs / Images -> extract/clean/OCR -> chunk (180 words, 40 overlap) + metadata header
      -> MiniLM / Gemini Cloud Embeddings (FAISS) + BM25 -> RRF fusion -> cross-encoder rerank
      -> Groq / Gemini LLM answer -> citation & evidence verification -> precedent status -> UI / PWA
```

## How it works

| Stage | What happens | Files |
|---|---|---|
| Ingest | PyMuPDF (pdfplumber fallback), image OCR (JPG/PNG/WEBP), cleaning, chunking, case/court/case-no/citation metadata prepended to each chunk | `rag_pipeline.py`, `metadata_extraction.py`, `document_analyzer.py` |
| Embed & Retrieve | MiniLM locally or **Gemini Cloud Embeddings** (`gemini-embedding-001`, 0 MB server RAM); query rewrite -> dense FAISS + BM25 fused with RRF -> cross-encoder re-rank of top 15 -> max 2 chunks per document | `rag_pipeline.py`, `generate_answer.py` |
| Refuse | If the best dense cosine score is below `MIN_RETRIEVAL_SCORE`, no answer is written (see below) | `generate_answer.py` |
| Answer | `openai/gpt-oss-120b` or `qwen/qwen3.8-27b` on Groq, temperature 0.2, strict "only these passages, only these case names" prompt | `generate_answer.py`, `llm_router.py` |
| Verify | Per cited case: exists in corpus, case number matches, passage supports the claim (Groq judge, optional Gemini cross-check; disagreement shows as "disputed"). Citation-shaped text matching no corpus case is flagged | `citation_verification.py` |
| Intelligence | Precedent status badge, ratio/obiter extraction, court-draft templates, issue mapping | `legal_intelligence.py`, `case_engine.py` |
| Moot Court Debate | `POST /moot-court`, `POST /moot-court/graph`: Multi-agent adversarial courtroom trial: Petitioner (Groq) vs. Respondent (Groq) vs. Presiding Bench (Gemini) orchestrated via **LangGraph StateGraph** with dual FAISS retrieval & ratio formulation | `moot_court.py`, `graphs/moot_court_graph.py` |
| Corrective RAG (CRAG) | `POST /query/graph`, `POST /query`: **LangGraph Evaluator-Optimizer** self-correction graph: query expansion $\to$ hybrid retrieval $\to$ evidence grading $\to$ generation $\to$ citation verification $\to$ reflection critique loop on hallucination | `graphs/rag_graph.py`, `main.py` |
| Citizen Legal Advisor | `POST /citizen-advice`: Everyday legal aid engine: applicable Acts/Sections, rights summary, 3-step action roadmap, clickable helplines & portals, PDF export, bilingual support (English/Hindi), TTS audio speech playback, 1-click WhatsApp share | `legal_intelligence.py`, `frontend/src/components/CitizenAdviceView.jsx` |
| BNS ↔ IPC Transition Lens | `GET /bns-lens/quick`, `POST /bns-lens/analyze`: Cross-reference mapper and comparative analyzer between pre-2024 laws (IPC, CrPC, IEA) and 2024 New Criminal Laws (BNS, BNSS, BSA) | `bns_lens.py`, `frontend/src/components/BnsLensModal.jsx` |
| Scan Notice / Contract | `POST /analyze-document`: Upload PDF/TXT or camera photo image (JPG/PNG), or load pre-built sample notices to red-flag unfair clauses, extract response deadlines, and prefill a 1-click counter-reply notice | `document_analyzer.py`, `frontend/src/components/ScanNoticeModal.jsx` |
| Court Audio Engine | Procedural double-strike wooden gavel sound (Web Audio API) and multi-lingual Text-to-Speech legal advice playback | `frontend/src/lib/courtAudio.js` |
| Progressive Web App (PWA) | Service worker (`sw.js`), manifest, offline caching, and native-feeling install prompts for Mobile (iOS Safari / Android) & Desktop | `frontend/public/manifest.json`, `frontend/public/sw.js`, `frontend/src/components/PwaInstallPrompt.jsx` |
| API | FastAPI: `/query`, SSE `/query/stream`, `/citizen-advice`, `/bns-lens/*`, `/analyze-document`, `/ping`, `/health`, `/feedback`, `/documents`, `/upload`, `/similar`, `/moot-court`, `/draft/*` | `main.py`, `security.py`, `feedback_store.py` |
| UI | React + Vite: streaming answers, citations coloured by verdict, evidence panel, moot court modal, BNS lens, notice scanner, history, sanitized markdown, PWA install prompt | `frontend/` |

## Key Capabilities & Features

### 🕸️ Feature 1: Legal Evidence & Claim Graph
- **12 Legal Node Types**: Automatically extracts Issues, Claims, Counterclaims, Facts, Parties, Witnesses, Evidence, Statutory Provisions, Precedents, Dates/Events, Arguments, and Court Findings from case exhibits.
- **10 Evidentiary Relationship Semantics**: Models graph links including `SUPPORTS`, `CONTRADICTS`, `CITES`, `REBUTS`, `DISTINGUISHES`, `OVERRULES`, `DEPENDS_ON`, `ASSERTED_BY`, `SUPPORTED_BY`, and `RELATED_TO`.
- **Full Source Provenance**: Every extracted node retains the source document name, page number, verbatim passage snippet, document ID, and confidence score.
- **Interactive SVG Visualizer**: Real-time pan/zoom SVG graph inside the Case Workspace with node type styling, dynamic relationship filters, and a slide-over provenance drawer.

### 🎯 Feature 2: Adaptive Retrieval Confidence Engine
- **Calibrated Multi-Signal Confidence**: Evaluates dense FAISS cosine similarity, BM25 keyword score, RRF reciprocal rank fusion, Cross-Encoder sigmoid logit calibration, independent supporting chunk count, source diversity, lexical token overlap, and citation verification ratios.
- **Automated Recommended Actions**: Dynamically triggers `answer` (high confidence $\ge 0.70$), `rewrite_and_retry` (medium confidence $\ge 0.40$), or `refuse` (low confidence $< 0.40$).
- **Explainability & Verification Telemetry**: Safe client-facing explainability panel displaying retrieval signals, model confidence, and query rewrite telemetry without exposing private system prompts.

### 🏛️ Feature 3: Interactive Human vs AI Moot Court
- **5 Adversarial Courtroom Modes**: `Full Trial (AI vs AI)`, `Step In As Petitioner (Human vs AI)`, `Step In As Respondent (Human vs AI)`, `Human Judge (Interlocutory Inquiries)`, and `Practice Mode`.
- **8-Category Performance Scorecard**: Evaluates advocate performance across Legal Reasoning, Evidence Grounding, Precedent Usage, Statutory Accuracy, Counterargument Handling, Argument Structure, Responsiveness, and Overall Score with strict evidence-based feedback (no personality or accent scoring).
- **Courtroom Speech & Objections**: Web Speech API voice-to-text dictation, live courtroom chess clock/timer, and an adversarial objection modal (`Relevance & Foundation`, `Misquoting the Record`, `Speculation`) with instant judicial rulings by the Bench.

### ⏱️ Feature 4: Automatic Case Timeline & Conflict Detection
- **Chronological Milestone Extraction**: Extracts legal events (Incident, Complaint, FIR, Arrest, Notice, Investigation, Chargesheet, Hearing, Order, Judgment, Appeal, Deadline) with normalized `YYYY-MM-DD` dates.
- **Automated Date Conflict Detector**: Compares multiple case documents referencing identical milestones and flags `DATE CONFLICT` whenever exhibit dates disagree.
- **Interactive Timeline**: Vertical timeline track with category filters, chronological/reverse-chronological sorting, and direct link to source evidence passages.

### ⚡ Feature 5: Cross-Document Contradiction Detector
- **Cross-Exhibit NLI Verification**: Automatically identifies factual discrepancies across distinct case documents (e.g., witness testimonies vs. police chargesheets vs. forensic reports).
- **Verbatim Side-by-Side Comparison**: Contrasts Claim A vs. Claim B with exact verbatim quotes, page numbers, and severity classification (`confirmed` vs. `possible` contradiction).
- **Direct Graph Integration**: Contradiction pairs automatically feed into the Evidence Graph as `CONTRADICTS` bidirectional edges.

### 💼 Unified Case Intelligence Workspace
- **Complete Legal Operating System**: Single unified workspace containing Overview, Evidence Graph, Chronological Timeline, Contradictions Detector, Dossier Documents, Moot Court Practice, and LEXAI conversational inquiry with real-time Evidence Radar analytics.

### 🛡️ Citizen Legal Advisor
- **Bilingual Legal Advice**: Toggle seamlessly between English and Hindi (Devanagari script) with natural Text-to-Speech audio readout (`🔊 Listen to Advice`).
- **3-Step Action Roadmap**: Step-by-step guidance on gathering evidence, serving statutory notice, and filing official complaints, complete with an interactive checklist and progress tracker.
- **Clickable Helplines & Portals**: Pre-populated emergency contacts (National Cyber Crime 1930, Consumer Helpline 1915, NALSA 15100, e-Daakhil) with direct `tel:` dialing and external portal links.
- **1-Click WhatsApp Share**: Instantly share the formatted legal action roadmap, applicable sections, and emergency helpline numbers directly via WhatsApp.
- **Official Advisory PDF Exporter**: Instant client-ready formatted PDF report for everyday citizens.

### ⚖️ BNS ↔ IPC & New Criminal Law Transition Lens
- **July 1, 2024 Transition Mapping**: Side-by-side transition analysis between IPC/CrPC/IEA and Bharatiya Nyaya Sanhita (BNS), Bharatiya Nagarik Suraksha Sanhita (BNSS), and Bharatiya Sakshya Adhiniyam (BSA).
- **Comparative Analysis**: Instant lookup for critical provisions (IPC 420 ➔ BNS 318(4), IPC 302 ➔ BNS 103, CrPC 154 ➔ BNSS 173 Zero FIR, CrPC 437/439 ➔ BNSS 480/483 Bail, IEA 65B ➔ BSA 61/63 Digital Evidence).
- **Procedural Impact**: Details changes in police custody, bail, community service punishments, and non-retroactivity under Article 20(1) of the Indian Constitution.

### 📄 "Scan My Notice / Contract" — Document Clause Analyzer
- **Automatic Red-Flagging**: Drag-and-drop any eviction notice, employment agreement, demand notice (Section 138 NI Act), or contract to detect legally void or coercive clauses (e.g. unlawful deposit forfeiture, punitive liquidated damages, Section 27 Contract Act violations).
- **Pre-Loaded Sample Notices**: Instant 1-click evaluation of real-world templates including Tenant Eviction Notices, Cheque Bounce Demand Notices, and Employment Non-Compete Agreements without needing to upload files.
- **Image & Camera Photo OCR**: Upload physical paper notices as camera photos or screenshots (JPG, PNG, WEBP) alongside PDFs and text files with automatic OCR processing.
- **Limitation & Response Tracker**: Highlights strict statutory response windows (e.g. 15-day notice period under Section 138 NI Act).
- **1-Click Counter-Notice & WhatsApp Export**: Pre-fills the legal drafting studio with tailored legal defense grounds ready to issue an official rebuttal, or export the findings via WhatsApp.

### 📱 Progressive Web App (PWA) & Offline Capabilities
- **Installable Anywhere**: Native app experience across Android, iOS (Safari "Add to Home Screen"), Windows, macOS, and Linux (Chrome/Edge/Brave).
- **Custom Platform Install Prompts**: Device-aware installation guide with step-by-step modal for iOS Safari, Android, and Desktop.
- **Offline Resilience & Caching**: Custom Service Worker (`sw.js`) caches app shell, styles, and static assets with network-first API handling and live offline toast alerts.
- **Web App Shortcuts**: Quick-action home screen shortcuts to jump straight into Citizen Legal Advisor, Moot Court, Notice Scanner, or the BNS ↔ IPC Lens.

### 🏛️ Smart Moot Court Simulation & Audio Gavel
- **Multi-Agent Courtroom**: Adversarial simulation pitting Petitioner Counsel against Respondent Counsel with an AI Presiding Bench delivering reasoned judicial decrees.
- **Procedural Audio**: Authentic wooden gavel strike synthesized via the browser's Web Audio API with zero external audio assets.


## Setup

```bash
# Local development (with local MiniLM embeddings & PyTorch)
pip install -r requirements.txt
cp .env.example .env          # add GROQ_API_KEY (and optionally GEMINI_API_KEY)

# Render Cloud / Free-tier (ultra-lean, uses Gemini cloud embeddings; 0 MB PyTorch overhead)
pip install -r requirements-render.txt
```

**Corpus.** Put judgment PDFs in `judgments/`. Bulk Supreme Court PDFs:
`python download_1000_judgments.py --count 1000 --out judgments` (public AWS dataset,
CC-BY-4.0). Indian Kanoon PDFs can be added by hand. `make_sample_pdfs.py` creates three
synthetic samples for a quick smoke test.

**Index.**
```bash
python rag_pipeline.py        # builds index_store/ (FAISS + records + BM25)
python index_report.py        # writes index_report.json + index_manifest.csv
```

**Run.**
```bash
uvicorn main:app --reload --port 8000        # backend, docs at /docs
cd frontend && npm install && npm run dev    # UI at http://localhost:5173
```
The UI reads `VITE_API_BASE` (see `frontend/.env.example`) and falls back to
`http://localhost:8000`.

## 🕸️ LangGraph Multi-Agent & StateGraph Architecture

The repository incorporates native **LangGraph** (`langgraph.graph.StateGraph`) to orchestrate complex stateful agentic workflows across isolated, verifiable steps:

### 1. Adversarial AI Moot Court Graph (`graphs/moot_court_graph.py`)
Models a legal trial bench as a stateful graph where each participant modifies the courtroom state:
* **Dual Retrieval Node**: Dual-perspective FAISS vector retrieval for prosecution vs. defense propositions.
* **Petitioner Counsel Node**: Senior counsel agent citing statutory sections and supporting precedents.
* **Respondent Counsel Node**: Rebuttal agent distinguishing citations and establishing defenses.
* **Presiding Bench Node**: Judicial adjudication agent delivering ratio decidendi, disposition, and party outcome.
* **Endpoints**: `POST /moot-court` (default graph enabled) and `POST /moot-court/graph`.

### 2. Corrective Legal RAG (CRAG) & Self-Correction Loop (`graphs/rag_graph.py`)
Implements an **Evaluator-Optimizer** pattern for high-stakes legal QA:
* **Query Analysis**: Legal HyDE query rewriting for statutory clarity.
* **Hybrid Retrieval**: Dual Dense (FAISS) + Sparse (BM25) fused with Reciprocal Rank Fusion (RRF) and Cross-Encoder re-ranking.
* **Evidence Grading**: Calibrated guardrail ensuring queries below threshold do not hallucinate.
* **Answer Generation**: Structured legal formulation citing only verified authorities.
* **Citation Verifier**: Deep audit node validating every case citation against the physical corpus.
* **Self-Correction Reflection Loop**: When hallucinated or unverifiable citations are flagged, the graph formulates an architectural critique and loops back to regenerate the answer within a bounded retry limit.
* **Endpoints**: `POST /query/graph` and `POST /query` (with `use_graph: true`).

## When the corpus does not cover a question

Retrieval is gated on the cosine score of the best chunk:

- below `MIN_RETRIEVAL_SCORE` (default **0.54**) -> no grounded answer; the UI shows
  "Not covered by these judgments" and the closest passages.
- below `WEAK_RETRIEVAL_SCORE` (default 0.55) -> answered, but flagged as a weak match.

Dense score alone does not fully separate answerable from unanswerable queries on this
corpus (the eval calibration reports `separable: false`: lowest answerable top score
0.552, highest unanswerable 0.597). Two optional safeguards:

- `RERANK_MIN_SCORE` (+ `RERANK_GATE_BELOW`, default 0.62): inside the ambiguous band,
  also require the cross-encoder's top score to reach this value. Off by default; the
  scores are raw logits, so calibrate on your own eval set before enabling.
- `ALLOW_STATUTORY_FALLBACK=1`: lets the model write a general-law overview from its own
  knowledge when nothing matches. **Off by default.** That text is not grounded in the
  corpus and its citations are not verified, so it is always prefixed with a disclaimer
  and shown in a separate, labelled card.

## Precedent status

The badge on each cited case is **not** a verified citator result unless marked so:

- `verified` + `curated`: matches the hand-checked `KNOWN_OVERRULED_CASES` table.
- `ai_estimate`: a language model judged from the case name alone. Treat it as a prompt
  to check a citator.
- `unknown` (grey, "Status unverified"): not recognised, or the check failed. The tool
  never defaults to "good law".
  
## Deployment (Render backend + Vercel frontend)

`render.yaml` deploys the backend on Render's free tier (512 MB RAM) with zero memory overhead:
- **Fast Build (`requirements-render.txt`)**: Excludes PyTorch and `sentence-transformers` (~800 MB), slashing build times from 12+ min to ~2 min.
- **Cloud Embeddings (`GeminiEmbedder`)**: When `LEXAI_RENDER_FREE_MODE=true` or `GEMINI_EMBEDDING=true`, embeddings run via Google's `gemini-embedding-001` (3072-dimensional) API, consuming 0 MB RAM and 0 CPU on the host. This prevents Exit Code 137 OOM crashes on free hosting.
- **Uptime Keep-Alive (`/ping`)**: A public, unauthenticated `HEAD`/`GET` endpoint for UptimeRobot / Cron jobs that prevents Render's free tier from sleeping without triggering rate limits.
- **Diagnostics (`/health`)**: Exposes active `embedding_mode` ('gemini-embedding-001' vs 'all-MiniLM-L6-v2') without loading models into memory.

Set `GROQ_API_KEY`, `GEMINI_API_KEY`, `ADMIN_API_KEY`, and `CORS_ORIGINS` (your exact Vercel domain) in the Render dashboard. Deploy the frontend to Vercel with `VITE_API_BASE` set to the Render URL.

## Configuration reference

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | required | Primary LLM inference (answering, citations) |
| `GEMINI_API_KEY` | unset | Secondary citation verifier, Moot Court judicial bench, and cloud embeddings |
| `LEXAI_RENDER_FREE_MODE` | `false` | Enable Gemini cloud embeddings and compact memory profile for free hosting tiers |
| `GEMINI_EMBEDDING` | `false` | Force `gemini-embedding-001` cloud embeddings instead of local MiniLM |
| `GEMINI_VERIFY_MODEL` | `gemini-3.5-flash-lite` | Model ID for citation support verification |
| `GEMINI_REASONING_MODEL` | `gemini-3.8-flash` | Model ID for Moot Court judge / case intelligence |
| `INDEX_DIR` / `JUDGMENTS_DIR` | `index_store` / `judgments` | Index and PDF locations |
| `MIN_RETRIEVAL_SCORE` | 0.54 | Refuse below this best-chunk cosine score |
| `WEAK_RETRIEVAL_SCORE` | 0.55 | Flag weak matches below this |
| `RERANK_MIN_SCORE`, `RERANK_GATE_BELOW` | unset, 0.62 | Optional second refusal gate (see above) |
| `ALLOW_STATUTORY_FALLBACK` | 0 | Allow ungrounded general-law overview (disclaimed) |
| `ADMIN_API_KEY` | unset | Required `X-Admin-Key` for upload/delete/feedback listing; unset = those routes return 403 |
| `RATE_LIMIT_PER_MIN` / `_PER_DAY` / `_GLOBAL_PER_MIN` | 6 / 100 / 12 | Limits on routes that call Groq |
| `TRUST_PROXY_HOPS` | 1 | Trusted proxies for `X-Forwarded-For` (Render = 1) |
| `CORS_ORIGINS` | localhost + `*.vercel.app` | When set, only these origins are allowed |
| `MAX_UPLOAD_FILES` / `MAX_UPLOAD_MB` | 20 / 30 | Upload caps |

Notes: Groq limits apply per organization, not per key. Rate limits are in memory and
assume one worker process, as in `render.yaml`.

## Maintenance scripts

| Script | Purpose |
|---|---|
| `fix_index_metadata.py` | repair case names/court/case-no and drop duplicate PDFs in an existing index without re-embedding |
| `remove_years.py` | drop a range of Supreme Court bulk years from the index |
| `diagnose_headers.py` | show why SCR header parsing failed on specific PDFs |
| `index_report.py` | corpus health report |

## Known limitations

- Citation verification relies on an LLM judge; "supported" is strong evidence, not proof.
- Scanned (image-only) PDFs have no extractable text and are skipped.
- Precedent status is only verified for the curated table (see above).
- Draft templates produce starting points for an advocate to review, not filings.


## Authentication

Smart Courtroom now includes account-based access. Users can create an account or sign in; passwords are salted and hashed with PBKDF2-HMAC-SHA256, API requests require a signed bearer token, and browser research history is namespaced by user ID so accounts do not share history on the same device.

For production, set `AUTH_SECRET` to a long random value in the backend environment. The default session lifetime is seven days and can be changed with `AUTH_TOKEN_TTL_SECONDS`. User accounts are stored in `users.db` by default; on hosts with ephemeral filesystems, configure `AUTH_DB_PATH` on persistent storage or migrate the auth store to a managed database before production use.

### Private case workspaces
Authenticated users can create isolated case workspaces and upload private PDF evidence/documents. Ownership is enforced server-side on every case/document endpoint. Private files are stored under `user_case_files/<user_id>/<case_id>/` and metadata is kept in `cases.db`; both are ignored by Git. Research history is namespaced by account and case in the browser. The shared legal judgment corpus remains separate from private case evidence.

## Private Case Intelligence (multi-user)
Authenticated case workspaces now reuse the main hybrid retrieval architecture without mixing private evidence into the shared judgment corpus.

- Each user/case has an isolated FAISS + BM25 index under `user_case_indexes/<user>/<case>/`.
- Private PDFs are extracted page-by-page, cleaned, chunked with overlap, embedded with the same MiniLM model, fused with BM25 via RRF, and cross-encoder reranked.
- **Ask Case AI** supports `Case documents`, `Legal judgments`, and `Both` modes.
- Private answers return document/page sources and can run the existing citation verifier.
- Case intelligence tabs generate source-grounded **Timeline**, **Evidence**, and **Contradiction** analyses from private files.
- Uploading/removing a case PDF invalidates only that case index; it is rebuilt lazily on the next private query.

Runtime private indexes are excluded from Git by `.gitignore`.

## Case Workspace V2
Authenticated case workspaces now include a My Cases dashboard, private document management, Case/Global/Both hybrid RAG, timeline/evidence/contradiction analysis, a cited Legal Argument Builder, persistent per-case Research Notebook, automatic neutral Case Brief generation, and a case-aware Moot Court that grounds the simulation in retrieved private evidence plus the shared judgment corpus. Private case indexes and notes remain scoped to the authenticated owner.

## Case Workspace stabilization patch
- Fixed private/global `delete_document` name collision.
- Case query and each expensive case-intelligence operation now have independent rate-limit scopes.
- Timeline, evidence and contradiction analysis no longer sends the whole case to `openai/gpt-oss-120b` in one request. It maps over bounded source pages using `GROQ_ANALYSIS_MODEL` (default `openai/gpt-oss-20b`) and reduces extracted claims for contradiction detection.
- Optional rate-limit env vars: `CASE_QUERY_PER_MIN`, `CASE_QUERY_PER_DAY`, `CASE_ANALYSIS_PER_MIN`, `CASE_ANALYSIS_PER_DAY`, `CASE_ARGUMENT_PER_MIN`, `CASE_ARGUMENT_PER_DAY`, `CASE_BRIEF_PER_MIN`, `CASE_BRIEF_PER_DAY`, `CASE_MOOT_PER_MIN`, `CASE_MOOT_PER_DAY`.

## Verification clarity patch
- Gemini secondary citation verification retries temporary 429/5xx/high-demand failures with short backoff before Groq fallback.
- Groq fallback is explicitly labelled as a resilience fallback, not an independent-provider cross-check.
- Citation/claim support and later precedent treatment are displayed as separate statuses.
- Raw provider errors are hidden under a collapsible Verification details section.

## Free-tier Case Intelligence Engine
Private Case Workspace now uses a single **Analyze / Update Case** workflow. It performs local hybrid retrieval (MiniLM + FAISS + BM25/RRF + cross-encoder), sends only a compact diverse set of relevant excerpts to the analysis model, and saves one Case Intelligence record. Overview, Timeline, Evidence, Contradictions, and Case Brief reuse that record without additional LLM calls. Uploading/removing a private PDF changes the document fingerprint and marks the saved intelligence stale. Ask LEXAI, Argument Builder, and Moot Court remain dynamic because their questions/issues vary.

## Central LLM routing (Gemini + Groq)

LEXAI now centralizes provider/model selection in `llm_router.py`.

- Citation cross-check: `GEMINI_VERIFY_MODEL` (default `gemini-3.5-flash-lite`)
- Case Intelligence extraction: `GEMINI_EXTRACTION_MODEL` (default `gemini-3.5-flash-lite`)
- Moot Court bench/judicial reasoning: `GEMINI_REASONING_MODEL` (default `gemini-3.8-flash`)
- Temporary Gemini capacity/rate/server failures are retried with backoff and jitter before Groq resilience fallback.
- Provider metadata records which provider/model actually generated a Moot Court or Case Intelligence result.
- `/health` exposes provider configuration/SDK/model status without consuming API quota.

Add `GEMINI_API_KEY` to `.env` to enable Gemini. The application still operates with Groq fallbacks when Gemini is unavailable.

## Frontend V3 UX refresh

The current build includes a dedicated LEXAI Frontend V3 pass: simplified Advocate/Citizen navigation, Advocate workspace sidebar, redesigned My Cases cards and permanent case deletion confirmation, sidebar-based private Case Workspace, Case Intelligence dashboard, visual Timeline/Evidence/Contradictions, private PDF source viewer, cleaner Ask LEXAI scope controls, improved Argument/Moot/Notebook views, system-health popover, responsive layouts, semantic status colors, motion with reduced-motion support, toasts, empty/error states, and removal of duplicate primary controls.

Permanent case deletion also clears private documents, private retrieval artifacts, saved notes, and cached Case Intelligence for the authenticated owner.

## Combined Knowledge Base UX update
- Global Advocate Research now uses a compact Judgment RAG ON/OFF switch. ON is the default and uses the indexed judgment corpus; OFF bypasses corpus retrieval without deleting/rebuilding it. New Research resets RAG to ON.
- The old large Research Source card and Global "Both" control were removed. Private Case Workspace still retains Case Documents / Judgments / Both.
- Upload Judgments now opens a staged modal with PDF validation, duplicate detection, drag/drop, per-file status, optional explicit replacement/re-indexing, and compact toast feedback.
- Existing judgment replacement removes the old indexed chunks only after the replacement PDF parses successfully, preventing accidental loss from a bad replacement upload.

## RAG Quality Lab V2
Developer > RAG Inspector now evaluates unique judgments rather than duplicate chunks. It supports canonical judgment matching, configurable candidate pools/RRF/reranking, per-question HIT/MISS diagnostics, candidate journeys, benchmark JSON/CSV import, and experiment export. RAG Lab is offline and does not call Groq or Gemini. Experiment settings do not change production Advocate Research.

## RAG 1000-question benchmark update
RAG Lab can now generate a reproducible 1000-question offline retrieval benchmark directly from the judgment records loaded by the local FAISS index (`GET /rag/benchmark/generate`). Generated items are grounded in real indexed passages and source judgments, carry category/difficulty metadata, graded relevance, and are explicitly marked `needs_human_review` before academic reporting. Evaluation now reports Hit@K, Precision@K, Recall@K, MRR, nDCG@K and independently measured stage latency. Normal Advocate Research settings are unchanged.

## Optional scanned-PDF OCR fallback
LEXAI keeps native PDF text extraction as the default. Pages with too little/poor text are OCR-processed individually and merged back at the original page number before the existing cleaning/chunking/RAG pipeline. Judgment uploads and Private Case PDFs share this extractor. Set `OCR_ENABLED=false` to disable it. OCR requires `pytesseract`, `Pillow`, PyMuPDF, and a system Tesseract installation; missing OCR support does not prevent native-text PDFs from working.

## V4.1 Safe Adaptive Retrieval
- Adds `adaptive` alongside `legacy` and `improved` retrieval strategies.
- Local legal query classification (statutory, citation, semantic, advocate, mixed); no LLM/API call.
- Deterministic legal query enrichment for common statutes/aliases.
- Query-type-specific dense/BM25 fusion weights.
- Retrieval-agreement protection prevents candidates ranked Top-3 by both FAISS and BM25 from being destructively demoted below rank 3 during adaptive reranking.
- RAG Lab adds `Adaptive fusion V4.1` and `Adaptive Full RAG V4.1` for direct A/B evaluation.
- Existing strategies remain available for rollback.

## V4.2 Legal Query Intelligence
V4.2 keeps Adaptive V4.1 ranking intact and adds local legal-query analysis (statutes/sections/articles/courts/case names), deterministic statute-aware sparse-query enrichment, ambiguity flags for underspecified section queries, and RAG Lab failure diagnostics that distinguish candidate-retrieval failures from ranking failures. No Groq/Gemini call is used for query routing or enrichment.

## V4.2.1 Legal Query Parser Hardening
- The recommended default retrieval strategy is improved (`RAG_RETRIEVAL_STRATEGY=improved`).
- Normalizes Section/Sec./S./s./§ and Article/Art. citation variants.
- Recognizes subsection-only forms such as `section (1-A)` as incomplete/ambiguous rather than silently treating them as generic text.
- Canonical statute aliases include IPC, CrPC, NI Act, BNSS, BNS, ESI, EPF and historical Workmen's/Employees' Compensation naming.
- Adds conservative OCR-tolerant recognition for corrupted statute names such as split/hyphenated Workmen's Compensation Act text.
- Adaptive BM25 in RAG Lab now evaluates the same enriched query used by production adaptive retrieval.
- Failure diagnostics distinguish `ambiguous_query`, `candidate_retrieval_failure`, `fusion_failure`, `reranking_failure`, and `final_top_k_failure`.
- Existing legacy and improved strategies remain available for rollback/A-B testing.

## V4.4 - Attribution-Aware Citation Verification
- Adds deterministic speaker-attribution verification after passage-support verification.
- Uses V4.3 legal-role metadata to distinguish Court reasoning/ratio/final orders from party submissions.
- Flags `attribution.status=mismatch` when an answer says the Court held a proposition but the supporting passage is a party argument.
- Returns `supported`, `mismatch`, or `uncertain` without converting uncertain classification into an unsupported citation.
- Advocate Research UI displays attribution status separately from claim support and precedent history.

## Unified Product-Readiness Release
This consolidated build keeps Adaptive V4.1 retrieval stable and adds the trust/reliability layer in one package:
- V4.3 legal-role intelligence and V4.4 attribution verification retained.
- Explainable evidence-strength score derived from corpus existence, passage support, verifier agreement, independent cross-check and legal-role attribution. This is not a legal-validity/citator score.
- Verification overview includes authority counts and authorities requiring review, providing groundwork for multi/contrary-authority analysis.
- Case-brief contradiction schema supports timeline, amount, identity, event, legal-position and other conflicts with source A/source B fields.
- `/health` now exposes runtime diagnostics, retrieval strategy, providers and indexed chunk count without consuming provider quota.
- `smoke_test.py` provides quick local non-provider checks; it does not replace end-to-end tests with the real corpus/API keys.

Quick check: `python smoke_test.py`.

## Final product step: Case -> Issue -> Evidence -> Law
Private Case Intelligence now includes an **Issue Map** workspace. After running **Analyze Case**, open **Issue Map** and choose **Build Issue Map**. LEXAI links extracted legal issues to private evidence with filename/page provenance, retrieves global judgment authorities, and separates supporting from contrary/distinguishable and related authorities. The map is cached against the private document fingerprint and becomes stale when case documents change. Authority stance is AI-assisted; later precedent treatment still requires an authoritative citator.

API:
- `GET /cases/{case_id}/issue-map`
- `POST /cases/{case_id}/issue-map/build`

## Dual-provider task-aware routing (final build)

LEXAI now uses a shared provider router instead of relying on Groq for every AI task.

- **Moot Court / Case Intelligence / Issue Map:** Gemini primary, Groq fallback.
- **Short interactive generation:** Groq primary, Gemini fallback where wired through the shared router.
- **Retrieval and RAG Lab:** remain local; no provider call is required for FAISS/BM25/Adaptive retrieval evaluation.
- Feature-specific output budgets prevent Moot Court from requesting 1500 output tokens against a 1000-OTPM Groq tier. Default Moot Court budget is 700.
- Provider results include provider/model, fallback status/reason, token budget and latency metadata where the feature exposes generation metadata.

Configure both `GEMINI_API_KEY` and `GROQ_API_KEY` for best resilience. Either provider can keep Moot Court available if the other is unavailable. Model IDs and token budgets are configurable in `.env`.

## Production persistence (Supabase)
The Render-Free build uses persistent Supabase PostgreSQL + private Storage (`lexai-private` bucket) for Private Case Workspace. Run `supabase/schema.sql`, set `LEXAI_STORAGE_BACKEND=supabase`, and configure the backend-only Supabase Secret/service-role key in Render. See `SUPABASE_DEPLOYMENT.md`.

## Private Evidence Verification
Private Case Q&A verifies generated claims against retrieved uploaded-document passages. It reports source filename/page, case-document role, allegation/testimony/direct-evidence attribution, multi-document corroboration, conservative contradiction signals, and evidence strength.

## Production Case Intelligence reliability
Analyze Case uses a short 202 job-start request plus status polling. Existing cached analysis is preserved until a replacement analysis completes. The public `/` and `/health` endpoints are safe for Render probes, and production UI avoids global `/documents` when the research corpus is disabled.

## Production document research
When the global research corpus is disabled, the production UI switches from Global Research to Document Research. Authenticated users can upload a judgment, court order, or case PDF from the landing page. LEXAI creates a private workspace, indexes the PDF, opens Ask LEXAI, and verifies answers against document/page/passage provenance. The research-only global corpus remains available only when GLOBAL_JUDGMENT_CORPUS_ENABLED=true.

### Feedback-aware retrieval learning
LEXAI includes a bounded contextual-bandit layer. Explicit thumbs-up/down and
"Correct source" feedback are stored as reward events. After a minimum number
of events, retrieval weights/source priors receive small bounded adjustments.
Citation and evidence verification are never altered by this learned policy.
Production Supabase deployments should run the latest `supabase/schema.sql` to
create the `rag_feedback` table.

## Progressive Web App (PWA) & Mobile Installation

Smart Courtroom is a fully progressive web application built with offline capabilities and native installation support:

- **Cross-Platform Install**: Installable on Android, iOS (Safari "Add to Home Screen"), Windows, macOS, and Linux (Chrome, Edge, Brave) with native windowing and no browser URL bar.
- **Service Worker (`frontend/public/sw.js`)**: Employs a cache-first caching strategy for application assets (HTML, CSS, JS, SVG, and font bundles) and network-first strategy for live API requests.
- **In-App Device-Aware Install Prompt**: Detects user agent and provides contextual instructions:
  - iOS Safari: guides users through the Share Sheet -> *Add to Home Screen* step.
  - Android & Desktop: uses the standard browser `beforeinstallprompt` event with an in-app banner and a permanent Install button in the header.
- **App Manifest (`frontend/public/manifest.json`)**: Configured with theme color (`#0f172a`), standalone display mode, high-res maskable icons, and quick-access app shortcuts for:
  - *Citizen Advisor*: Instant everyday legal aid and helpline directory.
  - *Moot Court*: Multi-agent adversarial court simulation.
  - *Scan Notice*: Document clause red-flag analyzer.
  - *BNS Lens*: 2024 New Criminal Laws cross-reference mapper.
- **Offline Reliability**: Live network state detection alerts users with a non-intrusive offline toast if internet connectivity drops.

## GeminiEmbedder: Zero-RAM Cloud Embeddings on Render Free Tier

To run reliably on Render's 512 MB RAM Free Tier without Out-Of-Memory (Exit Code 137) crashes:

- **Cloud Embedding Replacement**: When `LEXAI_RENDER_FREE_MODE=true` or `GEMINI_EMBEDDING=true`, `rag_pipeline.py` uses `GeminiEmbedder` instead of local PyTorch / `sentence-transformers`.
- **Zero Host Memory**: Embeddings are computed via Google's `gemini-embedding-001` REST API (producing 3072-dimensional vectors), reducing server memory footprint to virtually 0 MB.
- **Drop-in Compatibility**: Implements the identical `.encode()` interface as SentenceTransformers, requiring zero code changes in FAISS indexing, Moot Court, or private case retrieval pipelines.
- **Production Build Speed (`requirements-render.txt`)**: Render deployments use `requirements-render.txt`, omitting the ~800 MB PyTorch and torchvision wheels and shrinking build times from 12+ minutes to ~2 minutes.
- **Uptime Keep-Alive (`/ping`)**: Free hosting spin-downs are mitigated via the `/ping` endpoint, allowing free uptime monitors (e.g., UptimeRobot) to keep the backend warm without triggering auth or rate limits.
- **Observability**: The `/health` endpoint exposes `embedding_mode` (`"gemini-embedding-001"` vs `"all-MiniLM-L6-v2"`) to instantly verify configuration from browser or terminal.

## Document Clause Scanner: Pre-Loaded Samples & Image OCR

The clause analyzer (`POST /analyze-document`) allows users to audit legal notices and contracts for unfair or unlawful terms:

- **Pre-Loaded Sample Notices**: Users can test the analyzer immediately without uploading personal files:
  1. *Tenant Eviction Notice*: Checks unlawful forfeiture under Rent Control Act and statutory notice timelines under Section 106 Transfer of Property Act.
  2. *Section 138 NI Act Cheque Bounce Notice*: Validates mandatory 15-day payment demand window and 30-day statutory limitation under the Negotiable Instruments Act.
  3. *Employment Non-Compete Notice*: Detects post-termination non-compete restraints void under Section 27 of the Indian Contract Act and punitive liquidated damages clauses.
- **Image & Camera Photo OCR**: Supports camera photos and image scans (JPG, PNG, WEBP) in addition to digital PDFs and TXT files.
- **1-Click WhatsApp Export**: Red-flagged findings, response deadlines, and counter-reply drafts can be shared directly via WhatsApp with one click.

## Private Document Analysis Architecture (Incremental & Cached)

Private case workspaces use an incremental ingestion and hybrid retrieval architecture so unchanged PDFs are **never** re-extracted, re-chunked, or re-embedded when a new document is added:

```mermaid
flowchart TD
    U[User Uploads PDF] --> API[FastAPI + Auth/Case Check]
    API --> HASH[SHA-256 Fingerprint Check]
    HASH -->|Duplicate Ready| REUSE[Reuse Existing Document & Index]
    HASH -->|New / Modified| BG[Background Ingestion Worker]
    BG --> EXT[PDF Extraction + Persisted document_pages]
    EXT --> CHK[Legal Chunking + Role Classification]
    CHK --> EMB[Batched Embeddings for New Doc Only]
    EMB --> IDX[Incremental FAISS index.add + BM25 Update]
    IDX --> DB[Targeted document_chunks Persistence]
    DB --> READY[Status: READY + Invalidate Case Query Cache]
```

### Document Processing Lifecycle
- **States:** `uploaded` → `queued` → `extracting` → `chunking` → `embedding` → `indexing` → `ready` (or `failed` with retry).
- **Status Polling:** `GET /cases/{case_id}/documents/{document_id}/status` (and `/api/cases/{case_id}/documents/{document_id}/status`) exposes live stage labels and percentages.
- **Retry:** `POST /cases/{case_id}/documents/{document_id}/retry` re-queues failed documents without disturbing already-indexed files.

### Fast Mode vs Deep Legal Analysis
- **⚡ Fast Mode (`analysis_mode="fast"`, default):** Hybrid FAISS + BM25 (`candidate_pool_size=40`), lightweight reranking (`rerank_pool_size=10`), deterministic private evidence verification, and SSE token streaming (`POST /cases/{case_id}/query/stream`).
- **🔬 Deep Legal Analysis (`analysis_mode="deep"`):** Broader retrieval (`candidate_pool_size=80`, `rerank_pool_size=18`), Cross-Encoder reranking, and full LLM citation cross-checking for complex legal reasoning.

### Tenant-Isolated Query Caching
- Private query results are cached with keys derived from `(user_id, case_id, normalized_question, index_version, analysis_mode, mode)` in Redis (when `REDIS_ENABLED=true`) with an in-memory bounded LRU fallback (`RAG_MEM_CACHE_MAX=256`), and automatically invalidated when documents are added or deleted in that case.

## Canonical Case Intelligence Extensions (5-Phase Architecture)

All derived Case Intelligence views share **one canonical Case Intelligence analysis** persisted in Supabase (`case_runtime_cache`) / SQLite, with **zero duplicate LLM calls** when switching tabs:

- **Source Traceability (`provenance.py`, `SourceEvidencePanel.jsx`):** Every claim, fact, evidence item, timeline event, contradiction, graph node, gap, and statutory mapping preserves genuine `document_id`, `document_name`, `page_number`, `passage`, and `confidence` without fabricating coordinates, and opens the PDF at the exact page (`#page=N`).
- **Evidence Gap Analyzer (`evidence_gaps.py`, `EvidenceGapsView.jsx`):** Deterministically audits claims, witness corroboration, referenced materials (Annexures, CCTV, Medical Reports, Bank Statements, Notices, FIRs), timeline gaps, and conflicts using responsible legal-AI wording.
- **Evidence Matrix (`evidence_matrix.py`, `EvidenceMatrixView.jsx`):** Tabular counterpart to the Evidence Graph with search, sorting, quick filters, and Graph ↔ Matrix ↔ Source navigation.
- **Verified Statutory Transition Engine (`bns_lens.py`, `CaseTransitionsView.jsx`):** Supports IPC↔BNS, CrPC↔BNSS, and IEA↔BSA with explicit relationship types (`MODIFIED`, `REQUIRES_REVIEW`, `NO_DIRECT_EQUIVALENT`), July 1, 2024 mixed-transition temporal analysis, automatic case-document statute extraction, and strict `NO_VERIFIED_MAPPING_FOUND` handling (never substituting unrelated provisions).
- **Case Intelligence Versioning & Change Tracker (`intelligence_versioning.py`, `IntelligenceChangesView.jsx`):** Persists version snapshots and computes stable-fingerprint Before ↔ After diffs (strengthened claims, resolved gaps, new contradictions, new evidence/events).

---

## ⚖️ Copyright & License

**© 2026 Krishna Mittal. All Rights Reserved.**  
**AI-Powered Smart Courtroom**

This software, source code, UI/UX design, documentation, and associated brand assets are the intellectual property of **Krishna Mittal**.

All rights are reserved. No part of this repository, application, website, or codebase may be copied, reproduced, distributed, modified, mirrored, hosted, published, reverse engineered, decompiled, or transmitted in any form or by any means (electronic, mechanical, recording, or otherwise) without prior explicit written permission from the copyright holder.


## Legal Retrieval & RAG Evaluation Results

The isolated Research & Evaluation Framework (`evaluation_framework/`, `frontend/src/components/ResearchEvaluationDashboard.jsx`) evaluates SmartCourtroom's retrieval pipeline on **50 post-2020 Indian Supreme Court judgments** (`1,434` pages, `3,807` chunks, `250` queries across 5 categories: `exact_section`, `legal_terminology`, `case_factual`, `semantic_paraphrase`, `multi_concept`).

### Production BGE + CrossEncoder Verification (10-Judgment, 945-Chunk, 50-Query Subset)
| Method | P@5 | R@5 | MRR | nDCG@5 | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|
| **BM25** (`BM25Okapi`) | 0.0560 | 0.2800 | 0.2129 | 0.2193 | 12.68 |
| **FAISS** (`BAAI/bge-base-en-v1.5`, 768-dim) | 0.0560 | 0.2800 | 0.2044 | 0.2194 | 110.26 |
| **Hybrid RRF** (`BM25 + BGE-FAISS`) | 0.0640 | 0.3200 | 0.2354 | 0.2479 | 114.47 |
| **Hybrid + Reranker** (`BAAI/bge-reranker-base`) | **0.0800** | **0.4000** | **0.2621** | **0.2913** | 13,763.89 |

Full reports and raw CSV/JSON exports are stored in `evaluation_data/results/` and [SMARTCOURTROOM_EVALUATION_REPORT.md](SMARTCOURTROOM_EVALUATION_REPORT.md).

## System Architecture & Workflow Diagrams

### 1. Private Case Workspace & Background Case Intelligence
```mermaid
flowchart TD
    A["User Uploads Case PDF"] --> B["Supabase Storage (lexai-private, RLS)"]
    B --> C["POST /cases/{id}/analyze -> 202 job_id"]
    C --> D["Background Job (case_analysis_jobs.py)"]
    D --> E["PyMuPDF / OCR Extraction + Cleaning"]
    E --> F["Chunking (180 words, 40 overlap) + SHA-256 Fingerprint"]
    F --> G["BM25 + FAISS Index"]
    G --> H["Single Canonical Case Intelligence Synthesis (Groq / Gemini)"]
    H --> I["JSON Validation + Supabase Persistence"]
    I --> J["Evidence & Claim Graph"]
    I --> K["Timeline & Date Conflicts"]
    I --> L["Contradiction Detection"]
    I --> M["Case Brief & BNS-IPC Lens"]
```

### 2. Hybrid Retrieval & Citation Verification Pipeline
```mermaid
flowchart LR
    Q["User Query"] --> R["Query Rewrite"]
    R --> B["BM25Okapi (Lexical)"]
    R --> F["FAISS (BAAI/bge-base-en-v1.5)"]
    B --> RRF["Reciprocal Rank Fusion (RRF)"]
    F --> RRF
    RRF --> CE["Cross-Encoder Reranker (BAAI/bge-reranker-base)"]
    CE --> LLM["Groq / Gemini Answer Generation"]
    LLM --> VER["Citation & Evidence Verification"]
    VER --> UI["Frontend / PWA"]
```

### 3. Research & Evaluation Framework (Isolated Public Benchmark)
```mermaid
flowchart LR
    P["50 Post-2020 SC Judgments (AWS Open Data)"] --> CM["corpus_manager.py (20% Dev / 80% Test)"]
    CM --> QG["query_generator.py (250 Queries, 5 Categories)"]
    QG --> RET["retrievers.py (BM25, FAISS, Hybrid RRF, Reranker)"]
    RET --> MET["metrics.py (P@K, R@K, MRR, MAP, nDCG@K, Latency)"]
    MET --> REP["SMARTCOURTROOM_EVALUATION_REPORT.md + CSV/JSON Exports"]
    REP --> DASH["ResearchEvaluationDashboard.jsx"]
```
