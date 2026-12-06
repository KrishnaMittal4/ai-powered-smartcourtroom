import { useEffect, useMemo, useState } from 'react'
import { apiFetch } from '../lib/auth.js'
import ReviewMatrixTable from './ReviewMatrixTable.jsx'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

const QUICK_FILTERS = [
  ['ALL', 'All'],
  ['CONTRADICTED', 'Contradicted'],
  ['UNSUPPORTED', 'Unsupported'],
  ['GAPS', 'Evidence Gaps'],
  ['HIGH_CONF', 'High Confidence'],
  ['LOW_CONF', 'Low Confidence'],
  ['SINGLE_SOURCE', 'Single Source'],
]

export default function EvidenceMatrixView({
  caseId,
  intelStatus = 'ready',
  intelUpdated = null,
  intelError = '',
  analyzing = false,
  analysisProgress = null,
  onAnalyze,
  onViewSource,
  onJumpToTab,
}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [quickFilter, setQuickFilter] = useState('ALL')
  const [sortBy, setSortBy] = useState('default')
  const [selectedRow, setSelectedRow] = useState(null)
  const [matrixMode, setMatrixMode] = useState('documents')

  useEffect(() => {
    if (!caseId || analyzing) return
    const ctrl = new AbortController()
    setLoading(true)
    setError('')
    apiFetch(`${API_BASE}/cases/${caseId}/evidence-matrix`, { signal: ctrl.signal })
      .then(async (res) => {
        const d = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(d.detail || `Failed to load Evidence Matrix (${res.status})`)
        if (!ctrl.signal.aborted) setData(d)
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setError(err.message || 'Could not load Evidence Matrix.')
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [caseId, analyzing, intelUpdated, intelStatus])

  const rows = useMemo(() => data?.rows || [], [data])

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    let list = rows.filter((r) => {
      if (q) {
        const blob = `${r.claim} ${(r.sources || []).map((s) => s.document_name).join(' ')} ${(r.supporting_evidence || []).map((e) => e.label).join(' ')}`.toLowerCase()
        if (!blob.includes(q)) return false
      }
      if (quickFilter === 'CONTRADICTED') return (r.contradictions || []).length > 0
      if (quickFilter === 'UNSUPPORTED') return (r.supporting_evidence || []).length === 0
      if (quickFilter === 'GAPS') return (r.evidence_gaps || []).length > 0 || r.gap_status === 'high'
      if (quickFilter === 'HIGH_CONF') return r.confidence === 'high'
      if (quickFilter === 'LOW_CONF') return r.confidence === 'low'
      if (quickFilter === 'SINGLE_SOURCE') return r.source_count <= 1
      return true
    })

    if (sortBy === 'confidence') {
      const rank = { high: 0, medium: 1, low: 2 }
      list = [...list].sort((a, b) => (rank[a.confidence] ?? 9) - (rank[b.confidence] ?? 9))
    } else if (sortBy === 'gap') {
      const rank = { high: 0, medium: 1, low: 2, none: 3 }
      list = [...list].sort((a, b) => (rank[a.gap_status] ?? 9) - (rank[b.gap_status] ?? 9))
    } else if (sortBy === 'sources') {
      list = [...list].sort((a, b) => (b.source_count || 0) - (a.source_count || 0))
    }
    return list
  }, [rows, search, quickFilter, sortBy])

  if (analyzing || loading) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>{analysisProgress?.stage_label || 'Building Evidence Matrix…'}</p>
        <small>Synchronizing claims, supporting exhibits, witnesses, and gap status</small>
      </div>
    )
  }

  const activeError = intelError || error
  if (activeError && rows.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚠️</span>
        <h3>Evidence Matrix Unavailable</h3>
        <p>{activeError}</p>
        {onAnalyze && (
          <button type="button" className="btn-primary" onClick={onAnalyze} style={{ marginTop: '12px' }}>
            ↻ Retry Analysis
          </button>
        )}
      </div>
    )
  }

  if (matrixMode === 'documents') {
    return (
      <div className="contradictions-container">
        <div style={{ display: 'flex', gap: '8px', marginBottom: '14px', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn-primary"
            onClick={() => setMatrixMode('documents')}
          >
            ⊞ Document Review Matrix
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setMatrixMode('claims')}
          >
            ⚖ Claim & Proof Matrix
          </button>
        </div>
        <ReviewMatrixTable
          caseId={caseId}
          intelUpdated={intelUpdated}
          onViewSource={onViewSource}
        />
      </div>
    )
  }

  if (rows.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⊞</span>
        <h3>No Evidence Matrix Rows Yet</h3>
        <p>Run Case Intelligence to map claims and legal issues against supporting and opposing evidence.</p>
        {onAnalyze && (
          <button type="button" className="btn-primary" onClick={onAnalyze} style={{ marginTop: '12px' }}>
            {intelStatus === 'missing' ? '✦ Analyze Case' : '↻ Retry Analysis'}
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="contradictions-container">
      <div style={{ display: 'flex', gap: '8px', marginBottom: '14px', flexWrap: 'wrap' }}>
        <button
          type="button"
          className="btn-secondary"
          onClick={() => setMatrixMode('documents')}
        >
          ⊞ Document Review Matrix
        </button>
        <button
          type="button"
          className="btn-primary"
          onClick={() => setMatrixMode('claims')}
        >
          ⚖ Claim & Proof Matrix
        </button>
      </div>
      {(intelStatus === 'stale' || data?.stale) && (
        <div className="date-conflict-alert" style={{ marginBottom: '12px' }}>
          <span className="alert-icon">↻</span>
          <div className="alert-content" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%', gap: '12px' }}>
            <div>
              <strong>Documents changed since this matrix was built</strong>
              <p>Showing cached Evidence Matrix until you update Case Intelligence.</p>
            </div>
            {onAnalyze && (
              <button type="button" className="btn-primary" onClick={onAnalyze}>
                Update Case Analysis
              </button>
            )}
          </div>
        </div>
      )}

      <div className="contradiction-toolbar" style={{ flexWrap: 'wrap', gap: '10px', marginBottom: '14px' }}>
        <input
          type="search"
          placeholder="Search claims, witnesses, documents…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{
            padding: '7px 12px',
            borderRadius: '8px',
            border: '1px solid var(--rule)',
            background: 'var(--surface)',
            color: 'var(--ink)',
            minWidth: '220px',
            flex: '1',
          }}
        />
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
          style={{
            padding: '7px 10px',
            borderRadius: '8px',
            border: '1px solid var(--rule)',
            background: 'var(--surface)',
            color: 'var(--ink)',
          }}
        >
          <option value="default">Sort: Default</option>
          <option value="gap">Sort: Gap Severity</option>
          <option value="confidence">Sort: Confidence</option>
          <option value="sources">Sort: Source Count</option>
        </select>
      </div>

      <div className="filter-chips" style={{ marginBottom: '14px', flexWrap: 'wrap' }}>
        {QUICK_FILTERS.map(([id, lbl]) => (
          <button
            key={id}
            type="button"
            className={`filter-chip ${quickFilter === id ? 'active' : ''}`}
            onClick={() => setQuickFilter(id)}
          >
            {lbl}
          </button>
        ))}
      </div>

      <div style={{ overflowX: 'auto', border: '1px solid var(--rule)', borderRadius: '10px', background: 'var(--surface)' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--rule)', textAlign: 'left', background: 'var(--surface-2)' }}>
              <th style={{ padding: '10px 12px' }}>Claim / Legal Issue</th>
              <th style={{ padding: '10px 12px' }}>Supporting</th>
              <th style={{ padding: '10px 12px' }}>Opposing / Conflicts</th>
              <th style={{ padding: '10px 12px' }}>Sources</th>
              <th style={{ padding: '10px 12px' }}>Confidence</th>
              <th style={{ padding: '10px 12px' }}>Gap Status</th>
            </tr>
          </thead>
          <tbody>
            {filteredRows.map((r) => (
              <tr
                key={r.claim_id}
                onClick={() => setSelectedRow(selectedRow?.claim_id === r.claim_id ? null : r)}
                style={{
                  borderBottom: '1px solid var(--rule)',
                  cursor: 'pointer',
                  background: selectedRow?.claim_id === r.claim_id ? 'rgba(197, 160, 89, 0.08)' : 'transparent',
                }}
              >
                <td style={{ padding: '10px 12px', fontWeight: 600, color: 'var(--ink)' }}>{r.claim}</td>
                <td style={{ padding: '10px 12px' }}>{r.supporting_evidence?.length ? r.supporting_evidence.map((e) => e.label).join(', ') : '— None identified'}</td>
                <td style={{ padding: '10px 12px' }}>
                  {r.contradictions?.length
                    ? `${r.contradictions.length} conflict(s)`
                    : r.opposing_evidence?.length
                    ? r.opposing_evidence.map((e) => e.label).join(', ')
                    : '—'}
                </td>
                <td style={{ padding: '10px 12px' }}>
                  {(r.sources || []).slice(0, 2).map((s, i) => (
                    <div key={i} style={{ fontSize: '12px' }}>
                      {s.document_name}{s.page_number ? ` p.${s.page_number}` : ''}
                    </div>
                  ))}
                </td>
                <td style={{ padding: '10px 12px', textTransform: 'uppercase', fontWeight: 600, fontSize: '11px' }}>{r.confidence}</td>
                <td style={{ padding: '10px 12px' }}>
                  <span className={`severity-badge ${r.gap_status === 'none' ? 'low' : r.gap_status}`}>
                    {r.gap_status === 'none' ? 'COVERED' : r.gap_status.toUpperCase()}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selectedRow && (
        <div className="drawer-reason-card" style={{ marginTop: '14px', padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
            <strong style={{ fontSize: '14px' }}>Matrix Detail: {selectedRow.claim}</strong>
            <div style={{ display: 'flex', gap: '8px' }}>
              {selectedRow.sources?.[0] && onViewSource && (
                <button
                  type="button"
                  className="btn-quiet small"
                  onClick={() =>
                    onViewSource({
                      ...selectedRow.sources[0],
                      linked_finding: selectedRow.claim,
                      sources: selectedRow.sources,
                    })
                  }
                >
                  🔍 View Sources
                </button>
              )}
              {onJumpToTab && (
                <button type="button" className="btn-quiet small" onClick={() => onJumpToTab('evidence_graph')}>
                  🕸️ View in Graph
                </button>
              )}
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px', fontSize: '12.5px' }}>
            <div>
              <b>Supporting Evidence ({selectedRow.supporting_evidence?.length || 0})</b>
              <ul style={{ margin: '4px 0', paddingLeft: '16px' }}>
                {(selectedRow.supporting_evidence || []).map((e, i) => <li key={i}>{e.label}</li>)}
                {!selectedRow.supporting_evidence?.length && <li>None identified</li>}
              </ul>
            </div>
            <div>
              <b>Witnesses ({selectedRow.witnesses?.length || 0})</b>
              <ul style={{ margin: '4px 0', paddingLeft: '16px' }}>
                {(selectedRow.witnesses || []).map((w, i) => <li key={i}>{w.label}</li>)}
                {!selectedRow.witnesses?.length && <li>None identified</li>}
              </ul>
            </div>
            <div>
              <b>Related Timeline Events ({selectedRow.related_timeline_events?.length || 0})</b>
              <ul style={{ margin: '4px 0', paddingLeft: '16px' }}>
                {(selectedRow.related_timeline_events || []).map((t, i) => <li key={i}>{t.date || 'Undated'}: {t.title || t.description}</li>)}
                {!selectedRow.related_timeline_events?.length && <li>None linked</li>}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
