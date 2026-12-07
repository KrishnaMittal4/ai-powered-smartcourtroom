import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

const STATUS_LABELS = {
  NO_SIGNIFICANT_INDICATORS: { text: '✓ No significant indicators detected', color: '#34d399', bg: 'rgba(16,185,129,0.14)' },
  REVIEW_SUGGESTED: { text: '⚠ Human Review Recommended', color: '#fbbf24', bg: 'rgba(245,158,11,0.14)' },
  HIGH_PRIORITY_REVIEW: { text: '⚠ High-Priority Human Review', color: '#f87171', bg: 'rgba(220,38,38,0.16)' },
  INCONCLUSIVE: { text: '◐ Inconclusive', color: '#94a3b8', bg: 'rgba(148,163,184,0.14)' },
}

export default function EvidenceAuthenticityView({ caseId }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(false)
  const [analyzingId, setAnalyzingId] = useState(null)
  const [selected, setSelected] = useState(null)
  const [reviewNote, setReviewNote] = useState('')
  const [savingReview, setSavingReview] = useState(false)
  const [standaloneUploading, setStandaloneUploading] = useState(false)

  const handleStandaloneUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setStandaloneUploading(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await apiFetch(`${API_BASE}/evidence/analyze-standalone`, { method: 'POST', body: fd })
      if (res.ok) {
        const data = await res.json()
        setItems((prev) => [{ document_id: data.evidence_id, filename: data.filename, file_hash: data.sha256, analysis: data }, ...prev])
        setSelected(data)
      }
    } finally {
      setStandaloneUploading(false)
      e.target.value = ''
    }
  }

  const loadSummary = () => {
    if (!caseId) return
    setLoading(true)
    apiFetch(`${API_BASE}/cases/${caseId}/evidence-authenticity-summary`)
      .then((r) => r.json())
      .then((d) => setItems(d.items || []))
      .catch(() => {})
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadSummary()
  }, [caseId])

  const runAnalyze = async (docId) => {
    setAnalyzingId(docId)
    try {
      const res = await apiFetch(`${API_BASE}/cases/${caseId}/evidence/${docId}/analyze-authenticity`, { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        loadSummary()
        setSelected(data)
      }
    } finally {
      setAnalyzingId(null)
    }
  }

  const submitReview = async (docId, action) => {
    setSavingReview(true)
    try {
      const res = await apiFetch(`${API_BASE}/cases/${caseId}/evidence/${docId}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, note: reviewNote }),
      })
      if (res.ok) {
        setReviewNote('')
        loadSummary()
      }
    } finally {
      setSavingReview(false)
    }
  }

  if (loading && items.length === 0) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>Loading Evidence Integrity & Authenticity Screening…</p>
      </div>
    )
  }

  if (items.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">🛡️</span>
        <h3>{caseId ? 'No Evidence Uploaded' : 'Quick Evidence Integrity Screening'}</h3>
        <p>Upload PDFs, images, or text documents to screen file integrity, metadata, provenance, and manipulation indicators.</p>
        {!caseId && (
          <label className="btn-primary" style={{ marginTop: '12px', cursor: 'pointer', display: 'inline-block' }}>
            {standaloneUploading ? 'Screening…' : '+ Upload Image / PDF to Screen'}
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.txt" onChange={handleStandaloneUpload} style={{ display: 'none' }} disabled={standaloneUploading} />
          </label>
        )}
      </div>
    )
  }

  return (
    <div className="contradictions-container" style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      <div className="drawer-reason-card" style={{ borderLeftColor: 'var(--gold)' }}>
        <strong>Forensic-Support & Risk Screening (Stage 1: Evidence Trust)</strong>
        <p style={{ margin: '4px 0 0', fontSize: '0.84rem', opacity: 0.9 }}>
          Automated risk indicators only — does not determine legal authenticity, forgery, admissibility, or authorship. Human review remains final.
        </p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(310px, 1fr))', gap: '12px' }}>
        {items.map((item) => {
          const a = item.analysis
          const badge = STATUS_LABELS[a?.overall_review_status] || STATUS_LABELS.INCONCLUSIVE
          return (
            <div
              key={item.document_id}
              style={{
                border: '1px solid var(--rule)',
                borderRadius: '10px',
                padding: '14px',
                background: 'var(--surface)',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                <strong style={{ fontSize: '0.92rem', wordBreak: 'break-word' }}>📄 {item.filename}</strong>
                {a && (
                  <span style={{ fontSize: '0.72rem', padding: '2px 8px', borderRadius: '999px', background: badge.bg, color: badge.color, whiteSpace: 'nowrap' }}>
                    {badge.text}
                  </span>
                )}
              </div>

              {a ? (
                <div style={{ fontSize: '0.8rem', display: 'flex', flexDirection: 'column', gap: '4px', color: 'var(--ink-muted)' }}>
                  <div>File Integrity: <strong style={{ color: 'var(--ink)' }}>{a.integrity === 'VERIFIED' ? '✓ Verified since upload' : a.integrity}</strong></div>
                  <div>Provenance: <strong style={{ color: 'var(--ink)' }}>{a.provenance === 'NOT_PRESENT' ? '? No verifiable provenance found' : a.provenance}</strong></div>
                  <div>Metadata: <strong style={{ color: 'var(--ink)' }}>{a.metadata}</strong></div>
                  <div>Metadata Synthetic: <strong style={{ color: 'var(--ink)' }}>{a.metadata_synthetic_signal?.signal || a.synthetic_content_signal}</strong></div>
                  <div>
                    Pixel Synthetic Detector:{' '}
                    <strong style={{ color: a.pixel_synthetic_signal?.executed ? '#34d399' : '#94a3b8' }}>
                      {a.pixel_synthetic_signal?.executed ? `✓ Executed (${a.pixel_synthetic_signal.signal})` : '— Not available'}
                    </strong>
                  </div>
                  {a.pixel_synthetic_signal?.model && (
                    <div>Model: <strong style={{ color: 'var(--ink)' }}>{a.pixel_synthetic_signal.model}</strong></div>
                  )}
                  <div>Manipulation Analysis: <strong style={{ color: 'var(--ink)' }}>{a.manipulation_analysis?.signal || a.manipulation_signal}</strong></div>
                  <div>Timeline: <strong style={{ color: 'var(--ink)' }}>{a.timeline_consistency}</strong></div>
                </div>
              ) : (
                <p style={{ fontSize: '0.8rem', color: 'var(--ink-muted)', margin: 0 }}>Not yet screened for integrity & metadata indicators.</p>
              )}

              <div style={{ display: 'flex', gap: '8px', marginTop: 'auto', paddingTop: '6px' }}>
                <button
                  type="button"
                  className="btn-primary"
                  style={{ fontSize: '0.8rem', padding: '6px 10px' }}
                  disabled={analyzingId === item.document_id}
                  onClick={() => runAnalyze(item.document_id)}
                >
                  {analyzingId === item.document_id ? 'Screening…' : a ? '↻ Re-Screen' : '🛡️ Run Screening'}
                </button>
                {a && (
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '6px 10px' }}
                    onClick={() => setSelected(a)}
                  >
                    View Analysis
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {selected && (
        <div className="doc-split-drawer-backdrop" onClick={() => setSelected(null)} role="presentation">
          <aside className="doc-split-drawer-panel page-enter" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Evidence Authenticity Analysis">
            <header className="doc-split-drawer-header">
              <div>
                <div className="drawer-eyebrow"><span>🛡️</span><span>EVIDENCE INTEGRITY & RISK REPORT</span></div>
                <h3 className="drawer-title">{selected.filename}</h3>
                <span className="drawer-page-chip">SHA-256: {(selected.sha256 || '').slice(0, 16)}…</span>
              </div>
              <button type="button" className="drawer-close-btn" onClick={() => setSelected(null)}>✕</button>
            </header>

            <div className="doc-split-drawer-body">
              {selected.execution_trace && (
                <div className="drawer-reason-card">
                  <strong>Detector Execution Trace</strong>
                  <div style={{ fontSize: '0.8rem', marginTop: '6px', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                    <div>Integrity Check: <strong>{selected.execution_trace.integrity_analysis?.executed ? '✓ Executed' : '— Skipped'}</strong></div>
                    <div>Metadata Analysis: <strong>{selected.execution_trace.metadata_analysis?.executed ? '✓ Executed' : '— Unavailable'}</strong></div>
                    <div>Provenance Check: <strong>{selected.execution_trace.provenance_analysis?.executed ? '✓ Executed' : '— Unsupported'}</strong></div>
                    <div>
                      Pixel Synthetic Detector:{' '}
                      <strong>{selected.execution_trace.pixel_synthetic_analysis?.executed ? `✓ Executed (${selected.execution_trace.pixel_synthetic_analysis.model}, ${selected.execution_trace.pixel_synthetic_analysis.latency_ms} ms)` : '— Not available'}</strong>
                    </div>
                    <div>Manipulation Analysis: <strong>{selected.execution_trace.manipulation_analysis?.executed ? '✓ Executed' : '— Skipped'}</strong></div>
                  </div>
                </div>
              )}

              {selected.reasons?.length > 0 && (
                <div className="drawer-reason-card">
                  <strong>Why Flags Were Raised</strong>
                  <ul style={{ margin: '6px 0 0 16px', padding: 0 }}>
                    {selected.reasons.map((r, i) => <li key={i}>{r}</li>)}
                  </ul>
                </div>
              )}

              <div className="drawer-reason-card">
                <strong>Limitations</strong>
                <ul style={{ margin: '6px 0 0 16px', padding: 0, fontSize: '0.8rem' }}>
                  {(selected.limitations || []).map((l, i) => <li key={i}>{l}</li>)}
                </ul>
              </div>

              <div className="drawer-reason-card">
                <strong>Human Review Decision (Final Layer)</strong>
                <textarea
                  rows={2}
                  placeholder="Add reviewer notes…"
                  value={reviewNote}
                  onChange={(e) => setReviewNote(e.target.value)}
                  style={{ width: '100%', marginTop: '6px', padding: '6px 8px', borderRadius: '6px', border: '1px solid var(--rule)', background: 'var(--surface)', color: 'var(--ink)' }}
                />
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '8px' }}>
                  <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'MARK_REVIEWED')}>✓ Mark Reviewed</button>
                  <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'CONFIRM_CONCERN')}>⚠ Confirm Concern</button>
                  <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'DISMISS_CONCERN')}>Dismiss Concern</button>
                  <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'REQUEST_FORENSIC_VERIFICATION')}>🔬 Request External Verification</button>
                </div>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  )
}
