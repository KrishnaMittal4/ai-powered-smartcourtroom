# SMARTCOURTROOM DIAGRAM INDEX

| Figure | Title | Source Modules Inspected | Report Section | SVG Filename |
|---|---|---|---|---|
| **Fig. 3.1** | Overall SmartCourtroom Layered Architecture | `main.py`, `frontend/`, `rag_pipeline.py`, `legal_reliability.py`, `supabase_repository.py` | 3.1 | `SMARTCOURTROOM_REPORT_FIGURES/fig_3_1_overall_architecture.svg` |
| **Fig. 3.2** | End-to-End Query & Verification Data Flow | `evaluation_framework/router.py`, `retrievers.py`, `legal_reliability.py` | 3.2 | `SMARTCOURTROOM_REPORT_FIGURES/fig_3_2_end_to_end_data_flow.svg` |
| **Fig. 3.3** | SmartCourtroom Use Case Overview | `frontend/src/components/Sidebar.jsx`, `CaseWorkspace.jsx`, `ResearchEvaluationDashboard.jsx` | 3.3 | `SMARTCOURTROOM_REPORT_FIGURES/fig_3_3_use_case_diagram.svg` |
| **Fig. 3.4** | Public Benchmark vs Private Case Isolation | `supabase_repository.py`, `rag_cache.py`, `evaluation_framework/` | 3.5 | `SMARTCOURTROOM_REPORT_FIGURES/fig_3_4_public_vs_private_isolation.svg` |
| **Fig. 3.5** | Document Ingestion & Processing Pipeline | `rag_pipeline.py`, `metadata_extraction.py`, `document_analyzer.py` | 3.4 | `SMARTCOURTROOM_REPORT_FIGURES/fig_3_5_document_processing.svg` |
| **Fig. 5.1** | Hybrid RAG Architecture | `rag_pipeline.py`, `evaluation_framework/retrievers.py` | 5.5 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_1_hybrid_rag.svg` |
| **Fig. 5.2** | Adaptive Query Router | `evaluation_framework/router.py` | 5.8 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_2_adaptive_router.svg` |
| **Fig. 5.3** | Conditional Reranking Policy | `evaluation_framework/router.py`, `retrievers.py` | 5.9 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_3_conditional_reranking.svg` |
| **Fig. 5.4** | Corrective RAG (LangGraph State Machine) | `graphs/rag_graph.py`, `adaptive_retrieval_confidence.py` | 5.12–5.13 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_4_corrective_rag_langgraph.svg` |
| **Fig. 5.5** | Claim-Level Evidence Verification | `legal_reliability.py` | 5.15 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_5_claim_verification.svg` |
| **Fig. 5.6** | Citation Verification 2.0 Dimensions | `legal_reliability.py`, `citation_verification.py` | 5.17 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_6_citation_verification_v2.svg` |
| **Fig. 5.7** | Legal Evidence & Claim Graph | `evidence_graph.py` | 5.22 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_7_evidence_graph.svg` |
| **Fig. 5.8** | Cross-Document Contradiction Detection | `contradiction_detector.py` | 5.20 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_8_contradiction_detection.svg` |
| **Fig. 5.9** | Timeline Intelligence Pipeline | `timeline_engine.py` | 5.21 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_9_timeline_intelligence.svg` |
| **Fig. 5.10** | IPC-BNS Temporal Statutory Intelligence | `bns_lens.py`, `legal_reliability.py` | 5.25 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_10_ipc_bns_temporal.svg` |
| **Fig. 5.11** | Multi-Agent Moot Court Architecture | `moot_court.py`, `graphs/moot_court_graph.py` | 5.29 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_11_moot_court_agents.svg` |
| **Fig. 5.12** | Research Evaluation Framework | `evaluation_framework/corpus_manager.py`, `query_generator.py`, `phase3_runner.py` | 5.32 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_12_research_evaluation.svg` |
| **Fig. 5.13** | Phase 4 CI/CD & Security Pipeline | `.github/workflows/ci.yml`, `codeql.yml`, `Dockerfile`, `frontend/Dockerfile` | 5.33 | `SMARTCOURTROOM_REPORT_FIGURES/fig_5_13_cicd_pipeline.svg` |
| **Fig. 6.1** | MRR Comparison (10-Judgment Production BGE + CrossEncoder) | `SMARTCOURTROOM_EVALUATION_REPORT.md` | 6.3 | `SMARTCOURTROOM_REPORT_FIGURES/fig_6_1_mrr_comparison.svg` |
| **Fig. 6.2** | Recall@5 Comparison (10-Judgment Production BGE + CrossEncoder) | `SMARTCOURTROOM_EVALUATION_REPORT.md` | 6.3 | `SMARTCOURTROOM_REPORT_FIGURES/fig_6_2_recall_ndcg_comparison.svg` |
