import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

export default function IntelligenceChangesView({
  caseId,
  intelUpdated = null,
  analyzing = false,
  onViewSource,
}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!caseId || analyzing) return
    const ctrl = new AbortController()
    setLoading(true)
    setError('')
    apiFetch(`${API_BASE}/cases/${caseId}/intelligence/versions`, { signal: ctrl.signal })
      .then(async (res) => {
        const d = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(d.detail || `Failed to load version history (${res.status})`)
        if (!ctrl.signal.aborted) setData(d)
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setError(err.message || 'Could not load Intelligence Changes.')
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [caseId, analyzing, intelUpdated])

  const versions = data?.versions || []
  const latestDiff = data?.latest_diff

  if (loading) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>Loading Case Intelligence Version History…</p>
      </div>
    )
  }

  if (error && versions.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚠️</span>
        <h3>Version History Unavailable</h3>
        <p>{error}</p>
      </div>
    )
  }

  if (versions.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⟳</span>
        <h3>No Version History Yet</h3>
        <p>Run Case Intelligence to record V1. Adding more documents later will show a structural Before ↔ After diff here.</p>
      </div>
    )
  }

  const sc = latestDiff?.summary_counts || {}
  const details = latestDiff?.details || {}

  return (
    <div className="contradictions-container">
      <div className="drawer-reason-card" style={{ marginBottom: '14px' }}>
        <strong>Latest Snapshot: Version {versions[0]?.version_num}</strong>
        <p>
          {latestDiff?.has_previous
            ? `Compared against Version ${versions[1]?.version_num || versions[0].version_num - 1} using stable content fingerprints.`
            : 'Initial baseline Case Intelligence version recorded.'}
        </p>
      </div>

      <div className="contradiction-summary-strip" style={{ marginBottom: '16px' }}>
        <div className="summary-stat">
          <span className="stat-num">+{sc.new_evidence || 0}</span>
          <span className="stat-label">New Evidence</span>
        </div>
        <div className="summary-stat">
          <span className="stat-num">+{sc.new_timeline_events || 0}</span>
          <span className="stat-label">New Events</span>
        </div>
        <div className="summary-stat confirmed">
          <span className="stat-num">+{sc.new_contradictions || 0}</span>
          <span className="stat-label">New Contradictions</span>
        </div>
        <div className="summary-stat">
          <span className="stat-num">↑{sc.strengthened_claims || 0}</span>
          <span className="stat-label">Strengthened Claims</span>
        </div>
        <div className="summary-stat">
          <span className="stat-num">✓{sc.resolved_gaps || 0}</span>
          <span className="stat-label">Gaps Resolved</span>
        </div>
      </div>

      {details.strengthened_claims?.length > 0 && (
        <div style={{ marginBottom: '16px' }}>
          <h4 style={{ margin: '0 0 8px' }}>Strengthened Claims (Before ↔ After)</h4>
          {details.strengthened_claims.map((item, idx) => (
            <div key={idx} className="contradiction-card" style={{ marginBottom: '8px' }}>
              <strong>{item.after.claim}</strong>
              <p style={{ margin: '6px 0 0', fontSize: '12.5px', color: 'var(--muted)' }}>
                <b>Before:</b> {item.before.support_count} source(s), Gap: {item.before.gap_severity} →{' '}
                <b>After:</b> {item.after.support_count} source(s), Gap: {item.after.gap_severity}
              </p>
              <small style={{ color: '#22c55e' }}>{item.reason}</small>
            </div>
          ))}
        </div>
      )}

      {details.new_contradictions?.length > 0 && (
        <div style={{ marginBottom: '16px' }}>
          <h4 style={{ margin: '0 0 8px' }}>New Contradictions Detected</h4>
          {details.new_contradictions.map((c, idx) => (
            <div key={idx} className="contradiction-card confirmed" style={{ marginBottom: '8px' }}>
              <strong>{c.issue}</strong>
              <p style={{ margin: '4px 0', fontSize: '12.5px' }}>
                <b>{c.source_a || 'Source A'}{c.page_a ? ` p.${c.page_a}` : ''}:</b> “{c.statement_a}”
              </p>
              <p style={{ margin: '4px 0', fontSize: '12.5px' }}>
                <b>{c.source_b || 'Source B'}{c.page_b ? ` p.${c.page_b}` : ''}:</b> “{c.statement_b}”
              </p>
              {c.source_b && onViewSource && (
                <button
                  type="button"
                  className="btn-quiet small"
                  onClick={() =>
                    onViewSource({
                      document_name: c.source_b,
                      page_number: c.page_b,
                      passage: c.statement_b,
                      linked_finding: c.issue,
                    })
                  }
                >
                  🔍 Compare Sources
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      <h4 style={{ margin: '12px 0 8px' }}>Recorded Versions ({versions.length})</h4>
      <div className="contradictions-list">
        {versions.map((v) => (
          <div key={v.version_num} className="contradiction-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px' }}>
              <strong>Version {v.version_num}</strong>
              <span style={{ color: 'var(--muted)' }}>
                {v.created_at ? new Date(v.created_at * 1000).toLocaleString() : ''}
              </span>
            </div>
            <small style={{ color: 'var(--muted)' }}>
              Fingerprint: {String(v.document_fingerprint || '').slice(0, 12)}…
              {v.provider ? ` · ${v.provider}/${v.model || ''}` : ''}
            </small>
          </div>
        ))}
      </div>
    </div>
  )
}
