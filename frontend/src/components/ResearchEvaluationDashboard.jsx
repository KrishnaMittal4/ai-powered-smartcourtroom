import { useCallback, useEffect, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'leaderboard', label: 'Retrieval Leaderboard' },
  { id: 'categories', label: 'Query Type Performance' },
  { id: 'rag', label: 'RAG & Citation Quality' },
  { id: 'scalability', label: 'Scalability' },
  { id: 'failures', label: 'Failure Explorer' },
  { id: 'verify', label: 'Human Verification' },
  { id: 'exports', label: 'Raw Exports' },
]

const METHODS = ['bm25', 'faiss', 'hybrid_rrf', 'hybrid_reranked']

function SvgBarChart({ data, valueKey = 'mrr', labelKey = 'method', title }) {
  if (!data || data.length === 0) return null
  const maxVal = Math.max(...data.map((d) => Number(d[valueKey] || 0)), 0.01)
  const w = 520
  const h = 190
  const barW = Math.floor((w - 80) / data.length) - 14

  return (
    <div style={{ background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 10, padding: 14 }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 8, color: '#e2e8f0' }}>{title}</div>
      <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', maxWidth: w, height: 'auto' }}>
        {data.map((d, i) => {
          const val = Number(d[valueKey] || 0)
          const barH = Math.max(4, Math.round((val / maxVal) * 120))
          const x = 45 + i * (barW + 14)
          const y = 145 - barH
          return (
            <g key={d[labelKey]}>
              <rect x={x} y={y} width={barW} height={barH} rx={4} fill="#38bdf8" opacity={0.88} />
              <text x={x + barW / 2} y={y - 5} textAnchor="middle" fontSize="11" fill="#f8fafc">
                {val.toFixed(3)}
              </text>
              <text x={x + barW / 2} y={165} textAnchor="middle" fontSize="11" fill="#94a3b8">
                {String(d[labelKey]).replace('hybrid_', 'hyb_')}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

export default function ResearchEvaluationDashboard({ apiBase, onBack }) {
  const [tab, setTab] = useState('overview')
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
  const [summary, setSummary] = useState(null)
  const [verStats, setVerStats] = useState(null)
  const [queries, setQueries] = useState([])

  const loadSummary = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await apiFetch(`${apiBase}/api/eval/summary`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setSummary(data.has_results ? data.summary : null)
      setVerStats(data.verification_stats || null)
    } catch (e) {
      setError(e.message || 'Failed to load evaluation summary')
    } finally {
      setLoading(false)
    }
  }, [apiBase])

  const loadQueries = useCallback(async () => {
    try {
      const res = await apiFetch(`${apiBase}/api/eval/queries?limit=100`)
      if (res.ok) {
        const data = await res.json()
        setQueries(data.queries || [])
        setVerStats(data.stats || null)
      }
    } catch {
      /* ignore */
    }
  }, [apiBase])

  useEffect(() => {
    loadSummary()
    loadQueries()
  }, [loadSummary, loadQueries])

  const handleRunEval = async () => {
    setRunning(true)
    setError('')
    try {
      const res = await apiFetch(`${apiBase}/api/eval/run`, { method: 'POST' })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || `HTTP ${res.status}`)
      }
      const data = await res.json()
      setSummary(data.summary || null)
      await loadQueries()
    } catch (e) {
      setError(e.message || 'Evaluation run failed')
    } finally {
      setRunning(false)
    }
  }

  const handleVerify = async (queryId, action) => {
    try {
      const res = await apiFetch(`${apiBase}/api/eval/queries/${queryId}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      })
      if (res.ok) {
        await loadQueries()
      }
    } catch {
      /* ignore */
    }
  }

  const retrieval = summary?.retrieval || {}
  const chartData = METHODS.filter((m) => retrieval[m]).map((m) => ({
    method: m,
    mrr: retrieval[m].mrr || 0,
    ndcg10: retrieval[m]['ndcg@10'] || 0,
    latency: retrieval[m].avg_latency_ms || 0,
  }))

  return (
    <div style={{ padding: '20px 24px', maxWidth: 1200, margin: '0 auto', color: '#e2e8f0' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <div>
          <div style={{ fontSize: 11, letterSpacing: 1.2, color: '#38bdf8', fontWeight: 700 }}>
            PUBLIC RESEARCH BENCHMARK (ISOLATED FROM PRIVATE DOCUMENTS)
          </div>
          <h2 style={{ margin: '4px 0', fontSize: 22 }}>SmartCourtroom Research &amp; Evaluation</h2>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {onBack && (
            <button type="button" className="btn-secondary" onClick={onBack}>
              Back
            </button>
          )}
          <button type="button" className="btn-primary" onClick={handleRunEval} disabled={running}>
            {running ? 'Running Benchmark...' : 'Run Evaluation'}
          </button>
        </div>
      </div>

      {error && (
        <div style={{ background: 'rgba(239,68,68,0.15)', border: '1px solid rgba(239,68,68,0.4)', padding: 10, borderRadius: 8, marginBottom: 14 }}>
          {error}
        </div>
      )}

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 18, borderBottom: '1px solid rgba(255,255,255,0.1)', paddingBottom: 10 }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            style={{
              padding: '6px 12px',
              borderRadius: 6,
              border: 'none',
              cursor: 'pointer',
              fontSize: 13,
              background: tab === t.id ? '#0284c7' : 'rgba(255,255,255,0.06)',
              color: tab === t.id ? '#fff' : '#cbd5e1',
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div style={{ padding: 24, color: '#94a3b8' }}>Loading evaluation results...</div>
      ) : !summary && tab !== 'verify' ? (
        <div style={{ padding: 24, background: 'rgba(255,255,255,0.03)', borderRadius: 10 }}>
          No evaluation results generated yet. Click <strong>Run Evaluation</strong> to execute the benchmark on the current corpus.
        </div>
      ) : (
        <>
          {tab === 'overview' && summary && (
            <div style={{ display: 'grid', gap: 16 }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12 }}>
                <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>Corpus Documents</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.corpus_stats?.total_documents ?? 0}</div>
                </div>
                <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>Test Queries</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.num_test_queries ?? 0}</div>
                </div>
                <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>Composite Score</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{(summary.composite_score?.overall_score ?? 0).toFixed(3)}</div>
                </div>
                <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>Best Dev Alpha</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{summary.alpha_sweep?.best_alpha ?? 0.5}</div>
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: 14 }}>
                <SvgBarChart data={chartData} valueKey="mrr" title="MRR by Retrieval Method" />
                <SvgBarChart data={chartData} valueKey="ndcg10" title="nDCG@10 by Retrieval Method" />
              </div>
            </div>
          )}

          {tab === 'leaderboard' && summary && (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.15)', textAlign: 'left' }}>
                    <th style={{ padding: 8 }}>Method</th>
                    <th style={{ padding: 8 }}>P@1</th>
                    <th style={{ padding: 8 }}>P@5</th>
                    <th style={{ padding: 8 }}>Recall@5</th>
                    <th style={{ padding: 8 }}>Recall@10</th>
                    <th style={{ padding: 8 }}>MRR</th>
                    <th style={{ padding: 8 }}>MAP</th>
                    <th style={{ padding: 8 }}>nDCG@10</th>
                    <th style={{ padding: 8 }}>Avg (ms)</th>
                    <th style={{ padding: 8 }}>P95 (ms)</th>
                  </tr>
                </thead>
                <tbody>
                  {METHODS.filter((m) => retrieval[m]).map((m) => {
                    const r = retrieval[m]
                    return (
                      <tr key={m} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                        <td style={{ padding: 8, fontWeight: 600 }}>{m}</td>
                        <td style={{ padding: 8 }}>{r['precision@1']?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r['precision@5']?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r['recall@5']?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r['recall@10']?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r.mrr?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r.map?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r['ndcg@10']?.toFixed(4)}</td>
                        <td style={{ padding: 8 }}>{r.avg_latency_ms?.toFixed(2)}</td>
                        <td style={{ padding: 8 }}>{r.p95_latency_ms?.toFixed(2)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}

          {tab === 'categories' && summary && (
            <div style={{ display: 'grid', gap: 14 }}>
              {METHODS.filter((m) => retrieval[m]?.by_category).map((m) => (
                <div key={m} style={{ background: 'rgba(255,255,255,0.03)', padding: 14, borderRadius: 10 }}>
                  <h4 style={{ margin: '0 0 10px 0' }}>{m}</h4>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8, fontSize: 13 }}>
                    {Object.entries(retrieval[m].by_category).map(([cat, stats]) => (
                      <div key={cat} style={{ background: 'rgba(255,255,255,0.04)', padding: 10, borderRadius: 6 }}>
                        <div style={{ fontWeight: 600, color: '#38bdf8' }}>{cat}</div>
                        <div>MRR: {stats.mrr?.toFixed(4)}</div>
                        <div>nDCG@10: {stats['ndcg@10']?.toFixed(4)}</div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === 'rag' && summary && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 12 }}>
              <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>Mode</div>
                <div style={{ fontSize: 18, fontWeight: 700 }}>{summary.rag_summary?.mode}</div>
              </div>
              <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>Avg Faithfulness</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>{(summary.rag_summary?.avg_faithfulness ?? 0).toFixed(4)}</div>
              </div>
              <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>Avg Citation Validity</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>{(summary.rag_summary?.avg_citation_validity ?? 0).toFixed(4)}</div>
              </div>
              <div style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                <div style={{ fontSize: 12, color: '#94a3b8' }}>Avg Hallucination Rate</div>
                <div style={{ fontSize: 22, fontWeight: 700 }}>{(summary.rag_summary?.avg_hallucination_rate ?? 0).toFixed(4)}</div>
              </div>
            </div>
          )}

          {tab === 'scalability' && summary && (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.15)', textAlign: 'left' }}>
                    <th style={{ padding: 8 }}>Corpus Docs</th>
                    <th style={{ padding: 8 }}>Chunks</th>
                    <th style={{ padding: 8 }}>Index Build (ms)</th>
                    <th style={{ padding: 8 }}>BM25 Avg (ms)</th>
                    <th style={{ padding: 8 }}>Hybrid RRF Avg (ms)</th>
                    <th style={{ padding: 8 }}>Hybrid RRF MRR</th>
                  </tr>
                </thead>
                <tbody>
                  {(summary.scalability || []).map((row) => (
                    <tr key={row.corpus_docs} style={{ borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                      <td style={{ padding: 8 }}>{row.corpus_docs}</td>
                      <td style={{ padding: 8 }}>{row.num_chunks}</td>
                      <td style={{ padding: 8 }}>{row.index_build_ms}</td>
                      <td style={{ padding: 8 }}>{row.bm25_avg_latency_ms}</td>
                      <td style={{ padding: 8 }}>{row.hybrid_rrf_avg_latency_ms}</td>
                      <td style={{ padding: 8 }}>{row.hybrid_rrf_mrr}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {tab === 'failures' && summary && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
              {Object.entries(summary.failure_analysis?.counts || {}).map(([k, count]) => (
                <div key={k} style={{ background: 'rgba(255,255,255,0.04)', padding: 14, borderRadius: 10 }}>
                  <div style={{ fontSize: 12, color: '#94a3b8' }}>{k}</div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>{count}</div>
                </div>
              ))}
            </div>
          )}

          {tab === 'verify' && (
            <div>
              {verStats && (
                <div style={{ marginBottom: 12, fontSize: 13, color: '#94a3b8' }}>
                  Total: {verStats.total} | Approved: {verStats.approved} | Edited: {verStats.edited} | Rejected: {verStats.rejected} | Pending: {verStats.pending}
                </div>
              )}
              <div style={{ display: 'grid', gap: 10 }}>
                {queries.slice(0, 30).map((q) => (
                  <div key={q.query_id} style={{ background: 'rgba(255,255,255,0.03)', padding: 12, borderRadius: 8, display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center' }}>
                    <div>
                      <div style={{ fontSize: 11, color: '#38bdf8' }}>{q.query_type} • {q.split} • {q.verification_status}</div>
                      <div style={{ fontSize: 14, marginTop: 2 }}>{q.query}</div>
                    </div>
                    <div style={{ display: 'flex', gap: 6, flexShrink: 0 }}>
                      <button type="button" className="btn-secondary" onClick={() => handleVerify(q.query_id, 'approve')}>Approve</button>
                      <button type="button" className="btn-secondary" onClick={() => handleVerify(q.query_id, 'reject')}>Reject</button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 'exports' && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 10 }}>
              {[
                'retrieval_results.csv',
                'query_level_results.csv',
                'rag_results.csv',
                'citation_results.csv',
                'scalability_results.csv',
                'failure_analysis.json',
                'experiment_config.json',
                'evaluation_summary.json',
                'SMARTCOURTROOM_EVALUATION_REPORT.md',
              ].map((fname) => (
                <a
                  key={fname}
                  href={`${apiBase}/api/eval/export/${fname}`}
                  target="_blank"
                  rel="noreferrer"
                  style={{
                    display: 'block',
                    padding: 12,
                    background: 'rgba(255,255,255,0.04)',
                    borderRadius: 8,
                    color: '#38bdf8',
                    textDecoration: 'none',
                    fontSize: 13,
                  }}
                >
                  Download {fname}
                </a>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
