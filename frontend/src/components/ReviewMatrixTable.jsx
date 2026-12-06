import { useEffect, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

export default function ReviewMatrixTable({ caseId, intelUpdated, onViewSource }) {
  const [matrix, setMatrix] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [customParams, setCustomParams] = useState([])
  const [newParam, setNewParam] = useState('')

  const fetchMatrix = (paramsList = customParams, signal) => {
    if (!caseId) return
    setLoading(true)
    setError('')
    const opts = paramsList.length > 0
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ custom_parameters: paramsList }),
          signal,
        }
      : { signal }
    apiFetch(`${API_BASE}/cases/${caseId}/review-matrix`, opts)
      .then(async (res) => {
        const d = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(d.detail || `Failed to load Review Matrix (${res.status})`)
        if (!signal?.aborted) setMatrix(d)
      })
      .catch((err) => {
        if (err?.name !== 'AbortError' && !signal?.aborted) {
          setError(err.message || 'Could not load Multi-Document Review Matrix.')
        }
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }

  useEffect(() => {
    const ctrl = new AbortController()
    fetchMatrix(customParams, ctrl.signal)
    return () => ctrl.abort()
  }, [caseId, intelUpdated])

  const handleAddParam = (e) => {
    e.preventDefault()
    const clean = newParam.trim()
    if (!clean || customParams.includes(clean)) return
    const next = [...customParams, clean]
    setCustomParams(next)
    setNewParam('')
    fetchMatrix(next)
  }

  const handleRemoveParam = (p) => {
    const next = customParams.filter((x) => x !== p)
    setCustomParams(next)
    fetchMatrix(next)
  }

  if (loading && !matrix) {
    return (
      <div className="evidence-graph-loading">
        <div className="graph-spinner" />
        <p>Building Multi-Document Review Matrix…</p>
        <small>Classifying documents and comparing parameters side-by-side</small>
      </div>
    )
  }

  if (error && !matrix) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⚠️</span>
        <h3>Review Matrix Unavailable</h3>
        <p>{error}</p>
      </div>
    )
  }

  const docs = matrix?.documents || []
  const rows = matrix?.rows || []
  const summary = matrix?.summary || {}

  if (docs.length === 0) {
    return (
      <div className="empty-graph-state">
        <span className="empty-icon">⊞</span>
        <h3>No Documents Uploaded</h3>
        <p>Upload multiple case documents (FIR, Witness Statements, Medical Reports) to compare them side-by-side.</p>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      {/* Summary & Custom Parameter Bar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="drawer-page-chip">{summary.total_documents || docs.length} Documents</span>
          <span className="drawer-page-chip">{summary.total_parameters || rows.length} Parameters</span>
          {summary.contradicted_parameters > 0 && (
            <span className="drawer-page-chip" style={{ background: 'rgba(220, 38, 38, 0.14)', color: '#f87171', borderColor: 'rgba(220, 38, 38, 0.35)' }}>
              ⚠ {summary.contradicted_parameters} Contradictions
            </span>
          )}
          {summary.missing_cells > 0 && (
            <span className="drawer-page-chip" style={{ opacity: 0.85 }}>
              {summary.missing_cells} Missing Values
            </span>
          )}
        </div>

        <form onSubmit={handleAddParam} style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
          <input
            type="text"
            placeholder="Add custom parameter (e.g. Bail Status)…"
            value={newParam}
            onChange={(e) => setNewParam(e.target.value)}
            style={{
              padding: '6px 10px',
              borderRadius: '8px',
              border: '1px solid var(--rule)',
              background: 'var(--surface)',
              color: 'var(--ink)',
              fontSize: '0.84rem',
              minWidth: '220px',
            }}
          />
          <button type="submit" className="btn-primary" style={{ padding: '6px 12px', fontSize: '0.82rem' }}>
            + Add
          </button>
        </form>
      </div>

      {/* Side-by-Side Comparison Table */}
      <div style={{ overflowX: 'auto', border: '1px solid var(--rule)', borderRadius: '10px', background: 'var(--surface)' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.86rem' }}>
          <thead>
            <tr style={{ borderBottom: '1px solid var(--rule)', background: 'rgba(255,255,255,0.03)' }}>
              <th style={{ textAlign: 'left', padding: '10px 12px', minWidth: '170px', color: 'var(--ink-muted)' }}>Parameter</th>
              {docs.map((d) => (
                <th key={d.document_id} style={{ textAlign: 'left', padding: '10px 12px', minWidth: '170px' }}>
                  <div style={{ fontWeight: 600, color: 'var(--ink)' }}>{d.document_name}</div>
                  <span style={{ fontSize: '0.72rem', color: 'var(--gold)', fontWeight: 500 }}>{d.doc_type}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.parameter}
                style={{
                  borderBottom: '1px solid var(--rule)',
                  background: row.has_contradiction ? 'rgba(220, 38, 38, 0.06)' : 'transparent',
                }}
              >
                <td style={{ padding: '10px 12px', verticalAlign: 'top', fontWeight: 600 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                    <span>{row.parameter}</span>
                    {row.is_custom && (
                      <button
                        type="button"
                        onClick={() => handleRemoveParam(row.parameter)}
                        title="Remove custom parameter"
                        style={{ background: 'none', border: 'none', color: 'var(--ink-muted)', cursor: 'pointer', fontSize: '0.75rem' }}
                      >
                        ✕
                      </button>
                    )}
                  </div>
                  {row.has_contradiction && (
                    <div style={{ fontSize: '0.74rem', color: '#f87171', marginTop: '4px', fontWeight: 400 }}>
                      ⚠ {row.contradiction_note}
                    </div>
                  )}
                </td>
                {docs.map((d) => {
                  const cell = row.cells?.[d.document_id] || { value: '—', status: 'missing', source: null }
                  const isContradicted = cell.status === 'contradicted'
                  const isMissing = cell.status === 'missing'
                  return (
                    <td key={d.document_id} style={{ padding: '10px 12px', verticalAlign: 'top' }}>
                      {isMissing ? (
                        <span style={{ color: 'var(--ink-muted)', opacity: 0.6 }}>—</span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => cell.source && onViewSource?.({ ...cell.source, linked_finding: `${row.parameter}: ${cell.value}` })}
                          title={cell.source?.page_number ? `Click to inspect Page ${cell.source.page_number}` : 'Click to inspect source'}
                          style={{
                            textAlign: 'left',
                            background: isContradicted ? 'rgba(220, 38, 38, 0.12)' : 'rgba(212, 175, 55, 0.08)',
                            border: `1px solid ${isContradicted ? 'rgba(220, 38, 38, 0.35)' : 'rgba(212, 175, 55, 0.25)'}`,
                            color: 'var(--ink)',
                            padding: '5px 8px',
                            borderRadius: '6px',
                            cursor: cell.source ? 'pointer' : 'default',
                            fontSize: '0.82rem',
                            width: '100%',
                          }}
                        >
                          <div>{cell.value}</div>
                          {cell.source?.page_number && (
                            <div style={{ fontSize: '0.7rem', color: 'var(--gold)', marginTop: '2px' }}>
                              p.{cell.source.page_number} · View
                            </div>
                          )}
                        </button>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
