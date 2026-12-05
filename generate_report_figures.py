"""
Generate publication-quality, A4-readable, structurally distinct SVG diagrams
for the AI-Powered SmartCourtroom Major Project Report.
"""

from pathlib import Path

OUT_DIR = Path("SMARTCOURTROOM_REPORT_FIGURES")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _svg_header(title: str, w: int = 860, h: int = 480) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'style="background:#ffffff;font-family:Segoe UI,Arial,sans-serif;">\n'
        f'  <defs>\n'
        f'    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">\n'
        f'      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>\n'
        f'    </marker>\n'
        f'    <filter id="shadow" x="-4%" y="-4%" width="108%" height="108%">\n'
        f'      <feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#0f172a" flood-opacity="0.06"/>\n'
        f'    </filter>\n'
        f'  </defs>\n'
        f'  <text x="{w//2}" y="28" text-anchor="middle" font-size="16" font-weight="700" fill="#1e3a8a">{title}</text>\n'
    )


def _box(x: int, y: int, w: int, h: int, label: str, sub: str = "", fill: str = "#eff6ff", stroke: str = "#1d4ed8") -> str:
    s = f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.6" filter="url(#shadow)"/>\n'
    if sub:
        s += f'  <text x="{x + w//2}" y="{y + h//2 - 4}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0f172a">{label}</text>\n'
        s += f'  <text x="{x + w//2}" y="{y + h//2 + 12}" text-anchor="middle" font-size="9.5" fill="#475569">{sub}</text>\n'
    else:
        s += f'  <text x="{x + w//2}" y="{y + h//2 + 4}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#0f172a">{label}</text>\n'
    return s


def _zone(x: int, y: int, w: int, h: int, title: str, fill: str = "#f8fafc", stroke: str = "#cbd5e1", dashed: bool = True) -> str:
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    return (
        f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.4"{dash}/>\n'
        f'  <text x="{x + 12}" y="{y + 18}" font-size="10.5" font-weight="700" fill="#334155">{title}</text>\n'
    )


def _diamond(cx: int, cy: int, rx: int, ry: int, label: str, fill: str = "#fef3c7", stroke: str = "#d97706") -> str:
    pts = f"{cx},{cy-ry} {cx+rx},{cy} {cx},{cy+ry} {cx-rx},{cy}"
    return (
        f'  <polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.6" filter="url(#shadow)"/>\n'
        f'  <text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">{label}</text>\n'
    )


def _arrow(x1: int, y1: int, x2: int, y2: int, label: str = "", color: str = "#334155") -> str:
    s = f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.6" marker-end="url(#arrow)"/>\n'
    if label:
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2 - 5
        s += f'  <text x="{mx}" y="{my}" text-anchor="middle" font-size="9.5" font-weight="600" fill="{color}">{label}</text>\n'
    return s


def _poly(pts: list[tuple[int, int]], label: str = "", color: str = "#334155") -> str:
    p_str = " ".join(f"{x},{y}" for x, y in pts)
    s = f'  <polyline points="{p_str}" fill="none" stroke="{color}" stroke-width="1.6" marker-end="url(#arrow)"/>\n'
    if label and len(pts) >= 2:
        mx, my = (pts[0][0] + pts[1][0]) // 2, (pts[0][1] + pts[1][1]) // 2 - 5
        s += f'  <text x="{mx}" y="{my}" text-anchor="middle" font-size="9.5" font-weight="600" fill="{color}">{label}</text>\n'
    return s


def _flow_diagram(filename: str, title: str, steps: list[tuple[str, str, str, str]]) -> None:
    w, h = 780, 70 + len(steps) * 68
    out = [_svg_header(title, w, h)]
    bw, bh = 380, 44
    bx = (w - bw) // 2
    for i, (lbl, sub, fill, stroke) in enumerate(steps):
        y = 50 + i * 68
        out.append(_box(bx, y, bw, bh, lbl, sub, fill, stroke))
        if i < len(steps) - 1:
            out.append(_arrow(w // 2, y + bh, w // 2, y + 68))
    out.append("</svg>")
    (OUT_DIR / filename).write_text("".join(out), encoding="utf-8")


def _bar_chart(filename: str, title: str, bars: list[tuple[str, float, str]], unit: str = "") -> None:
    w, h = 720, 320
    max_v = max((b[1] for b in bars), default=1.0) or 1.0
    out = [_svg_header(title, w, h)]
    bar_w, gap, base_y = 100, 45, 260
    start_x = (w - (len(bars) * bar_w + (len(bars) - 1) * gap)) // 2
    out.append(f'  <line x1="60" y1="{base_y}" x2="{w-40}" y2="{base_y}" stroke="#94a3b8" stroke-width="1.5"/>\n')
    for i, (lbl, val, color) in enumerate(bars):
        bh = max(6, int((val / max_v) * 180))
        x = start_x + i * (bar_w + gap)
        y = base_y - bh
        out.append(f'  <rect x="{x}" y="{y}" width="{bar_w}" height="{bh}" rx="5" fill="{color}" filter="url(#shadow)"/>\n')
        out.append(f'  <text x="{x + bar_w//2}" y="{y - 8}" text-anchor="middle" font-size="12" font-weight="700" fill="#0f172a">{val:.4f}{unit}</text>\n')
        out.append(f'  <text x="{x + bar_w//2}" y="{base_y + 20}" text-anchor="middle" font-size="11" font-weight="600" fill="#334155">{lbl}</text>\n')
    out.append("</svg>")
    (OUT_DIR / filename).write_text("".join(out), encoding="utf-8")


def main() -> None:
    # 1. Fig 3.1: Layered Multi-Column Architecture
    out = [_svg_header("Fig. 3.1: Overall SmartCourtroom Layered Architecture", 860, 460)]
    out.append(_box(280, 48, 300, 40, "React 18 / Vite 5 Frontend & PWA", "CaseWorkspace | ResearchDashboard | Explainability", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(430, 88, 430, 112))
    out.append(_box(280, 112, 300, 40, "FastAPI API & Security Layer", "JWT Auth | Rate Limit | /health | /ready", "#f0f9ff", "#0284c7"))
    out.append(_arrow(430, 152, 430, 178))
    out.append(_zone(30, 178, 800, 190, "CORE AI & LEGAL INTELLIGENCE ENGINE", "#f8fafc", "#94a3b8"))
    out.append(_box(50, 210, 230, 56, "Document Intelligence", "PyMuPDF | OCR | 180w/40o Chunks", "#f0fdfa", "#0f766e"))
    out.append(_box(315, 210, 230, 56, "Hybrid Retrieval & Router", "BM25 + BGE-FAISS + RRF + Reranker", "#fefce8", "#ca8a04"))
    out.append(_box(580, 210, 230, 56, "Corrective RAG (LangGraph)", "Confidence | Rewrite | Refuse", "#fef3c7", "#d97706"))
    out.append(_box(50, 290, 230, 56, "Legal Reliability (Phase 2)", "Claims | Citations 2.0 | Negation", "#f0fdf4", "#16a34a"))
    out.append(_box(315, 290, 230, 56, "Case Intelligence Views", "Evidence Graph | Timeline | Contradictions", "#f0fdf4", "#16a34a"))
    out.append(_box(580, 290, 230, 56, "IPC-BNS & Moot Court", "Temporal Lens | 3-Agent Debate", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(280, 238, 315, 238))
    out.append(_arrow(545, 238, 580, 238))
    out.append(_arrow(430, 266, 430, 290))
    out.append(_box(50, 392, 360, 44, "Supabase (PostgreSQL + RLS + Private Storage)", "Strict User/Case Tenant Isolation", "#eff6ff", "#1d4ed8"))
    out.append(_box(450, 392, 360, 44, "Isolated Research Benchmark (evaluation_data/)", "50 SC Judgments | 250 Queries | Caches", "#f0fdf4", "#16a34a"))
    out.append(_arrow(230, 346, 230, 392))
    out.append(_arrow(630, 346, 630, 392))
    out.append("</svg>")
    (OUT_DIR / "fig_3_1_overall_architecture.svg").write_text("".join(out), encoding="utf-8")

    # 2. Fig 3.4: Side-by-Side Public vs Private Isolation
    out = [_svg_header("Fig. 3.4: Public Benchmark vs Private Case Isolation", 840, 360)]
    out.append(_zone(30, 55, 360, 280, "PRIVATE USER CASE PIPELINE", "#eff6ff", "#1d4ed8"))
    out.append(_box(60, 95, 300, 44, "Private Case PDFs", "Supabase Storage (lexai-private)", "#ffffff", "#1d4ed8"))
    out.append(_box(60, 165, 300, 44, "Row Level Security (RLS)", "Scoped by (user_id, case_id)", "#ffffff", "#0284c7"))
    out.append(_box(60, 235, 300, 44, "Private Case RAG & Cache", "Isolated per Case & Doc Version", "#f0fdf4", "#16a34a"))
    out.append(_arrow(210, 139, 210, 165))
    out.append(_arrow(210, 209, 210, 235))
    out.append('<line x1="420" y1="60" x2="420" y2="335" stroke="#dc2626" stroke-width="2.5" stroke-dasharray="8 5"/>\n')
    out.append('<rect x="355" y="175" width="130" height="28" rx="6" fill="#fef2f2" stroke="#dc2626" stroke-width="1.5"/>\n')
    out.append('<text x="420" y="193" text-anchor="middle" font-size="10.5" font-weight="700" fill="#dc2626">ZERO LEAKAGE</text>\n')
    out.append(_zone(450, 55, 360, 280, "PUBLIC RESEARCH BENCHMARK", "#f0fdf4", "#16a34a"))
    out.append(_box(480, 95, 300, 44, "50 Post-2020 SC Judgments", "AWS Open Data (CC-BY-4.0)", "#ffffff", "#16a34a"))
    out.append(_box(480, 165, 300, 44, "250 Auto + 56 Adversarial Queries", "evaluation_data/benchmark_*.json", "#ffffff", "#0f766e"))
    out.append(_box(480, 235, 300, 44, "Public Embedding & Rerank Cache", "evaluation_data/cache/", "#ffffff", "#0f766e"))
    out.append(_arrow(630, 139, 630, 165))
    out.append(_arrow(630, 209, 630, 235))
    out.append("</svg>")
    (OUT_DIR / "fig_3_4_public_vs_private_isolation.svg").write_text("".join(out), encoding="utf-8")

    # 3. Fig 5.1: Dual-Path Hybrid RAG
    out = [_svg_header("Fig. 5.1: Hybrid RAG Architecture (BM25 + BGE-FAISS + RRF + Reranker)", 840, 430)]
    out.append(_box(300, 48, 240, 40, "User Query", "Normalized & Classified", "#eff6ff", "#1d4ed8"))
    out.append(_poly([(360, 88), (200, 88), (200, 118)]))
    out.append(_poly([(480, 88), (640, 88), (640, 118)]))
    out.append(_box(70, 118, 260, 44, "BM25Okapi (Lexical)", "Exact Sections & Legal Terms", "#f0f9ff", "#0284c7"))
    out.append(_box(510, 118, 260, 44, "BAAI/bge-base-en-v1.5 + FAISS", "768-dim IndexFlatIP Cosine", "#f0fdfa", "#0f766e"))
    out.append(_poly([(200, 162), (200, 195), (320, 195)]))
    out.append(_poly([(640, 162), (640, 195), (520, 195)]))
    out.append(_box(320, 175, 200, 42, "Reciprocal Rank Fusion", "k = 60 Rank Fusion", "#fefce8", "#ca8a04"))
    out.append(_arrow(420, 217, 420, 244))
    out.append(_box(280, 244, 280, 42, "CrossEncoder Reranker", "BAAI/bge-reranker-base (Top-K)", "#fef3c7", "#d97706"))
    out.append(_arrow(420, 286, 420, 314))
    out.append(_box(280, 314, 280, 42, "LLM Generation + Citation Check", "Groq / Gemini -> Provenance", "#f0fdf4", "#16a34a"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_1_hybrid_rag.svg").write_text("".join(out), encoding="utf-8")

    # 4. Fig 5.4: Corrective RAG State Machine with Diamond & Branches
    out = [_svg_header("Fig. 5.4: Corrective RAG (LangGraph State Machine)", 840, 390)]
    out.append(_box(60, 60, 180, 42, "Analyze & Retrieve", "Hybrid BM25 + FAISS", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(240, 81, 310, 81))
    out.append(_diamond(410, 81, 100, 34, "Confidence >= 0.70?"))
    out.append(_arrow(510, 81, 610, 81, "YES"))
    out.append(_box(610, 60, 180, 42, "Generate & Verify", "Grounded Response", "#f0fdf4", "#16a34a"))
    out.append(_arrow(410, 115, 410, 170, "MEDIUM (0.40-0.69)"))
    out.append(_box(300, 170, 220, 42, "Rewrite Query & Retry", "CRAG Query Expansion", "#fefce8", "#ca8a04"))
    out.append(_poly([(300, 191), (150, 191), (150, 102)], "Re-Retrieve"))
    out.append(_arrow(410, 212, 410, 275, "LOW (< 0.40)"))
    out.append(_box(290, 275, 240, 44, "Safe Refusal Mode", "Insufficient Evidence Returned", "#fef2f2", "#dc2626"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_4_corrective_rag_langgraph.svg").write_text("".join(out), encoding="utf-8")

    # 5. Fig 5.7: Hub-and-Spoke Legal Evidence & Claim Graph
    out = [_svg_header("Fig. 5.7: Legal Evidence & Claim Graph", 820, 400)]
    out.append(_box(320, 170, 180, 48, "CASE / ISSUE", "Canonical Root Node", "#eff6ff", "#1d4ed8"))
    nodes = [
        (70, 70, "Party / Witness", "ASSERTED_BY", "#f0f9ff", "#0284c7"),
        (570, 70, "Claim / Counterclaim", "SUPPORTS", "#f0fdf4", "#16a34a"),
        (70, 280, "Evidence (Doc + Page)", "SUPPORTED_BY", "#f0fdf4", "#16a34a"),
        (570, 280, "Contradiction", "CONTRADICTS", "#fef2f2", "#dc2626"),
        (320, 55, "Statute / Precedent", "CITES", "#fefce8", "#ca8a04"),
        (320, 305, "Timeline Event", "DEPENDS_ON", "#f0fdfa", "#0f766e"),
    ]
    for nx, ny, lbl, edge, fill, stroke in nodes:
        out.append(_box(nx, ny, 180, 42, lbl, "", fill, stroke))
        out.append(_arrow(nx + 90, ny + (42 if ny < 170 else 0), 410, 170 if ny < 170 else 218, edge))
    out.append("</svg>")
    (OUT_DIR / "fig_5_7_evidence_graph.svg").write_text("".join(out), encoding="utf-8")

    # 6. Keep remaining figures clean & consistent
    _flow_diagram("fig_3_2_end_to_end_data_flow.svg", "Fig. 3.2: End-to-End Query & Verification Data Flow", [
        ("User Question + Auth", "JWT / Case Ownership Check", "#eff6ff", "#1d4ed8"),
        ("Phase 1 Adaptive Router", "Query Classification + Difficulty (EASY/MEDIUM/HARD)", "#fefce8", "#ca8a04"),
        ("Hybrid Retrieval + Conditional Rerank", "BM25 + BGE-FAISS -> RRF -> CrossEncoder", "#f0fdfa", "#0f766e"),
        ("Adaptive Confidence + CRAG", "Answer / Rewrite & Retry / Refuse", "#fef3c7", "#d97706"),
        ("LLM Grounded Generation", "Groq / Gemini (Untrusted-Data Prompt Isolation)", "#eff6ff", "#1d4ed8"),
        ("Phase 2 Verification & Explainability", "Claims, Citations 2.0, Attribution, Negation, Coverage %", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_3_3_use_case_diagram.svg", "Fig. 3.3: SmartCourtroom Use Case Overview", [
        ("Private Case User", "Upload PDFs, Ask Case Q&A, View Brief & Timeline", "#eff6ff", "#1d4ed8"),
        ("Legal Intelligence Tools", "Evidence Graph, Contradictions, IPC-BNS Lens, Moot Court", "#f0fdfa", "#0f766e"),
        ("Research & Evaluation User", "Run Benchmark, Gold Verification, Export CSV/JSON", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_3_5_document_processing.svg", "Fig. 3.5: Document Ingestion & Processing Pipeline", [
        ("PDF Upload & Validation", "Extension, MIME, Size, Path-Traversal Sanitization", "#eff6ff", "#1d4ed8"),
        ("Text Extraction + OCR Fallback", "PyMuPDF / pdfplumber + Page Preservation", "#f0fdfa", "#0f766e"),
        ("Metadata & Cleaning", "Case Title, Court, Date, Header/Footer Removal", "#f0f9ff", "#0284c7"),
        ("Chunking & Indexing", "180-word chunks (40 overlap) -> BM25 + FAISS + Provenance", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_2_adaptive_router.svg", "Fig. 5.2: Adaptive Query Router", [
        ("Query Input", "Raw User Query", "#eff6ff", "#1d4ed8"),
        ("Classification & Difficulty", "exact_section / terminology / factual / semantic / multi_concept", "#fefce8", "#ca8a04"),
        ("Strategy Selection", "BM25 | Hybrid RRF | Hybrid + Reranker (with Reason)", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_3_conditional_reranking.svg", "Fig. 5.3: Conditional Reranking Policy", [
        ("Initial RRF Candidates", "BM25 + FAISS Top-K + Overlap", "#eff6ff", "#1d4ed8"),
        ("Ambiguity & Agreement Check", "Difficulty, BM25-FAISS Overlap, RRF Margin", "#fefce8", "#ca8a04"),
        ("Decision: Rerank?", "Skip on EASY + High Agreement | Run CrossEncoder otherwise", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_5_claim_verification.svg", "Fig. 5.5: Claim-Level Evidence Verification", [
        ("Generated Answer", "Filter Greetings, Headings & Disclaimers", "#eff6ff", "#1d4ed8"),
        ("Claim Extraction", "Verifiable Legal/Factual Claims", "#f0fdfa", "#0f766e"),
        ("5-State Verification", "SUPPORTED | PARTIAL | UNSUPPORTED | CONTRADICTED | INSUFFICIENT", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_6_citation_verification_v2.svg", "Fig. 5.6: Citation Verification 2.0 Dimensions", [
        ("Cited Claim", "Claim + Supporting Citation Metadata", "#eff6ff", "#1d4ed8"),
        ("Multi-Dimensional Checks", "Existence | Validity | Passage Support | Entailment | Attribution", "#fefce8", "#ca8a04"),
        ("Structured Verdict", "Independent Dimension Rates (No Opaque Single Score)", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_8_contradiction_detection.svg", "Fig. 5.8: Cross-Document Contradiction Detection", [
        ("Multiple Case Documents", "Document A, Document B, Document C", "#eff6ff", "#1d4ed8"),
        ("Fact & Entity Extraction", "Amounts, Dates, Notice Service, Assertions", "#f0fdfa", "#0f766e"),
        ("Conflict Classification", "Preserve Both Accounts + Cite Both Sources", "#fef2f2", "#dc2626"),
    ])
    _flow_diagram("fig_5_9_timeline_intelligence.svg", "Fig. 5.9: Timeline Intelligence Pipeline", [
        ("Case Documents", "Multi-Document Exhibits", "#eff6ff", "#1d4ed8"),
        ("Event & Date Extraction", "Normalized Dates + Entity Linking", "#f0fdfa", "#0f766e"),
        ("Chronological Timeline", "Ordered Events + Date Conflict Flags", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_10_ipc_bns_temporal.svg", "Fig. 5.10: IPC-BNS Temporal Statutory Intelligence", [
        ("Incident / Filing Date", "Pre-July 2024 vs Post-July 2024", "#eff6ff", "#1d4ed8"),
        ("Historical vs Current Mapping", "IPC / CrPC / IEA  <-->  BNS / BNSS / BSA", "#fefce8", "#ca8a04"),
        ("Relationship & Uncertainty", "Equivalent / Modified / Split / Merged (Non-Binding)", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_11_moot_court_agents.svg", "Fig. 5.11: Multi-Agent Moot Court Architecture", [
        ("Dispute + Case Context", "Dual FAISS + Judgment Chunks", "#eff6ff", "#1d4ed8"),
        ("LangGraph Agents", "Petitioner (Groq) | Respondent (Groq) | Presiding Bench (Gemini)", "#f0fdfa", "#0f766e"),
        ("Verdict & 8-Category Scorecard", "Educational & Analytical Simulation", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_12_research_evaluation.svg", "Fig. 5.12: Research Evaluation Framework", [
        ("50 Post-2020 SC Judgments", "1,434 Pages -> 3,807 Chunks (20% Dev / 80% Test)", "#eff6ff", "#1d4ed8"),
        ("Benchmarks", "250 Auto Queries | Gold-150 Workflow | 56 Adversarial Queries", "#f0fdfa", "#0f766e"),
        ("Common Evaluation & Dashboard", "P@K, R@K, MRR, MAP, nDCG@K, Latency -> CSV/JSON/Report", "#f0fdf4", "#16a34a"),
    ])
    _flow_diagram("fig_5_13_cicd_pipeline.svg", "Fig. 5.13: Phase 4 CI/CD & Security Pipeline", [
        ("GitHub Push / PR", "ci.yml + codeql.yml + dependabot.yml", "#eff6ff", "#1d4ed8"),
        ("Automated & AI Regression Tests", "Phases 1-4 Tests + ci_ai_regression.py (25-Query Gate)", "#fefce8", "#ca8a04"),
        ("Docker Build & Deployment", "Backend Dockerfile + Frontend Nginx Dockerfile + /health & /ready", "#f0fdf4", "#16a34a"),
    ])

    _bar_chart("fig_6_1_mrr_comparison.svg", "Fig. 6.1: MRR Comparison (10-Judgment Production BGE + CrossEncoder)", [
        ("BM25", 0.2129, "#0284c7"),
        ("BGE-FAISS", 0.2044, "#0f766e"),
        ("Hybrid RRF", 0.2354, "#ca8a04"),
        ("Hybrid+Rerank", 0.2621, "#16a34a"),
    ])
    _bar_chart("fig_6_2_recall_ndcg_comparison.svg", "Fig. 6.2: Recall@5 Comparison (10-Judgment Production BGE + CrossEncoder)", [
        ("BM25 R@5", 0.2800, "#0284c7"),
        ("FAISS R@5", 0.2800, "#0f766e"),
        ("RRF R@5", 0.3200, "#ca8a04"),
        ("Rerank R@5", 0.4000, "#16a34a"),
    ])
    generate_remaining_custom_diagrams()
    print("Regenerated 20 distinct advanced SVG figures in", OUT_DIR)


def _oval(cx: int, cy: int, rx: int, ry: int, label: str, fill: str = "#eff6ff", stroke: str = "#1d4ed8") -> str:
    return (
        f'  <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.6" filter="url(#shadow)"/>\n'
        f'  <text x="{cx}" y="{cy + 4}" text-anchor="middle" font-size="11" font-weight="600" fill="#0f172a">{label}</text>\n'
    )


def _actor(cx: int, cy: int, label: str) -> str:
    return (
        f'  <circle cx="{cx}" cy="{cy - 22}" r="10" fill="#eff6ff" stroke="#1e3a8a" stroke-width="1.8"/>\n'
        f'  <line x1="{cx}" y1="{cy - 12}" x2="{cx}" y2="{cy + 12}" stroke="#1e3a8a" stroke-width="1.8"/>\n'
        f'  <line x1="{cx - 14}" y1="{cy - 4}" x2="{cx + 14}" y2="{cy - 4}" stroke="#1e3a8a" stroke-width="1.8"/>\n'
        f'  <line x1="{cx}" y1="{cy + 12}" x2="{cx - 11}" y2="{cy + 28}" stroke="#1e3a8a" stroke-width="1.8"/>\n'
        f'  <line x1="{cx}" y1="{cy + 12}" x2="{cx + 11}" y2="{cy + 28}" stroke="#1e3a8a" stroke-width="1.8"/>\n'
        f'  <text x="{cx}" y="{cy + 44}" text-anchor="middle" font-size="11" font-weight="700" fill="#1e3a8a">{label}</text>\n'
    )


def generate_remaining_custom_diagrams() -> None:
    # Fig 3.3: True UML Use Case Diagram
    out = [_svg_header("Fig. 3.3: SmartCourtroom UML Use Case Diagram", 860, 420)]
    out.append(_zone(210, 50, 440, 345, "AI-Powered SmartCourtroom System", "#f8fafc", "#1e3a8a", dashed=False))
    out.append(_actor(95, 145, "Private Case User"))
    out.append(_actor(95, 295, "Legal Researcher"))
    out.append(_actor(765, 220, "Evaluator / Admin"))
    ucs = [
        (430, 100, 145, 24, "Upload Case PDFs (RLS)", "#eff6ff", "#1d4ed8"),
        (430, 158, 145, 24, "Ask Case Q&A + Verify", "#eff6ff", "#1d4ed8"),
        (430, 216, 160, 24, "Evidence Graph & Timeline", "#f0fdfa", "#0f766e"),
        (430, 274, 150, 24, "IPC-BNS Lens & Moot Court", "#f0fdfa", "#0f766e"),
        (430, 332, 160, 24, "Run Benchmark & Gold Review", "#f0fdf4", "#16a34a"),
    ]
    for cx, cy, rx, ry, lbl, fill, stroke in ucs:
        out.append(_oval(cx, cy, rx, ry, lbl, fill, stroke))
    out.append(_arrow(115, 140, 285, 100))
    out.append(_arrow(115, 145, 285, 158))
    out.append(_arrow(115, 155, 270, 216))
    out.append(_arrow(115, 290, 280, 274))
    out.append(_arrow(745, 225, 590, 332))
    out.append("</svg>")
    (OUT_DIR / "fig_3_3_use_case_diagram.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.2: Adaptive Query Router (3-Branch Tree)
    out = [_svg_header("Fig. 5.2: Adaptive Query Router (3-Branch Strategy Selection)", 860, 360)]
    out.append(_box(310, 48, 240, 40, "User Query", "Raw Legal Question", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(430, 88, 430, 118))
    out.append(_box(270, 118, 320, 42, "Query Classifier & Difficulty Estimator", "Category + EASY / MEDIUM / HARD", "#fefce8", "#ca8a04"))
    out.append(_poly([(330, 160), (140, 160), (140, 210)], "EASY / Exact"))
    out.append(_arrow(430, 160, 430, 210, "MEDIUM / Semantic"))
    out.append(_poly([(530, 160), (720, 160), (720, 210)], "HARD / Multi-Concept"))
    out.append(_box(40, 210, 200, 46, "BM25Okapi", "Fast Lexical Match", "#f0f9ff", "#0284c7"))
    out.append(_box(330, 210, 200, 46, "Hybrid RRF", "BM25 + BGE-FAISS", "#f0fdfa", "#0f766e"))
    out.append(_box(620, 210, 200, 46, "Hybrid + Reranker", "CrossEncoder Top-K", "#fef3c7", "#d97706"))
    out.append(_box(280, 292, 300, 40, "Adaptive Confidence (Answer / Rewrite / Refuse)", "Explainable Routing Reason", "#f0fdf4", "#16a34a"))
    out.append(_arrow(140, 256, 350, 292))
    out.append(_arrow(430, 256, 430, 292))
    out.append(_arrow(720, 256, 510, 292))
    out.append("</svg>")
    (OUT_DIR / "fig_5_2_adaptive_router.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.10: IPC-BNS Temporal Fork
    out = [_svg_header("Fig. 5.10: IPC-BNS Temporal Statutory Intelligence", 840, 340)]
    out.append(_box(300, 48, 240, 40, "Incident / Filing Date", "Extracted from Case or Query", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(420, 88, 420, 118))
    out.append(_diamond(420, 152, 110, 34, "Date < July 1, 2024?"))
    out.append(_arrow(310, 152, 210, 152, "YES"))
    out.append(_arrow(530, 152, 630, 152, "NO"))
    out.append(_box(40, 130, 170, 44, "Historical Framework", "IPC / CrPC / IEA", "#fefce8", "#ca8a04"))
    out.append(_box(630, 130, 170, 44, "2024 Framework", "BNS / BNSS / BSA", "#f0fdf4", "#16a34a"))
    out.append(_box(250, 235, 340, 48, "Statutory Mapping & Uncertainty Note", "Equivalent | Modified | Split | Merged (Non-Binding)", "#f0fdfa", "#0f766e"))
    out.append(_arrow(125, 174, 330, 235))
    out.append(_arrow(715, 174, 510, 235))
    out.append("</svg>")
    (OUT_DIR / "fig_5_10_ipc_bns_temporal.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.11: Multi-Agent Moot Court
    out = [_svg_header("Fig. 5.11: Multi-Agent Moot Court Architecture (LangGraph)", 840, 360)]
    out.append(_box(300, 48, 240, 40, "Dispute & Case Context", "Dual FAISS + Judgment Chunks", "#eff6ff", "#1d4ed8"))
    out.append(_poly([(360, 88), (180, 88), (180, 125)]))
    out.append(_poly([(480, 88), (660, 88), (660, 125)]))
    out.append(_box(60, 125, 240, 44, "Petitioner Agent (Groq)", "Arguments + Precedent", "#f0f9ff", "#0284c7"))
    out.append(_box(540, 125, 240, 44, "Respondent Agent (Groq)", "Counter-Arguments + Rebuttal", "#f0fdfa", "#0f766e"))
    out.append(_arrow(180, 169, 340, 210))
    out.append(_arrow(660, 169, 500, 210))
    out.append(_box(290, 210, 260, 44, "Presiding Bench (Gemini)", "Judicial Analysis & Ratio", "#fefce8", "#ca8a04"))
    out.append(_arrow(420, 254, 420, 285))
    out.append(_box(260, 285, 320, 42, "8-Category Educational Scorecard", "Analytical Simulation Output", "#f0fdf4", "#16a34a"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_11_moot_court_agents.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.13: Horizontal CI/CD Pipeline
    out = [_svg_header("Fig. 5.13: Phase 4 CI/CD & Security Pipeline", 880, 280)]
    out.append(_box(30, 110, 130, 50, "GitHub Push/PR", "ci.yml + codeql", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(160, 135, 200, 135))
    out.append(_box(200, 60, 180, 42, "Unit & Regression Tests", "39/39 Phases 1-4", "#f0fdf4", "#16a34a"))
    out.append(_box(200, 114, 180, 42, "AI Regression Gate", "25-Query CI Gold", "#fefce8", "#ca8a04"))
    out.append(_box(200, 168, 180, 42, "Security & Dependabot", "CodeQL + Secret Scan", "#fef2f2", "#dc2626"))
    out.append(_arrow(380, 135, 430, 135))
    out.append(_box(430, 110, 180, 50, "Docker Multi-Stage Build", "FastAPI + Nginx React", "#f0f9ff", "#0284c7"))
    out.append(_arrow(610, 135, 650, 135))
    out.append(_box(650, 110, 190, 50, "Staging / Production", "/health & /ready Probes", "#f0fdf4", "#16a34a"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_13_cicd_pipeline.svg").write_text("".join(out), encoding="utf-8")


# main entry moved to bottom


def generate_chapter5_advanced_diagrams() -> None:
    # Fig 5.3: Conditional Reranking (3 Signal Feeders -> Diamond -> Skip vs CrossEncoder)
    out = [_svg_header("Fig. 5.3: Conditional Reranking Policy", 860, 360)]
    out.append(_box(40, 60, 220, 40, "Query Difficulty", "EASY / MEDIUM / HARD", "#eff6ff", "#1d4ed8"))
    out.append(_box(320, 60, 220, 40, "BM25-FAISS Agreement", "Top-K Overlap & Rank", "#f0fdfa", "#0f766e"))
    out.append(_box(600, 60, 220, 40, "RRF Score Margin", "Top-1 minus Top-2", "#fefce8", "#ca8a04"))
    out.append(_arrow(150, 100, 360, 155))
    out.append(_arrow(430, 100, 430, 145))
    out.append(_arrow(710, 100, 500, 155))
    out.append(_diamond(430, 180, 115, 36, "Reranking Required?"))
    out.append(_arrow(315, 180, 210, 180, "NO (EASY + Agree)"))
    out.append(_arrow(545, 180, 650, 180, "YES (HARD / Ambig.)"))
    out.append(_box(30, 158, 180, 44, "Skip CrossEncoder", "Return RRF Top-K (Fast)", "#f0fdf4", "#16a34a"))
    out.append(_box(650, 158, 180, 44, "CrossEncoder Batch", "Re-score & Return Top-K", "#fef3c7", "#d97706"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_3_conditional_reranking.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.5: Claim-Level Verification (Fan-out to 5 Status Badges)
    out = [_svg_header("Fig. 5.5: Claim-Level Evidence Verification", 880, 340)]
    out.append(_box(320, 48, 240, 40, "Generated Answer", "Filter Greetings & Headings", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(440, 88, 440, 118))
    out.append(_box(290, 118, 300, 40, "Claim Decomposition & Evidence Match", "Passage + Citation + Attribution + Negation", "#f0fdfa", "#0f766e"))
    statuses = [
        (30, "SUPPORTED", "#f0fdf4", "#16a34a"),
        (195, "PARTIAL", "#fefce8", "#ca8a04"),
        (360, "UNSUPPORTED", "#fef3c7", "#d97706"),
        (525, "CONTRADICTED", "#fef2f2", "#dc2626"),
        (690, "INSUFFICIENT", "#f8fafc", "#475569"),
    ]
    for sx, lbl, fill, stroke in statuses:
        out.append(_arrow(440, 158, sx + 75, 220))
        out.append(_box(sx, 220, 150, 42, lbl, "", fill, stroke))
    out.append("</svg>")
    (OUT_DIR / "fig_5_5_claim_verification.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.6: Citation Verification 2.0 (6-Dimension Grid)
    out = [_svg_header("Fig. 5.6: Citation Verification 2.0 (6 Independent Dimensions)", 860, 340)]
    out.append(_box(310, 48, 240, 40, "Cited Claim", "Claim + Source Metadata", "#eff6ff", "#1d4ed8"))
    dims = [
        (40, 125, "1. Source Exists?"), (310, 125, "2. Page/Chunk Valid?"), (580, 125, "3. Passage Relevant?"),
        (40, 195, "4. Passage Entails?"), (310, 195, "5. Citation Coverage"), (580, 195, "6. Attribution Match"),
    ]
    for dx, dy, lbl in dims:
        out.append(_box(dx, dy, 240, 40, lbl, "", "#fefce8", "#ca8a04"))
    out.append(_arrow(430, 88, 430, 125))
    out.append(_box(280, 270, 300, 42, "Multi-Dimensional Verdict", "No Opaque Single Score", "#f0fdf4", "#16a34a"))
    out.append(_arrow(430, 235, 430, 270))
    out.append("</svg>")
    (OUT_DIR / "fig_5_6_citation_verification_v2.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.8: Contradiction Detection (3-Doc Fan-In)
    out = [_svg_header("Fig. 5.8: Cross-Document Contradiction Detection", 860, 350)]
    out.append(_box(40, 55, 220, 40, "Document A", "Exhibit / Statement", "#eff6ff", "#1d4ed8"))
    out.append(_box(320, 55, 220, 40, "Document B", "Affidavit / Notice", "#eff6ff", "#1d4ed8"))
    out.append(_box(600, 55, 220, 40, "Document C", "Court Order", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(150, 95, 360, 145))
    out.append(_arrow(430, 95, 430, 145))
    out.append(_arrow(710, 95, 500, 145))
    out.append(_box(260, 145, 340, 44, "Cross-Document Fact Comparator", "Amounts | Dates | Notice Service", "#fefce8", "#ca8a04"))
    out.append(_arrow(430, 189, 430, 235))
    out.append(_box(230, 235, 400, 48, "Preserve Both Accounts + Cite Both Sources", "Confirmed / Possible / Not Contradiction", "#fef2f2", "#dc2626"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_8_contradiction_detection.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.9: Horizontal Chronological Timeline
    out = [_svg_header("Fig. 5.9: Timeline Intelligence Pipeline", 860, 300)]
    out.append(_box(260, 48, 340, 40, "Multi-Document Event & Date Extraction", "Normalized Dates + Entity Linking", "#eff6ff", "#1d4ed8"))
    out.append(_arrow(430, 88, 430, 130))
    out.append('<line x1="80" y1="165" x2="780" y2="165" stroke="#0f766e" stroke-width="3"/>\n')
    for x, lbl, sub in [(140, "T1: Event 1", "Doc A, p.2"), (430, "T2: Event 2", "Doc B, p.5"), (720, "T3: Conflict Flag", "Doc C, p.9")]:
        out.append(f'  <circle cx="{x}" cy="165" r="9" fill="#0f766e"/>\n')
        out.append(_box(x - 80, 195, 160, 44, lbl, sub, "#f0fdf4" if x < 700 else "#fef2f2", "#16a34a" if x < 700 else "#dc2626"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_9_timeline_intelligence.svg").write_text("".join(out), encoding="utf-8")

    # Fig 5.12: Research Evaluation Framework (3 Benchmarks -> 4 Methods -> Dashboard)
    out = [_svg_header("Fig. 5.12: Research Evaluation Framework", 880, 360)]
    out.append(_box(40, 55, 240, 42, "250 Auto Queries", "50 Post-2020 SC Judgments", "#eff6ff", "#1d4ed8"))
    out.append(_box(320, 55, 240, 42, "Gold-150 Workflow", "Human Verification UI", "#fefce8", "#ca8a04"))
    out.append(_box(600, 55, 240, 42, "56 Adversarial Queries", "Safety & Refusal Stress Test", "#fef2f2", "#dc2626"))
    out.append(_arrow(160, 97, 360, 145))
    out.append(_arrow(440, 97, 440, 145))
    out.append(_arrow(720, 97, 520, 145))
    out.append(_box(220, 145, 440, 44, "Common Evaluation Engine", "BM25 | BGE-FAISS | Hybrid RRF | CrossEncoder", "#f0fdfa", "#0f766e"))
    out.append(_arrow(440, 189, 440, 235))
    out.append(_box(200, 235, 480, 48, "Metrics, Dashboard & CSV/JSON Exports", "P@K, R@K, MRR, MAP, nDCG@K, P95 Latency", "#f0fdf4", "#16a34a"))
    out.append("</svg>")
    (OUT_DIR / "fig_5_12_research_evaluation.svg").write_text("".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
    generate_chapter5_advanced_diagrams()
