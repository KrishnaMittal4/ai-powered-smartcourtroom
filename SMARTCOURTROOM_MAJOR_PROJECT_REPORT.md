<div align="center">

# AI-POWERED SMARTCOURTROOM
### **An Evidence-Grounded Hybrid RAG and Legal Intelligence Framework for Indian Judicial Documents**

*A Project Report*  
*submitted in partial fulfillment of the requirements for the award of the degree of*

**BACHELOR OF TECHNOLOGY**  
*in*  
**COMPUTER SCIENCE & ENGINEERING**  
*(Specialization: Artificial Intelligence & Machine Learning)*

by

| Specialization | SAP ID | Name |
|---|---|---|
| B.Tech CSE (AI & ML) | 500123435 | Vansh Jain |
| B.Tech CSE (AI & ML) | 500123462 | Aagman Sharma |
| B.Tech CSE (AI & ML) | 500122484 | Hemang Singh |
| B.Tech CSE (AI & ML) | 500124263 | Krishna Mittal |

**Project Mentor:** Mr. Shriniwas S. Patil  
**Cluster Head:** Dr. Saurabh Shanu

**School of Computer Science**  
**University of Petroleum & Energy Studies**  
Bidholi, Via Prem Nagar, Dehradun, Uttarakhand – 248007  
**December – 2026**

</div>

---

# CANDIDATE'S DECLARATION

We hereby certify that the project work entitled **"AI-Powered SmartCourtroom: An Evidence-Grounded Hybrid RAG and Legal Intelligence Framework for Indian Judicial Documents"** in partial fulfilment of the requirements for the award of the Degree of **BACHELOR OF TECHNOLOGY** in Computer Science and Engineering with specialization in Artificial Intelligence & Machine Learning and submitted to the School of Computer Science, University of Petroleum & Energy Studies, Dehradun, is an authentic record of our work carried out during the period from **[MONTH YEAR — Manual Confirmation Required] to December 2026** under the supervision of **Mr. Shriniwas S. Patil**, Assistant Professor, School of Computer Science, UPES Dehradun.

The matter presented in this project has not been submitted by us for the award of any other degree of this or any other University.

| Vansh Jain (500123435) | Aagman Sharma (500123462) | Hemang Singh (500122484) | Krishna Mittal (500124263) |
|---|---|---|---|

This is to certify that the above statement made by the candidates is correct to the best of my knowledge.

Date: December 2026  
**Mr. Shriniwas S. Patil**  
*Project Mentor, School of Computer Science, UPES Dehradun*

---

# ACKNOWLEDGEMENT

We wish to express our deep and sincere gratitude to our project mentor, **Mr. Shriniwas S. Patil**, Assistant Professor, School of Computer Science, UPES Dehradun, for his invaluable advice, constant encouragement, and unwavering support throughout every stage of this project. His critical technical feedback shaped the retrieval, verification, and evaluation architecture of SmartCourtroom.

We sincerely thank **Dr. Saurabh Shanu**, Cluster Head, School of Computer Science, UPES, for providing the necessary academic infrastructure and for reviewing our progress at critical milestones. We are grateful to the Dean, School of Computer Science, UPES Dehradun, and our Course and Activity Coordinators for their timely administrative support.

We acknowledge the open-source research community—particularly the maintainers of FastAPI, React, FAISS, Sentence-Transformers, LangGraph, PyMuPDF, `rank-bm25`, and Supabase—whose tools form the technical foundation of this system. Finally, we express our heartfelt gratitude to our families and friends for their encouragement throughout this project.

**Names:** Vansh Jain · Aagman Sharma · Hemang Singh · Krishna Mittal

---

# ABSTRACT

Legal professionals, advocates, and researchers in India face a genuine operational bottleneck when preparing briefs from lengthy judicial orders, multi-exhibit trial records, and evolving statutory regimes under the 2024 criminal law reforms (Bharatiya Nyaya Sanhita, Bharatiya Nagarik Suraksha Sanhita, and Bharatiya Sakshya Adhiniyam). Manually cross-checking dates, witness statements, and statutory provisos across dozens of PDFs is slow and error-prone. Traditional keyword search fails on semantic paraphrases, whereas pure dense semantic retrieval misses exact statutory section numbers and case citations. Furthermore, general-purpose Large Language Models (LLMs) risk fabricating citations, conflating party submissions with court holdings, and overlooking cross-document contradictions.

**AI-Powered SmartCourtroom** helps legal practitioners and researchers by providing an evidence-grounded, privacy-isolated Hybrid Retrieval-Augmented Generation (RAG) and Legal Intelligence workspace. Rather than replacing legal judgment, the system accelerates document review by linking every extracted claim, timeline event, and contradiction directly to its source document, page number, and passage. The system combines lexical **BM25Okapi** with dense **BAAI/bge-base-en-v1.5** embeddings indexed in **FAISS** (`IndexFlatIP`), fused via **Reciprocal Rank Fusion (RRF)** and refined by a **BAAI/bge-reranker-base** CrossEncoder. Phase 1 introduces an **Adaptive Query Router**, **Conditional Reranking** using BM25–FAISS agreement and RRF score margins, and persistent embedding, FAISS, and public reranker caches. Phase 2 adds **Claim-Level Verification**, **Evidence Coverage**, **Citation Verification 2.0**, **Attribution-Aware Passage Role Detection**, **Negation/Modality Consistency**, **Temporal IPC/BNS Awareness**, **Contradiction-Aware Analysis**, **Timeline Intelligence**, **Legal Evidence & Claim Graph**, and **Insufficient-Evidence / False-Premise Refusal**.

All private user documents are stored in **Supabase Storage** with Row Level Security (RLS) and strict tenant/case isolation, completely separated from the public **Research & Evaluation Framework**. The research benchmark corpus contains **50 post-2020 Indian Supreme Court judgments** (`1,434` pages, `3,807` chunks, `250` automatically generated queries, and `56` adversarial queries), while the currently completed production retrieval validation was conducted on a controlled **10-judgment, 945-chunk, 50-query subset**. On this 10-judgment Production BGE + CrossEncoder validation, **Hybrid + Reranker** achieved `MRR = 0.2621`, `Recall@5 = 0.4000`, and `nDCG@5 = 0.2913`, representing a `42.9%` relative `Recall@5` improvement over BM25 (`0.2800`) and BGE-FAISS (`0.2800`).

**Keywords:** Legal RAG, Hybrid Retrieval, BM25, BGE Embeddings, FAISS, Reciprocal Rank Fusion, CrossEncoder Reranking, Adaptive Query Routing, Citation Verification, Evidence Graph, IPC-BNS Transition, Indian Judicial Documents.

---

# TABLE OF CONTENTS

- Candidate's Declaration
- Acknowledgement
- Abstract
- List of Figures
- List of Tables
- **Chapter 1 — Introduction** (1.1 Background & Motivation, 1.2 Problem Statement, 1.3 Objectives, 1.4 Scope)
- **Chapter 2 — Literature Review** (2.1–2.21)
- **Chapter 3 — System Architecture & Design** (3.1–3.9)
- **Chapter 4 — Technology Stack** (4.1–4.5)
- **Chapter 5 — Implementation** (5.1–5.37)
- **Chapter 6 — Results and Discussion** (6.1–6.9)
- **Chapter 7 — Limitations and Future Work** (7.1–7.6)
- **Chapter 8 — Conclusion**
- **References**
- **Appendix A — Glossary**
- **Appendix B — System Requirements Specification**
- **Appendix C — GitHub Repository**

---

# LIST OF FIGURES

- **Fig. 3.1** Overall SmartCourtroom Layered Architecture (`fig_3_1_overall_architecture.svg`)
- **Fig. 3.2** End-to-End Query & Verification Data Flow (`fig_3_2_end_to_end_data_flow.svg`)
- **Fig. 3.3** SmartCourtroom Use Case Overview (`fig_3_3_use_case_diagram.svg`)
- **Fig. 3.4** Public Benchmark vs Private Case Isolation (`fig_3_4_public_vs_private_isolation.svg`)
- **Fig. 3.5** Document Ingestion & Processing Pipeline (`fig_3_5_document_processing.svg`)
- **Fig. 5.1** Hybrid RAG Architecture (`fig_5_1_hybrid_rag.svg`)
- **Fig. 5.2** Adaptive Query Router (`fig_5_2_adaptive_router.svg`)
- **Fig. 5.3** Conditional Reranking Policy (`fig_5_3_conditional_reranking.svg`)
- **Fig. 5.4** Corrective RAG (LangGraph State Machine) (`fig_5_4_corrective_rag_langgraph.svg`)
- **Fig. 5.5** Claim-Level Evidence Verification (`fig_5_5_claim_verification.svg`)
- **Fig. 5.6** Citation Verification 2.0 Dimensions (`fig_5_6_citation_verification_v2.svg`)
- **Fig. 5.7** Legal Evidence & Claim Graph (`fig_5_7_evidence_graph.svg`)
- **Fig. 5.8** Cross-Document Contradiction Detection (`fig_5_8_contradiction_detection.svg`)
- **Fig. 5.9** Timeline Intelligence Pipeline (`fig_5_9_timeline_intelligence.svg`)
- **Fig. 5.10** IPC-BNS Temporal Statutory Intelligence (`fig_5_10_ipc_bns_temporal.svg`)
- **Fig. 5.11** Multi-Agent Moot Court Architecture (`fig_5_11_moot_court_agents.svg`)
- **Fig. 5.12** Research Evaluation Framework (`fig_5_12_research_evaluation.svg`)
- **Fig. 5.13** Phase 4 CI/CD & Security Pipeline (`fig_5_13_cicd_pipeline.svg`)
- **Fig. 6.1** MRR Comparison (10-Judgment Production BGE + CrossEncoder) (`fig_6_1_mrr_comparison.svg`)
- **Fig. 6.2** Recall@5 Comparison (10-Judgment Production BGE + CrossEncoder) (`fig_6_2_recall_ndcg_comparison.svg`)

---

# CHAPTER 1 — INTRODUCTION

## 1.1 Background and Motivation
The digitization of Indian judicial records—spanning Supreme Court judgments, High Court orders, and multi-exhibit trial files—has created vast repositories of unstructured legal text. A single appellate judgment frequently spans dozens of pages and interleaves procedural history, competing party submissions, witness depositions, statutory quotations, and judicial *ratio decidendi*. Manual review of such records across multiple case files is time-consuming and prone to oversight.

Furthermore, India's 2024 criminal law transition from the **Indian Penal Code (IPC)**, **Code of Criminal Procedure (CrPC)**, and **Indian Evidence Act (IEA)** to the **Bharatiya Nyaya Sanhita (BNS)**, **Bharatiya Nagarik Suraksha Sanhita (BNSS)**, and **Bharatiya Sakshya Adhiniyam (BSA)** introduces temporal complexity. Incidents occurring before July 1, 2024 remain governed by historical provisions, while practitioners must simultaneously map corresponding 2024 provisions.

While Large Language Models (LLMs) offer fluent summarization, general-purpose LLMs risk fabricating case names, misattributing party arguments as court holdings, and overlooking cross-document contradictions. SmartCourtroom is motivated by the need for an **evidence-grounded, privacy-isolated, and scientifically evaluated** legal intelligence platform.

## 1.2 Problem Statement
1. **Keyword-Only Retrieval Limitations:** Lexical search (`BM25`) fails when queries use paraphrased legal concepts rather than exact statutory phrasing.
2. **Dense Semantic Retrieval Limitations:** Pure embedding search (`BGE-FAISS`) can miss exact section numbers (e.g., `Section 138 NI Act`) and specific case identifiers.
3. **LLM Hallucination & Citation Fabrication:** Unconstrained LLMs frequently invent plausible-sounding case names, section numbers, or holdings.
4. **Lack of Evidence Traceability & Attribution:** Standard RAG systems rarely distinguish a party's submission from a court's holding, nor do they expose page-level provenance.
5. **Cross-Document Contradictions & Timelines:** Multi-document case files often contain conflicting dates, amounts, or witness statements that single-passage retrieval overlooks.
6. **Private-Document Security & Reranking Latency:** Legal case files require strict tenant/user isolation, while CrossEncoder reranking introduces substantial CPU latency (`13.76 s` P95 in our 10-judgment validation) if applied unconditionally.

## 1.3 Objectives
1. **Private Case Workspace:** Build an authenticated, case-isolated PDF ingestion and analysis workspace backed by Supabase Storage and Row Level Security (RLS), ensuring zero cross-tenant leakage.
2. **Hybrid Retrieval & Adaptive Routing:** Combine `BM25Okapi`, `BAAI/bge-base-en-v1.5` FAISS (`IndexFlatIP`), Reciprocal Rank Fusion (RRF), and `BAAI/bge-reranker-base` with an Adaptive Query Router and Conditional Reranking to balance accuracy and latency.
3. **Legal Reliability & Explainability:** Implement Claim-Level Verification, Evidence Coverage, Citation Verification 2.0, Attribution Awareness, Negation Checks, Temporal IPC/BNS Context, Contradiction Detection, Timeline Intelligence, and Insufficient-Evidence Refusal.
4. **Scientific Evaluation & Production Engineering:** Establish an isolated Research & Evaluation Framework (`50` post-2020 SC judgments, `250` queries, `56` adversarial queries) alongside Docker, GitHub Actions CI, CodeQL, and `/health` + `/ready` observability.

## 1.4 Scope
SmartCourtroom is a **legal research, document intelligence, and decision-support system**. It **does not** replace lawyers, **does not** replace judges, **does not** determine guilt or innocence, and **does not** provide guaranteed legal outcomes.

---

# CHAPTER 2 — LITERATURE REVIEW

### 2.1 Legal Information Retrieval
Legal Information Retrieval (IR) requires high recall and exact statutory precision, as missing a single precedent or statutory proviso alters legal interpretation [10].

### 2.2 BM25 and Lexical Retrieval
Okapi BM25 [1] remains a strong baseline for legal search because it weights rare statutory terms and section numbers using inverse document frequency and document-length normalization.

### 2.3 Dense Semantic Retrieval
Dense bi-encoders map queries and passages into a shared vector space, capturing semantic paraphrases that share few surface tokens [2], [14].

### 2.4 Sentence Transformers and BGE
Sentence-BERT [2] and BAAI General Embedding (`BAAI/bge-base-en-v1.5`) [3] produce normalized 768-dimensional embeddings well-suited for inner-product similarity search.

### 2.5 FAISS Vector Search
FAISS [4] enables fast exact (`IndexFlatIP`) and approximate nearest-neighbor search over dense document embeddings.

### 2.6 Hybrid Retrieval
Combining lexical BM25 with dense semantic retrieval bridges the vocabulary gap while preserving exact-match precision.

### 2.7 Reciprocal Rank Fusion
Cormack et al. [5] showed that Reciprocal Rank Fusion (`RRF`) outperforms individual rankers without requiring score calibration across incompatible scales.

### 2.8 CrossEncoder Reranking
CrossEncoders jointly attend to query-passage pairs [6], yielding superior ranking accuracy at the cost of higher inference latency—directly motivating SmartCourtroom's Conditional Reranking policy.

### 2.9 Retrieval-Augmented Generation
Lewis et al. [7] introduced RAG to ground LLM generation in retrieved non-parametric memory, reducing factual hallucination.

### 2.10 Corrective RAG
Yan et al. [8] proposed Corrective RAG (CRAG) to evaluate retrieved evidence quality and trigger query rewriting when confidence is low.

### 2.11 Agentic RAG and LangGraph
LangGraph [9] models cyclic, stateful workflows—such as retrieve-evaluate-rewrite loops and multi-agent debates—as explicit state graphs.

### 2.12 Legal RAG Systems
Domain-specific legal NLP [10], [19] highlights the need for statutory awareness, attribution, and strict citation grounding.

### 2.13 Citation and Claim Verification
Claim-level decomposition and Natural Language Inference (NLI) / entailment checks [11], [17] verify whether cited passages actually support generated claims.

### 2.14 Legal Knowledge / Evidence Graphs
Structuring entities, claims, witnesses, and statutes into typed graphs [13] improves multi-hop explainability and provenance tracking.

### 2.15 Contradiction Detection
Cross-document fact comparison identifies conflicting dates, amounts, and assertions rather than silently selecting one account.

### 2.16 Temporal Legal Intelligence
Temporal information extraction [12] is critical in law to align incident dates with the statutory regime in force at that time [20]–[22].

### 2.17 Explainable and Responsible Legal AI
Transparent evidence coverage, refusal on insufficient evidence, and separation of retrieval relevance from legal authority are essential for responsible legal AI.

### 2.18 Existing Approaches and Their Limitations
This section compares general architectural categories of existing legal search and QA systems rather than making unsupported claims about specific commercial products.

#### 2.18.1 Traditional Keyword-Based Legal Search
Keyword and Boolean search engines excel at fast, interpretable matching of exact case names, statutory section numbers, and rare legal tokens. However, they suffer from vocabulary mismatch, fail on paraphrased legal queries, require users to know exact terminology, and do not connect claims, evidence, contradictions, or timelines.

#### 2.18.2 Dense Semantic Search Systems
Embedding-based retrieval captures semantic similarity and conceptual paraphrases. However, dense bi-encoders alone can underperform exact lexical retrieval for section numbers, case citations, party names, and rare statutory tokens—which is why SmartCourtroom does not rely solely on `BGE-FAISS`.

#### 2.18.3 Generic LLM Legal Chatbots
Common `Query -> LLM -> Answer` or `Query -> Basic Vector Search -> LLM` architectures risk hallucinated legal authorities, fabricated citations, weak provenance, confusion between party submissions and court holdings, and lack of insufficient-evidence refusal.

#### 2.18.4 Basic RAG Systems
A basic `Document -> Chunking -> Vector DB -> Top-K -> LLM` pipeline relies on a single retriever and lacks lexical fusion, CrossEncoder reranking, adaptive routing, claim verification, citation entailment, and contradiction awareness.

#### 2.18.5 Single-Document Legal Analysis Systems
Systems designed to summarize or query a single judgment cannot detect cross-document contradictions, reconstruct multi-exhibit timelines, or link claims across multiple case files.

#### 2.18.6 Unverified Generative Legal Analysis
Generating fluent legal prose without verification is risky because **retrieval relevance != factual support**, **citation presence != citation entailment**, **semantic similarity != legal authority**, and **LLM confidence != legal correctness**.

### 2.19 Proposed System: AI-Powered SmartCourtroom
SmartCourtroom progresses beyond traditional keyword search (`Query -> Keyword -> Docs`) and basic semantic RAG (`Query -> Embedding -> Vector Search -> LLM`) by orchestrating: `Query -> Query Analysis -> Adaptive Router -> BM25 / BGE-FAISS / Hybrid RRF -> Conditional CrossEncoder Reranking -> Adaptive Confidence -> Corrective RAG -> Grounded LLM -> Claim/Citation/Attribution/Negation/Contradiction Checks -> Provenance-Linked Response`.

| Stage | Architecture | Main Limitation Addressed |
|---|---|---|
| Traditional Search | Keyword matching | Exact retrieval only |
| Dense Retrieval | Embeddings + vector search | Vocabulary mismatch |
| Basic RAG | Dense retrieval + LLM | Grounded generation |
| Hybrid RAG | BM25 + FAISS + RRF | Lexical + semantic complementarity |
| SmartCourtroom | Hybrid + Router + Reranker + CRAG + Verification | Reliability, explainability, efficiency |

*Table 2.1. Architectural Progression (Conceptual)*

### 2.20 Advantages of the Proposed SmartCourtroom Architecture
1. **Complementary Retrieval (`2.20.1`):** `BM25` + `BGE-FAISS` + `RRF` combines exact statutory matching with semantic paraphrase discovery.
2. **Improved Ranking (`2.20.2`):** On the **completed 10-judgment validation subset**, `Recall@5` improved from `0.2800` (`BM25`) to `0.3200` (`Hybrid RRF`) to `0.4000` (`Hybrid + Reranker`), a **`42.9%` relative `Recall@5` improvement** (`((0.4000 - 0.2800) / 0.2800) * 100`).
3. **Quality–Latency Awareness (`2.20.3`):** CrossEncoder P95 latency (`13,763.89 ms`) vs Hybrid RRF (`114.47 ms`) motivates the Adaptive Router and Conditional Reranking.
4. **Evidence-Grounded Reliability & Explainability (`2.20.4–2.20.5`):** Outputs trace from `Document -> Page -> Chunk -> Passage -> Claim -> Citation`.
5. **Safer Failure Behaviour (`2.20.6`):** `Answer / Rewrite / Refuse` avoids forcing unsupported answers.
6. **Indian Legal Context & Private Isolation (`2.20.7–2.20.8`):** Separates historical `IPC/CrPC/IEA` from `BNS/BNSS/BSA` and scopes private cases via Supabase RLS.
7. **Research Evaluation (`2.20.9`):** Prepared 50-judgment corpus (`250` queries, `56` adversarial queries) + 10-judgment production validation.

### 2.21 Research Gap and Key Technical Contributions
| Capability | Keyword Search | Dense Search | Basic RAG | Proposed SmartCourtroom |
|---|---|---|---|---|
| Exact statutory retrieval | Strong | Variable | Variable | **BM25 + Hybrid** |
| Semantic paraphrase retrieval | Weak | Strong | Strong | **Strong** |
| Hybrid lexical + semantic retrieval | No | No | Usually No | **Yes** |
| Rank fusion | No | No | Usually No | **RRF** |
| CrossEncoder reranking | No | No | Optional | **Conditional** |
| Query-aware strategy selection | No | No | Usually No | **Adaptive Router** |
| Corrective retrieval | No | No | Usually No | **CRAG** |
| Claim-level evidence verification | No | No | Usually No | **Implemented** |
| Citation support verification | No | No | Limited | **Multi-dimensional** |
| Attribution & negation checking | No | No | Limited | **Implemented** |
| Contradiction, timeline & graph | No | No | Limited | **Implemented** |
| IPC/BNS temporal context | No | No | Limited | **Implemented** |
| Private case isolation | Depends | Depends | Depends | **User/case scoped** |
| Evaluation & AI regression | Limited | Limited | Rare | **Implemented** |

*Table 2.2. Comparative Analysis of Existing Architectural Categories and SmartCourtroom*

**Key System Contributions:** (1) Hybrid lexical-semantic legal retrieval, (2) RRF rank fusion, (3) Conditional CrossEncoder reranking, (4) Adaptive Query Routing, (5) Corrective RAG, (6) Claim-level evidence verification, (7) Multi-dimensional Citation Verification 2.0, (8) Evidence/timeline/contradiction intelligence, (9) IPC/BNS temporal context, and (10) Isolated research evaluation & CI regression testing.

---

# CHAPTER 3 — SYSTEM ARCHITECTURE & DESIGN

## 3.1 Overall System Architecture
SmartCourtroom is organized into six vertical layers spanning the React/Vite frontend, FastAPI API & Auth layer, Document Intelligence, Retrieval & RAG Intelligence, Legal Intelligence & Reliability, and Supabase/Cache Persistence. Figure 3.1 illustrates this layered architecture.

![Overall Architecture](SMARTCOURTROOM_REPORT_FIGURES/fig_3_1_overall_architecture.svg)
*Fig. 3.1. Overall SmartCourtroom Layered Architecture*

## 3.2 Module Interaction & Data Flow
Incoming queries pass through authentication, the Phase 1 Adaptive Query Router, Hybrid Retrieval + Conditional Reranking, Adaptive Confidence + CRAG, LLM generation, and Phase 2 Claim/Citation Verification before returning an explainable response. Figure 3.2 depicts this end-to-end flow.

![End-to-End Data Flow](SMARTCOURTROOM_REPORT_FIGURES/fig_3_2_end_to_end_data_flow.svg)
*Fig. 3.2. End-to-End Query & Verification Data Flow*

## 3.3 Use Case Diagram
The frontend exposes three primary actor workflows: **Private Case User** (upload PDFs, Case Q&A, Brief, Timeline), **Legal Intelligence Tools** (Evidence Graph, Contradictions, IPC-BNS Lens, Moot Court), and **Research & Evaluation User** (benchmark execution, Gold verification, CSV/JSON exports). Figure 3.3 summarizes these use cases.

![Use Case Diagram](SMARTCOURTROOM_REPORT_FIGURES/fig_3_3_use_case_diagram.svg)
*Fig. 3.3. SmartCourtroom Use Case Overview*

## 3.4 Document Processing Architecture
Uploaded PDFs undergo extension/MIME/path-traversal validation, PyMuPDF/pdfplumber extraction with OCR fallback, metadata extraction, cleaning, 180-word chunking (40-word overlap), and indexing with page-level provenance (Figure 3.5).

![Document Processing](SMARTCOURTROOM_REPORT_FIGURES/fig_3_5_document_processing.svg)
*Fig. 3.5. Document Ingestion & Processing Pipeline*

## 3.5 Public vs Private Data Architecture
Private user cases are stored in Supabase Storage (`lexai-private`) with RLS scoped by `(user_id, case_id)` and isolated caches, completely separated from `evaluation_data/` and `evaluation_framework/` (Figure 3.4).

![Public vs Private Isolation](SMARTCOURTROOM_REPORT_FIGURES/fig_3_4_public_vs_private_isolation.svg)
*Fig. 3.4. Public Benchmark vs Private Case Isolation*

---

# CHAPTER 4 — TECHNOLOGY STACK

## 4.1 Frontend Technologies
| Technology | Version | Purpose | Module |
|---|---|---|---|
| React | 18.x | Component-based SPA UI | `frontend/src/` |
| Vite | 5.4.x | Fast dev server & production bundler | `frontend/vite.config.js` |
| PWA / Service Worker | Built-in | Offline caching & install prompt | `frontend/public/sw.js` |

*Table 4.1. Frontend Technologies*

React and Vite were selected for modular component isolation (`CaseWorkspace.jsx`, `ResearchEvaluationDashboard.jsx`, `ReliabilityExplainabilityPanel.jsx`) and fast production bundling (`npm run build`).

## 4.2 Backend & API Technologies
| Technology | Version | Purpose | Module |
|---|---|---|---|
| Python | 3.11.9 | Core backend runtime | All `.py` modules |
| FastAPI | Project dependency configuration | Async REST & SSE streaming API | `main.py` |
| Uvicorn | Project dependency configuration | ASGI production server | `Dockerfile` |

*Table 4.2. Backend & API Technologies*

FastAPI provides native Pydantic validation, async background job dispatch (`202` `job_id`), and OpenAPI documentation.

## 4.3 AI, NLP & Retrieval Technologies
| Technology | Version | Purpose | Module |
|---|---|---|---|
| `rank-bm25` | Project dependency configuration | `BM25Okapi` lexical retrieval | `rag_pipeline.py`, `retrievers.py` |
| `sentence-transformers` | 6.3.0 | `BAAI/bge-base-en-v1.5` & `BAAI/bge-reranker-base` | `evaluation_framework/router.py` |
| `faiss-cpu` | 1.16.0 | `IndexFlatIP` dense vector search | `rag_pipeline.py`, `retrievers.py` |
| `PyTorch` | 2.15.0+cpu | Neural inference backend | `sentence-transformers` |
| `LangGraph` | Project dependency configuration | Stateful CRAG & Moot Court graphs | `graphs/rag_graph.py`, `graphs/moot_court_graph.py` |

*Table 4.3. AI, NLP & Retrieval Technologies*

## 4.4 Document Processing, Persistence & Infrastructure
| Technology | Version | Purpose | Module |
|---|---|---|---|
| PyMuPDF / pdfplumber | Project dependency configuration | PDF text extraction & page preservation | `rag_pipeline.py` |
| Supabase | Managed Service | PostgreSQL + RLS + Private Storage | `supabase_repository.py` |
| Docker & Compose | Multi-stage | Containerized backend & Nginx frontend | `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` |
| GitHub Actions | CI/CD | Automated tests, CodeQL, Dependabot, AI regression | `.github/workflows/` |

*Table 4.4. Document Processing, Persistence & Infrastructure*

## 4.5 External APIs & Services
| Service | Model / Endpoint | Purpose | Module |
|---|---|---|---|
| Groq API | `llama-3.3-70b-versatile` / `gpt-oss-120b` | Fast LLM generation & Moot Court | `llm_router.py`, `generate_answer.py` |
| Google Gemini API | Gemini Flash / Embedding | Fallback LLM & cloud embeddings | `llm_router.py` |
| AWS Open Data | `indian-supreme-court-judgments` (CC-BY-4.0) | Public benchmark PDF acquisition | `download_1000_judgments.py` |

*Table 4.5. External APIs & Services*

---

# CHAPTER 5 — IMPLEMENTATION

### 5.1 Document Ingestion
`main.py` and `document_analyzer.py` accept PDF uploads, validate extensions, MIME types, and file sizes, sanitize filenames against `../../` path traversal, and compute SHA-256 hashes for deduplication.

### 5.2 Text Extraction and OCR
`rag_pipeline.py` extracts page-wise text using PyMuPDF (`fitz`) with `pdfplumber` and OCR fallback for scanned exhibits, preserving exact page numbers for downstream provenance.

### 5.3 Metadata and Chunking
`metadata_extraction.py` extracts case title, court, case number, and date, cleans repeated headers/footers, and splits text into 180-word chunks with 40-word overlap to preserve cross-sentence context.

### 5.4 BM25 Retrieval
`BM25Okapi` scores exact statutory sections and legal terminology:
$$\text{score}(D, Q) = \sum_{i=1}^{n} \text{IDF}(q_i) \cdot \frac{f(q_i, D) \cdot (k_1 + 1)}{f(q_i, D) + k_1 \cdot \left(1 - b + b \cdot \frac{|D|}{\text{avgdl}}\right)}$$
where $D$ is a document chunk, $Q$ is the query, $f(q_i, D)$ is term frequency, $\text{IDF}(q_i)$ is inverse document frequency, $|D|$ is chunk length, $\text{avgdl}$ is average chunk length, and $k_1, b$ are saturation/length-normalization parameters.

### 5.5 BGE Embeddings
`BAAI/bge-base-en-v1.5` encodes chunks and queries into L2-normalized 768-dimensional vectors.

### 5.6 FAISS Semantic Search
Normalized vectors are indexed in `faiss.IndexFlatIP`, where inner product equals cosine similarity: $\text{sim}(q, d) = \mathbf{q}^\top \mathbf{d}$.

### 5.7 Hybrid Retrieval
Figure 5.1 illustrates the Hybrid RAG pipeline executing BM25 and BGE-FAISS in parallel to capture both exact statutory tokens and semantic paraphrases.

![Hybrid RAG](SMARTCOURTROOM_REPORT_FIGURES/fig_5_1_hybrid_rag.svg)
*Fig. 5.1. Hybrid RAG Architecture*

### 5.8 Reciprocal Rank Fusion
Rank-based fusion avoids incompatible raw-score scales:
$$\text{RRF}(d) = \sum_{r \in \{\text{BM25}, \text{FAISS}\}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60$$

### 5.9 CrossEncoder Reranking
`BAAI/bge-reranker-base` jointly scores `[query, chunk_text]` pairs from the RRF candidate pool using configurable batching (`batch_size=16`).

### 5.10 Adaptive Query Router
Figure 5.2 shows `evaluation_framework/router.py`, which classifies queries into `exact_section`, `legal_terminology`, `factual`, `semantic`, or `multi_concept` and estimates `EASY`, `MEDIUM`, or `HARD` difficulty.

![Adaptive Router](SMARTCOURTROOM_REPORT_FIGURES/fig_5_2_adaptive_router.svg)
*Fig. 5.2. Adaptive Query Router*

### 5.11 Conditional Reranking
Figure 5.3 illustrates `should_rerank()`, which skips CrossEncoder inference on `EASY` queries with high BM25–FAISS overlap and sufficient RRF score margin, invoking CrossEncoder on `HARD` or ambiguous queries.

![Conditional Reranking](SMARTCOURTROOM_REPORT_FIGURES/fig_5_3_conditional_reranking.svg)
*Fig. 5.3. Conditional Reranking Policy*

### 5.12 Retrieval Caching
`evaluation_framework/cache.py` persists embeddings (`.npy`), FAISS indexes (`.faiss`), and public reranker scores keyed by corpus hash, chunking config, and model name.

### 5.13 Adaptive Retrieval Confidence
`adaptive_retrieval_confidence.py` combines dense similarity, BM25 score, RRF rank, calibrated CrossEncoder logits, source diversity, and lexical overlap to recommend `answer`, `rewrite_and_retry`, or `refuse`. This is a retrieval-support signal, not a probability of legal correctness.

### 5.14 Corrective RAG
`graphs/rag_graph.py` rewrites ambiguous queries and retries retrieval when initial evidence confidence falls below threshold.

### 5.15 LangGraph
Figure 5.4 shows the LangGraph state machine orchestrating cyclic Corrective RAG workflows.

![Corrective RAG](SMARTCOURTROOM_REPORT_FIGURES/fig_5_4_corrective_rag_langgraph.svg)
*Fig. 5.4. Corrective RAG (LangGraph State Machine)*

### 5.16 Grounded Answer Generation
`generate_answer.py` and `llm_router.py` construct prompts separating system instructions from untrusted retrieved document text, without exposing internal chain-of-thought.

### 5.17 Claim-Level Verification
Figure 5.5 illustrates `legal_reliability.py`, which filters greetings/headings and classifies each verifiable claim into `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`, or `CONTRADICTED`.

![Claim Verification](SMARTCOURTROOM_REPORT_FIGURES/fig_5_5_claim_verification.svg)
*Fig. 5.5. Claim-Level Evidence Verification*

### 5.18 Evidence Coverage
$$\text{Evidence Coverage (\%)} = \frac{\text{Supported} + 0.5 \times \text{Partially Supported}}{\text{Total Verifiable Claims}} \times 100$$
For example, if an answer has 8 verifiable claims (6 supported, 1 partially supported, 1 unsupported), Evidence Coverage is $(6 + 0.5)/8 \times 100 = 81.25\%$. This is strictly an evidence-support metric, not a probability of legal correctness.

### 5.19 Citation Verification 2.0
Figure 5.6 shows `verify_citations_v2()`, which reports independent rates for Existence, Validity, Passage Support, Entailment, Coverage, and Attribution Accuracy.

![Citation Verification 2.0](SMARTCOURTROOM_REPORT_FIGURES/fig_5_6_citation_verification_v2.svg)
*Fig. 5.6. Citation Verification 2.0 Dimensions*

### 5.20 Attribution Awareness
`detect_passage_role()` distinguishes `court_holding`, `court_reasoning`, `party_submission`, `counsel_argument`, `witness_statement`, `quoted_precedent`, `statutory_text`, `procedural_history`, `factual_allegation`, and `uncertain`.

### 5.21 Negation and Modality
`check_negation_consistency()` flags polarity mismatches (e.g., *granted* vs *not granted*) and modality terms (`may`, `shall`, `must`, `alleged`, `prima facie`).

### 5.22 Contradiction Detection
Figure 5.8 illustrates `contradiction_detector.py`, which detects cross-document conflicts in amounts, dates, and notice service, preserving both accounts with provenance.

![Contradiction Detection](SMARTCOURTROOM_REPORT_FIGURES/fig_5_8_contradiction_detection.svg)
*Fig. 5.8. Cross-Document Contradiction Detection*

### 5.23 Timeline Intelligence
Figure 5.9 shows `timeline_engine.py`, which extracts normalized dates, orders events chronologically, and flags date conflicts.

![Timeline Intelligence](SMARTCOURTROOM_REPORT_FIGURES/fig_5_9_timeline_intelligence.svg)
*Fig. 5.9. Timeline Intelligence Pipeline*

### 5.24 Evidence Graph
Figure 5.7 illustrates `evidence_graph.py`, which models 12 legal node types and 10 typed edges (`SUPPORTS`, `CONTRADICTS`, `CITES`, `REBUTS`, etc.) with page/passage provenance.

![Evidence Graph](SMARTCOURTROOM_REPORT_FIGURES/fig_5_7_evidence_graph.svg)
*Fig. 5.7. Legal Evidence & Claim Graph*

### 5.25 Evidence Matrix
Synchronizes claims against supporting and contradicting exhibits inside `CaseWorkspace.jsx`.

### 5.26 Evidence Gap Analysis
Identifies unsupported claims and missing evidentiary links without fabricating facts.

### 5.27 IPC/BNS Intelligence
Figure 5.10 shows `bns_lens.py` and `legal_reliability.py`, which separate pre-July 2024 historical frameworks (`IPC/CrPC/IEA`) from current corresponding provisions (`BNS/BNSS/BSA`).

![IPC-BNS Temporal](SMARTCOURTROOM_REPORT_FIGURES/fig_5_10_ipc_bns_temporal.svg)
*Fig. 5.10. IPC-BNS Temporal Statutory Intelligence*

### 5.28 Private Case RAG
`private_case_rag.py` scopes indexing and retrieval strictly to `(user_id, case_id)`.

### 5.29 Private Evidence Verification
Verifies Private Case Q&A claims against uploaded case exhibits with source filename and page numbers.

### 5.30 Moot Court / Agentic Workflow
Figure 5.11 illustrates `graphs/moot_court_graph.py`, which orchestrates **Petitioner (Groq)**, **Respondent (Groq)**, and **Presiding Bench (Gemini)** with an 8-category scorecard for educational simulation.

![Moot Court](SMARTCOURTROOM_REPORT_FIGURES/fig_5_11_moot_court_agents.svg)
*Fig. 5.11. Multi-Agent Moot Court Architecture*

### 5.31 Supabase
`supabase_repository.py` manages PostgreSQL tables, RLS policies, and private `lexai-private` storage buckets.

### 5.32 Security and Privacy
`security.py` enforces authentication, rate limiting, PII redaction, path-traversal protection, untrusted-data prompt-injection separation, and backend-only `SUPABASE_SERVICE_ROLE_KEY`.

### 5.33 Research Evaluation Framework
Figure 5.12 illustrates `evaluation_framework/`, which implements corpus management, query generation, Gold-150 verification, 56 adversarial queries, and `ResearchEvaluationDashboard.jsx`. Standard IR metrics (`Precision@K`, `Recall@K`, `MRR`, `MAP`, `nDCG@K`) are strictly bounded in $[0, 1]$ via document-level deduplication.

![Research Evaluation](SMARTCOURTROOM_REPORT_FIGURES/fig_5_12_research_evaluation.svg)
*Fig. 5.12. Research Evaluation Framework*

### 5.34 CI/CD
Figure 5.13 shows `.github/workflows/ci.yml`, `codeql.yml`, `dependabot.yml`, `research_benchmark.yml`, and `ci_ai_regression.py` automating testing, security scanning, and AI regression gating.

![CI/CD Pipeline](SMARTCOURTROOM_REPORT_FIGURES/fig_5_13_cicd_pipeline.svg)
*Fig. 5.13. Phase 4 CI/CD & Security Pipeline*

### 5.35 Docker and Production Engineering
`Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `/health`, and `/ready` provide reproducible containerized deployment and subsystem readiness checks.

### 5.36 Mathematical Framework
SmartCourtroom's retrieval and evaluation pipelines rely on standard, bounded Information Retrieval (IR) formulations:
- **Vector Similarity:** For L2-normalized BGE vectors, inner product equals cosine similarity: $\text{sim}(q, d) = \mathbf{q}^\top \mathbf{d} = \frac{\mathbf{q} \cdot \mathbf{d}}{\|\mathbf{q}\| \|\mathbf{d}\|}$.
- **Precision@K & Recall@K:** $\text{Precision@K} = \frac{|\text{Relevant} \cap \text{Top-K}|}{K}$ and $\text{Recall@K} = \frac{|\text{Relevant} \cap \text{Top-K}|}{|\text{Relevant}|}$.
- **HitRate@K:** $1$ if $|\text{Relevant} \cap \text{Top-K}| \ge 1$, else $0$ (averaged across queries).
- **Mean Reciprocal Rank (MRR):** $\text{MRR} = \frac{1}{|Q|}\sum_{i=1}^{|Q|}\frac{1}{\text{rank}_i}$, rewarding early placement of the first relevant document.
- **AP & MAP:** $\text{AP} = \frac{\sum_{k} P(k)\cdot \text{rel}(k)}{|\text{Relevant}|}$ and $\text{MAP} = \frac{1}{|Q|}\sum_{q \in Q}\text{AP}(q)$.
- **DCG & nDCG@K:** $\text{DCG@K} = \sum_{i=1}^{K}\frac{2^{\text{rel}_i}-1}{\log_2(i+1)}$ and $\text{nDCG@K} = \frac{\text{DCG@K}}{\text{IDCG@K}}$, strictly bounded in $[0, 1]$ via document-level deduplication and verified by invariant unit tests.
- **Relative Improvement (%):** $\frac{\text{New} - \text{Baseline}}{\text{Baseline}} \times 100$ (e.g., `+42.9%` Recall@5 from BM25 `0.2800` to Hybrid+Reranker `0.4000` on the 10-judgment validation subset).
- **Latency Metrics:** Mean, Median, P50, and P95 latency (ms) capture interactive tail latency.

### 5.37 Algorithm Pseudocode
```text
Algorithm 1: Hybrid Legal Retrieval
Input: Query Q, Top-N pool, k=60
1. Retrieve Top-N BM25 candidates
2. Encode Q using BGE and retrieve Top-N FAISS candidates
3. Fuse rankings using RRF(d) = sum(1 / (k + rank_r(d)))
4. Return fused candidates
```

```text
Algorithm 2: Conditional Reranking
1. Classify query type and estimate difficulty (EASY / MEDIUM / HARD)
2. Run initial BM25 + FAISS + RRF retrieval
3. Compute BM25-FAISS overlap and RRF score margin
4. IF reranking condition satisfied: CrossEncoder rerank ELSE retain RRF
5. Return Top-K
```

```text
Algorithm 3: Corrective RAG
1. Retrieve evidence and estimate retrieval confidence
2. IF high: generate answer ELSE IF medium: rewrite query & retry ELSE: refuse
3. Verify generated answer and return evidence-grounded response
```

```text
Algorithm 4: Claim Verification
1. Decompose answer into verifiable claims
2. For each claim: match evidence, verify citation, attribution, and negation
3. Assign SUPPORTED / PARTIALLY_SUPPORTED / UNSUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE
4. Calculate Evidence Coverage (%) and return verification summary
```

---

# CHAPTER 6 — RESULTS AND DISCUSSION

## 6.1 Prepared Research Corpus & Benchmark Summary
The research benchmark corpus contains **50 post-2020 Indian Supreme Court judgments**, while the currently completed production retrieval validation was conducted on a controlled **10-judgment subset**. Auto-generated queries are explicitly distinguished from human-verified Gold queries (`0` human-verified so far).

| Metric | Value | Status |
|---|---|---|
| Prepared Judgments | 50 (post-2020, AWS Open Data CC-BY-4.0) | `AUTO-GENERATED` |
| Total Pages / Chunks | 1,434 pages / 3,807 chunks | `AUDITED (PASS)` |
| Automatic Queries | 250 (50 per category) | `AUTO-GENERATED` |
| Human-Verified Gold Queries | 0 / 250 | `PENDING` |
| Adversarial Queries | 56 (8 categories) | `AUTO-GENERATED` |

*Table 6.1. Prepared Research Corpus & Benchmark Summary*

## 6.2 Experimental Setup
The production validation subset comprises **10 judgments**, **945 chunks**, and **50 queries** evaluated using `BM25Okapi`, `BAAI/bge-base-en-v1.5` (768-dim, L2-normalized), `faiss.IndexFlatIP`, RRF ($k=60$), and `BAAI/bge-reranker-base` on CPU.

## 6.3 Production Pipeline Validation on 10-Judgment Subset
| Method | Precision@5 | Recall@5 | MRR | nDCG@5 | P95 Latency (ms) |
|---|---:|---:|---:|---:|---:|
| **BM25** (`BM25Okapi`) | 0.0560 | 0.2800 | 0.2129 | 0.2193 | 12.68 |
| **BGE-FAISS** (`BAAI/bge-base-en-v1.5`) | 0.0560 | 0.2800 | 0.2044 | 0.2194 | 110.26 |
| **Hybrid RRF** (`BM25 + BGE-FAISS`) | 0.0640 | 0.3200 | 0.2354 | 0.2479 | 114.47 |
| **Hybrid + BGE Reranker** (`BAAI/bge-reranker-base`) | **0.0800** | **0.4000** | **0.2621** | **0.2913** | 13,763.89 |

*Table 6.2. Production Pipeline Validation on 10-Judgment Subset*

## 6.4 Relative Improvements
- **BM25 $\to$ Hybrid RRF:** `Recall@5` improved by `+14.3%` (`0.2800` $\to$ `0.3200`) and `MRR` by `+10.6%` (`0.2129` $\to$ `0.2354`).
- **BM25 $\to$ Hybrid + BGE Reranker:** `Recall@5` improved by **`+42.9%`** (`0.2800` $\to$ `0.4000`), `MRR` by `+23.1%` (`0.2129` $\to$ `0.2621`), and `nDCG@5` by `+32.8%` (`0.2193` $\to$ `0.2913`).

## 6.5 Quality–Latency Tradeoff
While **Hybrid + BGE Reranker** achieves the highest retrieval quality, its CPU P95 latency (`13,763.89 ms`) is over $120\times$ higher than Hybrid RRF (`114.47 ms`). This empirical tradeoff directly motivates Phase 1's **Conditional Reranking** policy.

## 6.6 Figures
Figure 6.1 and Figure 6.2 visualize the MRR and Recall@5 progression across the four retrieval stages.

![MRR Comparison](SMARTCOURTROOM_REPORT_FIGURES/fig_6_1_mrr_comparison.svg)
*Fig. 6.1. MRR Comparison (10-Judgment Production BGE + CrossEncoder)*

![Recall Comparison](SMARTCOURTROOM_REPORT_FIGURES/fig_6_2_recall_ndcg_comparison.svg)
*Fig. 6.2. Recall@5 Comparison (10-Judgment Production BGE + CrossEncoder)*

## 6.7 Full 50-Judgment Benchmark — Pending Final Execution
The 50-judgment corpus (`3,807` chunks, `250` queries) is audited and ready for GPU/Colab execution; results will be populated below upon completion:

| Method | Precision@5 | Recall@5 | MRR | nDCG@5 | P95 Latency (ms) | Status |
|---|---:|---:|---:|---:|---:|---|
| BM25 | — | — | — | — | — | `PENDING FINAL EXECUTION` |
| BGE-FAISS | — | — | — | — | — | `PENDING FINAL EXECUTION` |
| Hybrid RRF | — | — | — | — | — | `PENDING FINAL EXECUTION` |
| Hybrid + BGE Reranker | — | — | — | — | — | `PENDING FINAL EXECUTION` |
| Conditional Rerank | — | — | — | — | — | `PENDING FINAL EXECUTION` |
| Adaptive Router | — | — | — | — | — | `PENDING FINAL EXECUTION` |

*Table 6.3. Full 50-Judgment Benchmark — Pending Final Execution*

## 6.8 Testing (`39/39` Passed)
| Test Suite | Tests | Result | Scope Validated |
|---|---:|---|---|
| `test_phase1_adaptive_retrieval.py` | 7 | **PASS** | ID normalization, router, agreement, persistent caches |
| `test_phase2_legal_reliability.py` | 4 | **PASS** | Claims, Citations 2.0, attribution, negation, temporal IPC/BNS |
| `test_phase3_research_evaluation.py` | 2 | **PASS** | Benchmark integrity audit, Phase 3 runner & report |
| `test_phase4_production.py` | 3 | **PASS** | Path traversal, prompt injection, 25-query CI regression gate |
| `test_evaluation_framework.py` | 6 | **PASS** | Ranking metrics, `[0, 1]` nDCG/MAP invariants, BM25/RRF |
| `test_5_phases.py` | 5 | **PASS** | Provenance, evidence gaps, matrix sync, BNS, security isolation |
| `test_new_features.py` | 12 | **PASS** | Confidence calibration, contradictions, graph, timeline, moot court |

*Table 6.4. Automated Test Suite Verification Summary*

Note: Passing unit and regression tests verifies software invariants and deterministic logic; it does **not** prove legal correctness or replace human expert review.

## 6.9 Threats to Validity
1. **Small Production Sample:** Current BGE + CrossEncoder metrics are measured on 10 judgments (50 queries), not all 50 judgments.
2. **Auto-Generated Queries:** `0` of `250` queries are human-verified (`Gold-50/100/150` pending).
3. **Hardware & Provider Variability:** CPU-only reranking latency differs from GPU inference, and external LLM APIs are excluded from deterministic CI.

---

# CHAPTER 7 — LIMITATIONS AND FUTURE WORK

## 7.1 Technical Limitations
CrossEncoder reranking incurs `13.76 s` P95 latency on CPU; GPU acceleration is required for interactive reranking at scale.

## 7.2 Retrieval / Evaluation Limitations
The full 50-judgment Production BGE + CrossEncoder benchmark and Gold-150 human verification remain pending.

## 7.3 Legal-Domain Limitations
Semantic similarity does not establish binding precedent, IPC/BNS mappings require human legal verification, and processing is currently English-centric.

## 7.4 Security / Deployment Limitations
Containerized deployment relies on external Supabase and LLM provider availability.

## 7.5 Responsible AI Limitations
SmartCourtroom is a decision-support tool and cannot adjudicate disputes or guarantee legal outcomes.

## 7.6 Future Work
Complete Gold-150 expert legal annotation, execute the full 50/100-judgment GPU benchmark, fine-tune legal-domain bi-encoders/rerankers, and add multilingual Indian legal NLP support.

---

# CHAPTER 8 — CONCLUSION

AI-Powered SmartCourtroom demonstrates that combining lexical `BM25Okapi`, dense `BAAI/bge-base-en-v1.5` FAISS retrieval, Reciprocal Rank Fusion, conditional `BAAI/bge-reranker-base` reranking, and multi-dimensional legal reliability verification produces an auditable, privacy-isolated legal intelligence framework. On the 10-judgment production validation subset, Hybrid + Reranker improved `Recall@5` by `42.9%` over single-modality baselines (`0.2800` $\to$ `0.4000`), while `39/39` automated tests and production CI/CD workflows validate system reliability and security.

---

# REFERENCES

1. Robertson, S., & Zaragoza, H. (2009). The Probabilistic Relevance Framework: BM25 and Beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
2. Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks. *EMNLP 2019*.
3. Xiao, S., et al. (2023). C-Pack: Packaged Resources To Advance General Chinese Embedding (BGE). *arXiv:2309.07597*.
4. Johnson, J., Douze, M., & Jégou, H. (2019). Billion-scale similarity search with GPUs (FAISS). *IEEE Transactions on Big Data*.
5. Cormack, G. V., Clarke, C. L., & Buettcher, S. (2009). Reciprocal rank fusion outperforms condorcet and individual rank learning methods. *SIGIR 2009*.
6. Nogueira, R., & Cho, K. (2019). Passage Re-ranking with BERT. *arXiv:1901.04085*.
7. Lewis, P., et al. (2020). Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. *NeurIPS 2020*.
8. Yan, S.-Q., et al. (2024). Corrective Retrieval Augmented Generation. *arXiv:2401.15884*.
9. LangChain AI. (2024). LangGraph: Stateful, multi-actor applications with LLMs.
10. Chalkidis, I., et al. (2020). LEGAL-BERT: The Muppets straight out of Law School. *EMNLP 2020*.
11. Rashkin, H., et al. (2023). Measuring Attribution in Natural Language Generation Models. *Computational Linguistics*.
12. Pustejovsky, J., et al. (2003). TimeML: Robust Specification of Event and Temporal Expressions in Text. *New Directions in Question Answering*.
13. Hogan, A., et al. (2021). Knowledge Graphs. *ACM Computing Surveys*, 54(4), 1–37.
14. Karpukhin, V., et al. (2020). Dense Passage Retrieval for Open-Domain Question Answering. *EMNLP 2020*.
15. Järvelin, K., & Kekäläinen, J. (2002). Cumulated gain-based evaluation of IR techniques. *ACM TOIS*, 20(4), 422–446.
16. Voorhees, E. M. (1999). The TREC-8 Question Answering Track Report. *TREC*.
17. Gao, L., et al. (2023). Enabling Large Language Models to Generate Text with Citations. *EMNLP 2023*.
18. Es, S., et al. (2024). RAGAS: Automated Evaluation of Retrieval Augmented Generation. *EACL 2024*.
19. Zhong, H., et al. (2020). How Does NLP Benefit Legal System: A Summary of Legal Artificial Intelligence. *ACL 2020*.
20. Government of India. (2023). *The Bharatiya Nyaya Sanhita, 2023* (Act No. 45 of 2023).
21. Government of India. (2023). *The Bharatiya Nagarik Suraksha Sanhita, 2023* (Act No. 46 of 2023).
22. Government of India. (2023). *The Bharatiya Sakshya Adhiniyam, 2023* (Act No. 47 of 2023).
23. AWS Open Data Registry. (2024). *Indian Supreme Court Judgments Dataset (CC-BY-4.0)*.
24. Ramírez, S. (2018). FastAPI: Modern, fast web framework for building APIs with Python.
25. Supabase Inc. (2024). *Supabase Documentation: PostgreSQL Row Level Security & Storage*.

---

# APPENDIX A — GLOSSARY
- **BGE:** BAAI General Embedding (`BAAI/bge-base-en-v1.5`)
- **BM25:** Best Matching 25 lexical ranking function
- **BNS / BNSS / BSA:** Bharatiya Nyaya Sanhita / Bharatiya Nagarik Suraksha Sanhita / Bharatiya Sakshya Adhiniyam (2024)
- **CRAG:** Corrective Retrieval-Augmented Generation
- **FAISS:** Facebook AI Similarity Search
- **MRR / MAP / nDCG:** Mean Reciprocal Rank / Mean Average Precision / Normalized Discounted Cumulative Gain
- **RLS:** Row Level Security (Supabase PostgreSQL)
- **RRF:** Reciprocal Rank Fusion

# APPENDIX B — SYSTEM REQUIREMENTS SPECIFICATION
- **Backend:** Python 3.11+, FastAPI, 8 GB+ RAM (GPU optional for BGE/CrossEncoder)
- **Frontend:** Node.js 20+, React 18, Vite 5
- **Database/Storage:** Supabase (PostgreSQL + RLS + Private Storage)

# APPENDIX C — GITHUB REPOSITORY
- **URL:** `https://github.com/KrishnaMittal4/ai-powered-smartcourtroom`
- **Setup:** `python -m pip install -r requirements.txt` and `cd frontend && npm install && npm run build`
