import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

export default function CaseTransitionsView({
  caseId,
  intelStatus = 'ready',
  intelUpdated = null,
  intelError = '',
  analyzing = false,
  analysisProgress = null,
  onAnalyze,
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
    apiFetch(`${API_BASE}/cases/${caseId}/transitions`, { signal: ctrl.signal })
      .then(async (res) => {
        const d = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(d.detail || `Failed to load Statutory Transitions (${res.status})`)
        if (!ctrl.signal.aborted) setData(d)
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !ctrl.signal.aborted) {
          setError(err.message || 'Could not load Statutory Transitions.')
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [caseId, analyzing, intelUpdated, intelStatus])

  const mappings = data?.mappings || []
  const temporal = data?.temporal_context || {}

  if (analyzing || loading) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>{analysisProgress?.stage_label || 'Analyzing Statutory Transitions…'}</p>
        <small>Mapping IPC/CrPC/IEA provisions to BNS/BNSS/BSA with temporal context</small>
      </div>
    )
  }

  const activeError = intelError || error
  if (activeError && mappings.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚠️</span>
        <h3>Statutory Transition Analysis Failed</h3>
        <p>{activeError}</p>
        {onAnalyze && (
          <button type="button" className="btn-primary" onClick={onAnalyze} style={{ marginTop: '12px' }}>
            ↻ Retry Analysis
          </button>
        )}
      </div>
    )
  }

  if (mappings.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚖️</span>
        <h3>No Criminal Code Transition Mappings Detected</h3>
        <p>
          {intelStatus === 'missing'
            ? 'Run Case Intelligence to automatically detect IPC/CrPC/IEA provisions and map them to BNS/BNSS/BSA.'
            : 'No IPC, CrPC, IEA, BNS, BNSS, or BSA sections requiring transition mapping were identified in the analyzed documents.'}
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
      {temporal?.label && (
        <div className="drawer-reason-card" style={{ marginBottom: '14px' }}>
          <strong>Temporal Transition Context: {temporal.label}</strong>
          <p>{temporal.explanation}</p>
        </div>
      )}

      <div className="contradictions-list">
        {mappings.map((m, idx) => {
          const prov = m.provenance?.[0]
          return (
            <article key={idx} className="contradiction-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '8px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '15px', fontWeight: 700, color: 'var(--ink)' }}>
                  <span>{m.legacy_law ? `${m.legacy_law} §${m.legacy_section}` : m.detected_provision}</span>
                  <span style={{ color: 'var(--gold)' }}>→</span>
                  <span>{m.new_law ? `${m.new_law} §${m.new_section}` : 'Requires Legal Review'}</span>
                </div>
                <div style={{ display: 'flex', gap: '6px' }}>
                  <span className="drawer-page-chip">{m.relationship_type}</span>
                  <span className="drawer-page-chip" style={{ borderColor: m.verification_status === 'VERIFIED' ? '#22c55e' : '#f59e0b' }}>
                    {m.verification_status}
                  </span>
                </div>
              </div>
              <h4 style={{ margin: '0 0 6px', fontSize: '14px', color: 'var(--ink)' }}>{m.title}</h4>
              <p style={{ margin: '0 0 10px', fontSize: '13px', color: 'var(--muted)', lineHeight: 1.5 }}>{m.change_summary}</p>
              {prov && onViewSource && (
                <button
                  type="button"
                  className="btn-quiet small"
                  onClick={() =>
                    onViewSource({
                      ...prov,
                      linked_finding: `${m.detected_provision}: ${m.title}`,
                    })
                  }
                >
                  🔍 View Source ({prov.document_name}{prov.page_number ? ` · p.${prov.page_number}` : ''})
                </button>
              )}
            </article>
          )
        })}
      </div>
    </div>
  )
}
