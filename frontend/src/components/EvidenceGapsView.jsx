import { useEffect, useMemo, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

const TYPE_LABELS = {
  unsupported_claim: 'UNSUPPORTED CLAIM',
  weakly_supported_claim: 'WEAKLY SUPPORTED CLAIM',
  single_source_dependency: 'SINGLE-SOURCE DEPENDENCY',
  uncorroborated_witness: 'UNCORROBORATED WITNESS',
  missing_referenced_material: 'MISSING REFERENCED MATERIAL',
  timeline_gap: 'TIMELINE GAP',
  evidence_conflict: 'EVIDENCE CONFLICT',
  low_confidence_finding: 'LOW-CONFIDENCE FINDING',
}

export default function EvidenceGapsView({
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
  const [sevFilter, setSevFilter] = useState('ALL')

  useEffect(() => {
    if (!caseId || analyzing) return
    const ctrl = new AbortController()
    setLoading(true)
    setError('')
    apiFetch(`${API_BASE}/cases/${caseId}/evidence-gaps`, { signal: ctrl.signal })
      .then(async (res) => {
        const d = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(d.detail || `Failed to load Evidence Gaps (${res.status})`)
        if (!ctrl.signal.aborted) setData(d)
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setError(err.message || 'Could not load Evidence Gaps.')
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [caseId, analyzing, intelUpdated, intelStatus])

  const gaps = useMemo(() => data?.gaps || [], [data])
  const summary = useMemo(() => data?.summary || { total: 0, high: 0, medium: 0, low: 0 }, [data])
  const filtered = useMemo(() => {
    if (sevFilter === 'ALL') return gaps
    return gaps.filter((g) => g.severity === sevFilter.toLowerCase())
  }, [gaps, sevFilter])

  if (analyzing || loading) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>{analysisProgress?.stage_label || 'Analyzing Evidence Gaps…'}</p>
        <small>Auditing claim support, corroboration, and referenced exhibits from Case Intelligence</small>
      </div>
    )
  }

  const activeError = intelError || error
  if (activeError && gaps.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚠️</span>
        <h3>Evidence Gap Analysis Failed</h3>
        <p>{activeError}</p>
        {onAnalyze && (
          <button type="button" className="btn-primary" onClick={onAnalyze} style={{ marginTop: '12px' }}>
            ↻ Retry Analysis
          </button>
        )}
      </div>
    )
  }

  if (gaps.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">✓</span>
        <h3>{intelStatus === 'missing' ? 'Analyze Case First' : 'No Evidentiary Gaps Identified'}</h3>
        <p>
          {intelStatus === 'missing'
            ? 'Run Case Intelligence to audit supporting evidence, corroboration, and referenced material.'
            : 'All extracted claims and milestones have identified source support in the uploaded documents.'}
        </p>
        {intelStatus === 'missing' && onAnalyze && (
          <button type="button" className="btn-primary" onClick={onAnalyze} style={{ marginTop: '12px' }}>
            ✦ Analyze Case
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="contradictions-container">
      {(intelStatus === 'stale' || data?.stale) && (
        <div className="date-conflict-alert" style={{ marginBottom: '12px' }}>
          <span className="alert-icon">↻</span>
          <div className="alert-content" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%', gap: '12px' }}>
            <div>
              <strong>Documents changed since this audit was generated</strong>
              <p>Showing cached Evidence Gaps until Case Intelligence is updated.</p>
            </div>
            {onAnalyze && (
              <button type="button" className="btn-primary" onClick={onAnalyze}>
                Update Case Analysis
              </button>
            )}
          </div>
        </div>
      )}

      <div className="contradiction-summary-strip">
        <div className="summary-stat confirmed">
          <span className="stat-num">{summary.high}</span>
          <span className="stat-label">High Severity</span>
        </div>
        <div className="summary-stat possible">
          <span className="stat-num">{summary.medium}</span>
          <span className="stat-label">Medium Severity</span>
        </div>
        <div className="summary-stat">
          <span className="stat-num">{summary.low}</span>
          <span className="stat-label">Low Severity</span>
        </div>
      </div>

      <div className="contradiction-toolbar" style={{ marginBottom: '14px' }}>
        <div className="filter-chips">
          {['ALL', 'HIGH', 'MEDIUM', 'LOW'].map((s) => (
            <button
              key={s}
              type="button"
              className={`filter-chip ${sevFilter === s ? 'active' : ''}`}
              onClick={() => setSevFilter(s)}
            >
              {s === 'ALL' ? `All (${summary.total})` : s}
            </button>
          ))}
        </div>
      </div>

      <div className="contradictions-list">
        {filtered.map((g) => {
          const firstProv = g.provenance?.[0] || g.supporting_sources?.[0] || g.conflicting_sources?.[0]
          return (
            <article key={g.gap_id} className={`contradiction-card ${g.severity === 'high' ? 'confirmed' : 'possible'}`}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', marginBottom: '8px' }}>
                <span className={`severity-badge ${g.severity}`}>
                  {g.severity.toUpperCase()} — {TYPE_LABELS[g.type] || g.type.toUpperCase()}
                </span>
                <span style={{ fontSize: '12px', color: 'var(--muted)' }}>
                  Confidence: {Math.round((g.confidence || 0.8) * 100)}%
                </span>
              </div>
              <h4 style={{ margin: '0 0 6px', fontSize: '15px', color: 'var(--ink)' }}>{g.title}</h4>
              <p style={{ margin: '0 0 10px', fontSize: '13px', color: 'var(--muted)', lineHeight: 1.5 }}>{g.explanation}</p>
              {g.missing_reference && (
                <p style={{ margin: '0 0 10px', fontSize: '12.5px', color: '#f59e0b' }}>
                  Referenced item: <b>{g.missing_reference}</b>
                </p>
              )}
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                {firstProv && onViewSource && (
                  <button
                    type="button"
                    className="btn-quiet small"
                    onClick={() =>
                      onViewSource({
                        ...firstProv,
                        linked_finding: `${TYPE_LABELS[g.type] || g.type}: ${g.title}`,
                        sources: [...(g.provenance || []), ...(g.supporting_sources || []), ...(g.conflicting_sources || [])],
                      })
                    }
                  >
                    🔍 View Sources ({firstProv.document_name || 'Record'}{firstProv.page_number ? ` · p.${firstProv.page_number}` : ''})
                  </button>
                )}
                {g.claim_id && onJumpToTab && (
                  <button type="button" className="btn-quiet small" onClick={() => onJumpToTab('evidence_matrix')}>
                    ⊞ View in Matrix
                  </button>
                )}
              </div>
            </article>
          )
        })}
      </div>
    </div>
  )
}
