import { useEffect, useState } from 'react'

/**
 * Reusable Source Evidence Side Panel (Phase 1: Source Traceability)
 * Used across Evidence Graph, Timeline, Contradictions, Evidence Matrix,
 * Evidence Gaps, Case Brief, and Statutory Transition findings.
 * Never fabricates missing coordinates or page numbers.
 */
export default function SourceEvidencePanel({
  source,
  docs = [],
  onClose,
  onOpenPdf,
}) {
  const [splitScreen, setSplitScreen] = useState(true)
  const [activeSourceIdx, setActiveSourceIdx] = useState(0)

  useEffect(() => {
    setActiveSourceIdx(0)
  }, [source])

  useEffect(() => {
    if (!source) return
    const onKey = (e) => {
      if (e.key === 'Escape') onClose?.()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [source, onClose])

  if (!source) return null

  const sourcesList = Array.isArray(source.sources) && source.sources.length ? source.sources : null
  const activeSrc = sourcesList ? (sourcesList[activeSourceIdx] || source) : source
  const docName = activeSrc.document_name || activeSrc.source_document || activeSrc.source_file || source.document_name || 'Unknown Document'
  const page = activeSrc.page_number || activeSrc.page || source.page_number || source.page || null
  const passage = activeSrc.passage || activeSrc.source_text || source.passage || source.source_text || ''
  const confidence = (activeSrc.confidence ?? source.confidence) != null ? Math.round(Number(activeSrc.confidence ?? source.confidence) * 100) : null
  const linkedFinding = source.linked_finding || source.title || source.label || ''
  const verificationStatus = activeSrc.status || source.status || (confidence != null && confidence >= 75 ? 'verified' : 'partial')

  const matchedDoc = docs.find((d) => {
    const dn = (d.name || '').toLowerCase()
    const target = docName.toLowerCase()
    return d.id === source.document_id || dn === target || (target && (dn.includes(target) || target.includes(dn)))
  })

  return (
    <div className="doc-split-drawer-backdrop" onClick={onClose} role="presentation">
      <aside
        className="doc-split-drawer-panel page-enter"
        style={splitScreen ? { width: 'min(92vw, 920px)', maxWidth: '920px' } : undefined}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Source Traceability Panel"
      >
        <header className="doc-split-drawer-header">
          <div>
            <div className="drawer-eyebrow">
              <span>🔍</span>
              <span>SOURCE TRACEABILITY</span>
            </div>
            <h3 className="drawer-title">{docName}</h3>
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: '6px' }}>
              {page ? (
                <span className="drawer-page-chip">Page {page}</span>
              ) : (
                <span className="drawer-page-chip" style={{ opacity: 0.7 }}>Page not specified</span>
              )}
              {confidence != null && (
                <span className="drawer-page-chip">Confidence: {confidence}%</span>
              )}
              <span
                className="drawer-page-chip"
                style={{
                  background: verificationStatus === 'contradicted' ? 'rgba(220,38,38,0.15)' : 'rgba(16,185,129,0.15)',
                  color: verificationStatus === 'contradicted' ? '#f87171' : '#34d399',
                }}
              >
                {verificationStatus === 'contradicted' ? '⚠ Contradicted' : verificationStatus === 'verified' ? '✓ Verified' : '◐ Partial'}
              </span>
            </div>
          </div>
          <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
            <button
              type="button"
              className="source-inspect-btn"
              onClick={() => setSplitScreen((v) => !v)}
              title="Toggle Split-Screen Evidence Viewer"
            >
              {splitScreen ? '◧ Compact' : '◫ Split View'}
            </button>
            <button type="button" className="drawer-close-btn" onClick={onClose} title="Close (Esc)">
              ✕
            </button>
          </div>
        </header>

        <div className="doc-split-drawer-body">
          {sourcesList && sourcesList.length > 1 && (
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '6px 10px', borderRadius: '8px', background: 'rgba(255,255,255,0.03)', border: '1px solid var(--rule)', marginBottom: '10px' }}>
              <button
                type="button"
                className="source-inspect-btn"
                disabled={activeSourceIdx === 0}
                onClick={() => setActiveSourceIdx((i) => Math.max(0, i - 1))}
              >
                ← Prev Source
              </button>
              <span style={{ fontSize: '0.8rem', color: 'var(--ink-muted)' }}>
                Source {activeSourceIdx + 1} of {sourcesList.length}
              </span>
              <button
                type="button"
                className="source-inspect-btn"
                disabled={activeSourceIdx >= sourcesList.length - 1}
                onClick={() => setActiveSourceIdx((i) => Math.min(sourcesList.length - 1, i + 1))}
              >
                Next Source →
              </button>
            </div>
          )}
          {linkedFinding && (
            <div className="drawer-reason-card">
              <strong>Linked AI Finding</strong>
              <p>{linkedFinding}</p>
            </div>
          )}

          {passage ? (
            <div className="drawer-passage-card">
              <div className="passage-card-label">EXTRACTED SUPPORTING PASSAGE</div>
              <div className="passage-card-text">
                <span className="passage-quote-mark">“</span>
                <mark className="gold-passage-mark">{passage}</mark>
                <span className="passage-quote-mark">”</span>
              </div>
            </div>
          ) : (
            <div className="drawer-reason-card" style={{ borderLeftColor: '#64748b' }}>
              <strong>Passage Unavailable</strong>
              <p>Only document{page ? ` and page (${page})` : ''} reference was preserved for this finding.</p>
            </div>
          )}

          {sourcesList && (
            <div className="drawer-reason-card">
              <strong>All Linked Sources ({sourcesList.length})</strong>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '6px' }}>
                {sourcesList.map((s, idx) => {
                  const sDoc = docs.find((d) => d.name === (s.document_name || s.source_file) || d.id === s.document_id)
                  return (
                    <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12px', gap: '8px' }}>
                      <span>
                        📄 {s.document_name || s.source_file || 'Document'}{s.page_number || s.page ? ` · p.${s.page_number || s.page}` : ''}
                      </span>
                      {sDoc && onOpenPdf && (
                        <button
                          type="button"
                          className="source-inspect-btn"
                          onClick={() => onOpenPdf(sDoc, s.page_number || s.page || 1)}
                        >
                          Open →
                        </button>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          <div className="drawer-actions-row">
            {matchedDoc && onOpenPdf ? (
              <button
                type="button"
                className="drawer-action-btn primary"
                onClick={() => onOpenPdf(matchedDoc, page || 1)}
              >
                📄 Open {matchedDoc.name}{page ? ` (Page ${page})` : ''}
              </button>
            ) : (
              <div className="drawer-reason-card" style={{ width: '100%', borderLeftColor: '#f59e0b' }}>
                <strong>Document Not Found in Workspace</strong>
                <p>This source file may have been removed or renamed after analysis.</p>
              </div>
            )}
          </div>
        </div>

        <footer className="doc-split-drawer-footer">
          <small>Verified Source Traceability · No fabricated coordinates or citations</small>
        </footer>
      </aside>
    </div>
  )
}
