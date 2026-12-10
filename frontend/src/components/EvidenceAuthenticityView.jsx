import { useEffect, useMemo, useState } from 'react'
import { apiFetch } from '../lib/auth.js'

const API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

const STATUS_LABELS = {
  NO_SIGNIFICANT_INDICATORS: { text: '✓ No significant indicators', color: '#34d399', bg: 'rgba(16,185,129,0.14)' },
  REVIEW_SUGGESTED: { text: '⚠ Review Suggested', color: '#fbbf24', bg: 'rgba(245,158,11,0.14)' },
  HIGH_PRIORITY_REVIEW: { text: '⚠ High-Priority Review', color: '#f87171', bg: 'rgba(220,38,38,0.16)' },
  INCONCLUSIVE: { text: '◐ Inconclusive — Review', color: '#94a3b8', bg: 'rgba(148,163,184,0.14)' },
}

const SIGNAL_STYLE = {
  LOW: { color: '#34d399', bg: 'rgba(16,185,129,0.12)' },
  MODERATE: { color: '#fbbf24', bg: 'rgba(245,158,11,0.12)' },
  ELEVATED: { color: '#f87171', bg: 'rgba(220,38,38,0.14)' },
  INCONCLUSIVE: { color: '#94a3b8', bg: 'rgba(148,163,184,0.12)' },
  VERIFIED: { color: '#34d399', bg: 'rgba(16,185,129,0.12)' },
  MISMATCH: { color: '#f87171', bg: 'rgba(220,38,38,0.14)' },
  UNAVAILABLE: { color: '#94a3b8', bg: 'rgba(148,163,184,0.12)' },
  NOT_APPLICABLE: { color: '#94a3b8', bg: 'rgba(148,163,184,0.12)' },
}

function SignalPill({ label, signal }) {
  const st = SIGNAL_STYLE[signal] || SIGNAL_STYLE.INCONCLUSIVE
  return (
    <span style={{ fontSize: '0.72rem', padding: '2px 8px', borderRadius: '999px', background: st.bg, color: st.color, fontWeight: 600 }}>
      {label ? `${label}: ` : ''}{signal || 'INCONCLUSIVE'}
    </span>
  )
}

function ScoreMeter({ title, subtitle, executed, rawScore, signal }) {
  const pct = rawScore != null ? Math.min(100, Math.max(0, Math.round(Number(rawScore) * 100))) : 0
  const st = SIGNAL_STYLE[signal] || SIGNAL_STYLE.INCONCLUSIVE
  return (
    <div style={{ padding: '10px 12px', borderRadius: '8px', border: '1px solid var(--rule)', background: 'rgba(255,255,255,0.02)' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
        <div>
          <div style={{ fontSize: '0.84rem', fontWeight: 600 }}>{title}</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>{subtitle}</div>
        </div>
        <SignalPill signal={executed ? signal : 'INCONCLUSIVE'} />
      </div>
      {executed && rawScore != null && (
        <div style={{ marginTop: '8px' }}>
          <div style={{ height: '6px', borderRadius: '999px', background: 'rgba(255,255,255,0.08)', overflow: 'hidden' }}>
            <div style={{ width: `${pct}%`, height: '100%', background: st.color, transition: 'width 0.3s ease' }} />
          </div>
          <div style={{ fontSize: '0.7rem', color: 'var(--ink-muted)', marginTop: '4px', display: 'flex', justifyContent: 'space-between' }}>
            <span>Raw Forensic Signal: {rawScore}</span>
            <span>{executed ? '✓ Executed' : '— Not executed'}</span>
          </div>
        </div>
      )}
    </div>
  )
}

export default function EvidenceAuthenticityView({ caseId }) {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(false)
  const [analyzingId, setAnalyzingId] = useState(null)
  const [selected, setSelected] = useState(null)
  const [drawerTab, setDrawerTab] = useState('overview')
  const [visualMode, setVisualMode] = useState('overlay')
  const [visualSignal, setVisualSignal] = useState('SPECTRAL')
  const [overlayOpacity, setOverlayOpacity] = useState(0.45)
  const [showBorders, setShowBorders] = useState(true)
  const [selectedRegion, setSelectedRegion] = useState(null)
  const [reviewNote, setReviewNote] = useState('')
  const [savingReview, setSavingReview] = useState(false)
  const [reviewSavedMsg, setReviewSavedMsg] = useState('')
  const [standaloneUploading, setStandaloneUploading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [filterStatus, setFilterStatus] = useState('ALL')
  const [searchQuery, setSearchQuery] = useState('')
  const [custodyEvents, setCustodyEvents] = useState([])

  useEffect(() => {
    if (!selected?.evidence_id || drawerTab !== 'custody') return
    const url = caseId
      ? `${API_BASE}/cases/${caseId}/evidence/${selected.evidence_id}/custody`
      : `${API_BASE}/evidence/${selected.evidence_id}/custody`
    apiFetch(url)
      .then((r) => r.json())
      .then((d) => setCustodyEvents(d.events || []))
      .catch(() => setCustodyEvents([]))
  }, [selected, drawerTab, caseId])

  const handleStandaloneUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setStandaloneUploading(true)
    setErrorMsg('')
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await apiFetch(`${API_BASE}/evidence/analyze-standalone`, { method: 'POST', body: fd })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setErrorMsg(data.detail || `Screening failed (${res.status})`)
        return
      }
      setItems((prev) => [{ document_id: data.evidence_id, filename: data.filename, file_hash: data.sha256, analysis: data }, ...prev])
      setSelected(data)
      setDrawerTab('overview')
    } catch (err) {
      setErrorMsg(err?.message || 'Network error while screening evidence.')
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
        setDrawerTab('overview')
      }
    } finally {
      setAnalyzingId(null)
    }
  }

  const submitReview = async (docId, action) => {
    setSavingReview(true)
    setReviewSavedMsg('')
    try {
      const url = caseId
        ? `${API_BASE}/cases/${caseId}/evidence/${docId}/review`
        : `${API_BASE}/evidence/${docId}/review`
      const res = await apiFetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, note: reviewNote }),
      })
      if (res.ok) {
        setReviewNote('')
        setReviewSavedMsg(`✓ Recorded: ${action}`)
        loadSummary()
      }
    } finally {
      setSavingReview(false)
    }
  }

  const filteredItems = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    return items.filter((it) => {
      if (q && !(it.filename || '').toLowerCase().includes(q)) return false
      if (filterStatus === 'ALL') return true
      return it.analysis?.overall_review_status === filterStatus
    })
  }, [items, filterStatus, searchQuery])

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
        {errorMsg && <p style={{ color: '#f87171', marginTop: '10px', fontSize: '0.84rem' }}>{errorMsg}</p>}
      </div>
    )
  }

  return (
    <div className="contradictions-container" style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      {/* Top Banner + Upload */}
      <div className="drawer-reason-card" style={{ borderLeftColor: 'var(--gold)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <strong>
            {caseId
              ? 'Case-Managed Evidence · Forensic-Support & Risk Screening'
              : 'Standalone Analysis · No Historical Custody Baseline'}
          </strong>
          <p style={{ margin: '4px 0 0', fontSize: '0.82rem', opacity: 0.9 }}>
            {caseId
              ? 'Automated risk indicators only — does not determine legal authenticity, forgery, admissibility, or authorship.'
              : 'SHA-256 identifies this uploaded file. No prior SmartCourtroom custody history exists for comparison.'}
          </p>
        </div>
        {!caseId && (
          <label className="btn-primary" style={{ cursor: 'pointer', fontSize: '0.82rem', padding: '7px 12px' }}>
            {standaloneUploading ? 'Screening…' : '+ Screen Another File'}
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.txt" onChange={handleStandaloneUpload} style={{ display: 'none' }} disabled={standaloneUploading} />
          </label>
        )}
      </div>

      {/* Interactive Filter & Search Bar */}
      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
        <input
          type="search"
          placeholder="Filter by filename…"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          style={{ padding: '6px 10px', borderRadius: '8px', border: '1px solid var(--rule)', background: 'var(--surface)', color: 'var(--ink)', fontSize: '0.82rem', minWidth: '180px' }}
        />
        {['ALL', 'REVIEW_SUGGESTED', 'HIGH_PRIORITY_REVIEW', 'INCONCLUSIVE', 'NO_SIGNIFICANT_INDICATORS'].map((st) => (
          <button
            key={st}
            type="button"
            className={filterStatus === st ? 'btn-primary' : 'btn-secondary'}
            style={{ fontSize: '0.75rem', padding: '5px 10px' }}
            onClick={() => setFilterStatus(st)}
          >
            {st === 'ALL' ? `All (${items.length})` : st.replace(/_/g, ' ')}
          </button>
        ))}
      </div>

      {/* Evidence Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '12px' }}>
        {filteredItems.map((item) => {
          const a = item.analysis
          const badge = STATUS_LABELS[a?.overall_review_status] || STATUS_LABELS.INCONCLUSIVE
          return (
            <div
              key={item.document_id}
              style={{
                border: '1px solid var(--rule)',
                borderRadius: '12px',
                padding: '14px',
                background: 'var(--surface)',
                display: 'flex',
                flexDirection: 'column',
                gap: '10px',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                <div>
                  <strong style={{ fontSize: '0.92rem', wordBreak: 'break-word' }}>📄 {item.filename}</strong>
                  <div style={{ fontSize: '0.72rem', color: 'var(--ink-muted)', marginTop: '2px' }}>
                    Mode: <strong>{a?.forensic_mode || 'STANDARD'}</strong> · SHA-256: {(item.file_hash || a?.sha256 || '').slice(0, 12)}…
                  </div>
                </div>
                {a && (
                  <span style={{ fontSize: '0.72rem', padding: '3px 8px', borderRadius: '999px', background: badge.bg, color: badge.color, whiteSpace: 'nowrap', fontWeight: 600 }}>
                    {badge.text}
                  </span>
                )}
              </div>

              {a ? (
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <SignalPill label="Integrity" signal={a.integrity || 'UNAVAILABLE'} />
                  <SignalPill label="Spectral" signal={a.pixel_synthetic_signal?.signal} />
                  {a.pretrained_ml_signal?.executed && (
                    <SignalPill label="Pretrained ML" signal={a.pretrained_ml_signal.signal} />
                  )}
                  <SignalPill label="Manipulation" signal={a.manipulation_analysis?.signal || a.manipulation_signal} />
                </div>
              ) : (
                <p style={{ fontSize: '0.8rem', color: 'var(--ink-muted)', margin: 0 }}>Not yet screened for integrity & metadata indicators.</p>
              )}

              <div style={{ display: 'flex', gap: '8px', marginTop: 'auto', paddingTop: '4px' }}>
                {caseId && (
                  <button
                    type="button"
                    className="btn-primary"
                    style={{ fontSize: '0.8rem', padding: '6px 10px' }}
                    disabled={analyzingId === item.document_id}
                    onClick={() => runAnalyze(item.document_id)}
                  >
                    {analyzingId === item.document_id ? 'Screening…' : a ? '↻ Re-Screen' : '🛡️ Run Screening'}
                  </button>
                )}
                {a && (
                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '6px 10px', flex: 1 }}
                    onClick={() => { setSelected(a); setDrawerTab('overview'); setReviewSavedMsg('') }}
                  >
                    🔍 View Full Forensic Report
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Interactive Forensic Report Drawer */}
      {selected && (
        <div className="doc-split-drawer-backdrop" onClick={() => setSelected(null)} role="presentation">
          <aside className="doc-split-drawer-panel page-enter" style={{ width: 'min(94vw, 880px)', maxWidth: '880px' }} onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Evidence Authenticity Analysis">
            <header className="doc-split-drawer-header">
              <div>
                <div className="drawer-eyebrow"><span>🛡️</span><span>DIGITAL EVIDENCE FORENSIC REPORT · {selected.forensic_mode || 'STANDARD'} MODE</span></div>
                <h3 className="drawer-title">{selected.filename}</h3>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '6px' }}>
                  <span className="drawer-page-chip">SHA-256: {(selected.sha256 || '').slice(0, 16)}…</span>
                  <span className="drawer-page-chip">Agreement: {selected.detector_agreement?.status || 'INSUFFICIENT_SIGNALS'}</span>
                  {selected.synthetic_content_assessment && (
                    <span className="drawer-page-chip">{selected.synthetic_content_assessment}</span>
                  )}
                </div>
              </div>
              <button type="button" className="drawer-close-btn" onClick={() => setSelected(null)}>✕</button>
            </header>

            {/* Interactive Drawer Tabs */}
            <div style={{ display: 'flex', gap: '6px', padding: '10px 18px', borderBottom: '1px solid var(--rule)', flexWrap: 'wrap' }}>
              {[
                ['overview', '📊 Detectors & Why Flagged'],
                ['visual', '🖼️ Visual Analysis'],
                ['crops', '🔲 Multi-Crop & Scale'],
                ['camera', '📷 Camera & Trace'],
                ['custody', '⛓ Chain of Custody'],
                ['review', '⚖️ Human Review'],
              ].map(([id, lbl]) => (
                <button
                  key={id}
                  type="button"
                  className={drawerTab === id ? 'btn-primary' : 'btn-secondary'}
                  style={{ fontSize: '0.78rem', padding: '5px 10px' }}
                  onClick={() => setDrawerTab(id)}
                >
                  {lbl}
                </button>
              ))}
            </div>

            <div className="doc-split-drawer-body">
              {drawerTab === 'visual' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  {selected.visual_localization?.executed && selected.visual_localization?.preview_b64 ? (
                    <>
                      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between' }}>
                        <div style={{ display: 'flex', gap: '6px' }}>
                          {[['original', 'Original'], ['overlay', 'Overlay'], ['side', 'Side-by-Side']].map(([m, lbl]) => (
                            <button key={m} type="button" className={visualMode === m ? 'btn-primary' : 'btn-secondary'} style={{ fontSize: '0.75rem', padding: '4px 10px' }} onClick={() => setVisualMode(m)}>{lbl}</button>
                          ))}
                        </div>
                        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                          <button type="button" className={visualSignal === 'SPECTRAL' ? 'btn-primary' : 'btn-secondary'} style={{ fontSize: '0.75rem', padding: '4px 10px' }} onClick={() => setVisualSignal('SPECTRAL')}>Spectral</button>
                          {selected.manipulation_analysis?.ela_heatmap_b64 && (
                            <button type="button" className={visualSignal === 'ELA' ? 'btn-primary' : 'btn-secondary'} style={{ fontSize: '0.75rem', padding: '4px 10px' }} onClick={() => setVisualSignal('ELA')}>ELA Residual</button>
                          )}
                          <label style={{ fontSize: '0.74rem', display: 'flex', alignItems: 'center', gap: '4px' }}>
                            Opacity
                            <input type="range" min="0" max="1" step="0.05" value={overlayOpacity} onChange={(e) => setOverlayOpacity(parseFloat(e.target.value))} style={{ width: '70px' }} />
                          </label>
                          <label style={{ fontSize: '0.74rem', display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
                            <input type="checkbox" checked={showBorders} onChange={(e) => setShowBorders(e.target.checked)} /> Borders
                          </label>
                        </div>
                      </div>

                      <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'flex-start' }}>
                        {visualMode === 'side' && (
                          <img src={`data:image/jpeg;base64,${selected.visual_localization.preview_b64}`} alt="Original Evidence" style={{ width: '260px', borderRadius: '8px', border: '1px solid var(--rule)' }} />
                        )}
                        <div style={{ position: 'relative', display: 'inline-block', maxWidth: '340px', width: '100%' }}>
                          <img
                            src={visualSignal === 'ELA' && selected.manipulation_analysis?.ela_heatmap_b64
                              ? `data:image/jpeg;base64,${selected.manipulation_analysis.ela_heatmap_b64}`
                              : `data:image/jpeg;base64,${selected.visual_localization.preview_b64}`}
                            alt="Forensic Visual Analysis"
                            style={{ width: '100%', display: 'block', borderRadius: '8px', border: '1px solid var(--rule)' }}
                          />
                          {visualMode !== 'original' && visualSignal === 'SPECTRAL' && (selected.visual_localization.regions || []).map((rg) => {
                            const bg = rg.signal_band === 'ELEVATED' ? `rgba(220,38,38,${overlayOpacity})` : rg.signal_band === 'MODERATE' ? `rgba(245,158,11,${overlayOpacity})` : `rgba(16,185,129,${overlayOpacity * 0.45})`
                            const isSel = selectedRegion?.region_id === rg.region_id
                            return (
                              <button
                                key={rg.region_id}
                                type="button"
                                onClick={() => setSelectedRegion(rg)}
                                title={`${rg.region_id}: ${rg.signal_band} (${rg.normalized_score})`}
                                style={{
                                  position: 'absolute',
                                  left: `${rg.normalized_x * 100}%`,
                                  top: `${rg.normalized_y * 100}%`,
                                  width: `${rg.normalized_width * 100}%`,
                                  height: `${rg.normalized_height * 100}%`,
                                  background: bg,
                                  border: isSel ? '2px solid #fff' : showBorders ? '1px solid rgba(255,255,255,0.35)' : 'none',
                                  cursor: 'pointer',
                                  padding: 0,
                                }}
                              />
                            )
                          })}
                        </div>

                        <div style={{ flex: 1, minWidth: '220px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                          <div className="drawer-reason-card">
                            <strong>Top Forensic Regions ({selected.visual_localization.grid})</strong>
                            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '6px' }}>
                              {(selected.visual_localization.top_regions || []).map((tr) => (
                                <button key={tr.region_id} type="button" className="source-inspect-btn" onClick={() => setSelectedRegion((selected.visual_localization.regions || []).find((x) => x.region_id === tr.region_id))}>
                                  {tr.region_id} · {tr.signal_band}
                                </button>
                              ))}
                            </div>
                          </div>
                          {selectedRegion && (
                            <div className="drawer-reason-card">
                              <strong>Region {selectedRegion.region_id}</strong>
                              <div style={{ fontSize: '0.78rem', marginTop: '4px' }}>
                                <div>Signal: <strong>{selectedRegion.signal_band}</strong> (Score: {selectedRegion.normalized_score})</div>
                                <div>Detector: {selectedRegion.detector} · Reliability: {selectedRegion.reliability}</div>
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                      <div style={{ fontSize: '0.72rem', color: 'var(--ink-muted)' }}>
                        ⚠ Highlighted regions indicate stronger forensic signals and do not by themselves prove that those pixels were AI-generated or manipulated.
                      </div>
                    </>
                  ) : (
                    <div className="drawer-reason-card">Visual forensic overlay is unavailable for this file type.</div>
                  )}
                </div>
              )}

              {drawerTab === 'overview' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  <ScoreMeter
                    title="Primary Synthetic Detector (Pretrained ML)"
                    subtitle={selected.pretrained_ml_signal?.executed ? `${selected.pretrained_ml_signal.model} (ONNX Runtime)` : 'Not executed in Standard Mode'}
                    executed={selected.pretrained_ml_signal?.executed}
                    rawScore={selected.pretrained_ml_signal?.raw_score}
                    signal={selected.pretrained_ml_signal?.signal}
                  />
                  <ScoreMeter
                    title="Secondary Forensic Heuristic (Spectral)"
                    subtitle={selected.pixel_synthetic_signal?.model || 'numpy-spectral-forensic-v1'}
                    executed={selected.pixel_synthetic_signal?.executed}
                    rawScore={selected.pixel_synthetic_signal?.raw_score}
                    signal={selected.pixel_synthetic_signal?.signal}
                  />
                  <ScoreMeter
                    title="Manipulation / Recompression Analysis"
                    subtitle={(selected.manipulation_analysis?.methods || []).join(', ') || 'ELA + EXIF software check'}
                    executed={selected.manipulation_analysis?.executed}
                    rawScore={null}
                    signal={selected.manipulation_analysis?.signal}
                  />
                  {selected.reasons?.length > 0 && (
                    <div className="drawer-reason-card">
                      <strong>Why Was This Flagged?</strong>
                      <ul style={{ margin: '6px 0 0 16px', padding: 0 }}>
                        {selected.reasons.map((r, i) => <li key={i}>{r}</li>)}
                      </ul>
                    </div>
                  )}
                  <div className="drawer-reason-card">
                    <strong>Limitations & Legal Notice</strong>
                    <ul style={{ margin: '6px 0 0 16px', padding: 0, fontSize: '0.78rem' }}>
                      {(selected.limitations || []).map((l, i) => <li key={i}>{l}</li>)}
                    </ul>
                  </div>
                </div>
              )}

              {drawerTab === 'crops' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                  {selected.multi_crop_analysis?.executed ? (
                    <div>
                      <strong>Multi-Crop Consistency: {selected.multi_crop_analysis.crop_consistency}</strong>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '8px', marginTop: '8px' }}>
                        {(selected.multi_crop_analysis.crops || []).map((c) => (
                          <div key={c.crop} style={{ padding: '8px', borderRadius: '8px', border: '1px solid var(--rule)', fontSize: '0.78rem' }}>
                            <div style={{ fontWeight: 600, marginBottom: '4px' }}>{c.crop}</div>
                            <SignalPill signal={c.signal} />
                            {c.raw_score != null && <div style={{ fontSize: '0.7rem', color: 'var(--ink-muted)', marginTop: '4px' }}>Score: {c.raw_score}</div>}
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="drawer-reason-card">Multi-crop analysis was skipped by the Adaptive Forensic Router (early-stopped on clear low-risk global agreement).</div>
                  )}
                  {selected.multi_scale_analysis?.executed && (
                    <div className="drawer-reason-card">
                      <strong>Multi-Scale Consistency: {selected.multi_scale_analysis.scale_consistency}</strong>
                      <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginTop: '8px' }}>
                        {(selected.multi_scale_analysis.scales || []).map((s) => (
                          <SignalPill key={s.scale_px} label={`${s.scale_px}px`} signal={s.signal} />
                        ))}
                      </div>
                    </div>
                  )}
                  {selected.regional_synthetic_map?.executed && (
                    <div className="drawer-reason-card">
                      <strong>3×3 Regional Synthetic-Signal Map</strong>
                      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '6px', marginTop: '8px', maxWidth: '320px' }}>
                        {(selected.regional_synthetic_map.tiles || []).map((t, i) => (
                          <div key={i} style={{ padding: '6px', borderRadius: '6px', border: '1px solid var(--rule)', textAlign: 'center', fontSize: '0.72rem' }}>
                            <SignalPill signal={t.signal} />
                            <div style={{ color: 'var(--ink-muted)', marginTop: '2px' }}>{t.raw_score}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {selected.manipulation_analysis?.ela_heatmap_b64 && (
                    <div className="drawer-reason-card">
                      <strong>ELA Recompression Residual Preview</strong>
                      <div style={{ marginTop: '8px' }}>
                        <img
                          src={`data:image/jpeg;base64,${selected.manipulation_analysis.ela_heatmap_b64}`}
                          alt="ELA Residual Preview"
                          style={{ width: '180px', height: '180px', objectFit: 'cover', borderRadius: '8px', border: '1px solid var(--rule)' }}
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {drawerTab === 'camera' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {selected.camera_origin_analysis?.executed ? (
                    <div className="drawer-reason-card">
                      <strong>Camera-Origin Forensic Indicators ({selected.camera_origin_analysis.overall_camera_origin_support})</strong>
                      <div style={{ fontSize: '0.8rem', marginTop: '6px' }}>
                        <div>CFA: {selected.camera_origin_analysis.cfa?.status} · Noise: {selected.camera_origin_analysis.noise_consistency?.status} · EXIF Camera: {selected.camera_origin_analysis.exif_camera_info?.status}</div>
                        <div style={{ fontSize: '0.72rem', color: 'var(--ink-muted)', marginTop: '4px' }}>{selected.camera_origin_analysis.disclaimer}</div>
                      </div>
                    </div>
                  ) : (
                    <div className="drawer-reason-card">Camera-origin analysis is only applicable to image files.</div>
                  )}
                  <div className="drawer-reason-card">
                    <strong>Adaptive Router Stages Executed</strong>
                    <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '6px' }}>
                      {(selected.adaptive_router_stages || ['GLOBAL']).map((st) => (
                        <span key={st} className="drawer-page-chip">✓ {st}</span>
                      ))}
                    </div>
                  </div>
                  {selected.source_fingerprint && (
                    <div className="drawer-reason-card">
                      <strong>Source & Provenance Fingerprinting</strong>
                      <div style={{ fontSize: '0.8rem', marginTop: '6px', display: 'flex', flexDirection: 'column', gap: '3px' }}>
                        <div>Possible Generator Family: <strong>{selected.source_fingerprint.possible_generator_family}</strong> ({selected.source_fingerprint.attribution_level})</div>
                        {selected.source_fingerprint.workflow_tool && <div>Workflow Tool: <strong>{selected.source_fingerprint.workflow_tool}</strong></div>}
                        {selected.source_fingerprint.editing_software && <div>Editing Software: <strong>{selected.source_fingerprint.editing_software}</strong></div>}
                        <div>Source Consistency: <strong>{selected.source_fingerprint.source_consistency}</strong> · Reliability: <strong>{selected.source_fingerprint.reliability}</strong></div>
                        {selected.source_fingerprint.conflicting_signals?.length > 0 && (
                          <div style={{ color: '#f87171', fontSize: '0.75rem' }}>⚠ {selected.source_fingerprint.conflicting_signals.join(' ')}</div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {drawerTab === 'custody' && (
                <div className="drawer-reason-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
                    <strong>Append-Only Chain of Custody</strong>
                    <button
                      type="button"
                      className="source-inspect-btn"
                      onClick={async () => {
                        const url = caseId
                          ? `${API_BASE}/cases/${caseId}/evidence/${selected.evidence_id}/audit-report/json`
                          : `${API_BASE}/evidence/${selected.evidence_id}/audit-report/json`
                        const res = await apiFetch(url, { method: 'POST' })
                        const data = await res.json()
                        if (res.ok) {
                          const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
                          const downloadUrl = URL.createObjectURL(blob)
                          const a = document.createElement('a')
                          a.href = downloadUrl
                          a.download = `evidence-audit-${selected.evidence_id}.json`
                          a.click()
                          URL.revokeObjectURL(downloadUrl)
                        }
                      }}
                    >
                      ↓ Export JSON Audit Report
                    </button>
                    <button
                      type="button"
                      className="source-inspect-btn"
                      onClick={async () => {
                        const url = caseId
                          ? `${API_BASE}/cases/${caseId}/evidence/${selected.evidence_id}/audit-report/pdf`
                          : `${API_BASE}/evidence/${selected.evidence_id}/audit-report/pdf`
                        const res = await apiFetch(url, { method: 'POST' })
                        if (!res.ok) return
                        const blob = await res.blob()
                        const downloadUrl = URL.createObjectURL(blob)
                        const a = document.createElement('a')
                        a.href = downloadUrl
                        a.download = `evidence-audit-${selected.evidence_id}.pdf`
                        a.click()
                        URL.revokeObjectURL(downloadUrl)
                      }}
                    >
                      ↓ Export PDF Audit Report
                    </button>
                  </div>
                  {custodyEvents.length === 0 ? (
                    <p style={{ fontSize: '0.8rem', color: 'var(--ink-muted)' }}>No custody events recorded for this evidence.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '8px' }}>
                      {custodyEvents.map((ev) => (
                        <div key={ev.event_id} style={{ padding: '8px', borderRadius: '6px', borderBottom: '1px solid var(--rule)', fontSize: '0.78rem' }}>
                          <strong>{ev.event_type}</strong>
                          <div style={{ color: 'var(--ink-muted)', marginTop: '2px' }}>{ev.timestamp} · actor: {ev.actor_id}</div>
                          {ev.details && <div style={{ marginTop: '3px' }}>{JSON.stringify(ev.details)}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {drawerTab === 'review' && (
                <div className="drawer-reason-card">
                  <strong>Human Review Decision (Final Layer)</strong>
                  <textarea
                    rows={3}
                    placeholder="Add reviewer notes…"
                    value={reviewNote}
                    onChange={(e) => setReviewNote(e.target.value)}
                    style={{ width: '100%', marginTop: '8px', padding: '8px', borderRadius: '6px', border: '1px solid var(--rule)', background: 'var(--surface)', color: 'var(--ink)' }}
                  />
                  <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '8px' }}>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'MARK_REVIEWED')}>✓ Mark Reviewed</button>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'CONFIRM_CONCERN')}>⚠ Confirm Concern</button>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'DISMISS_CONCERN')}>Dismiss Concern</button>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'REQUEST_EXTERNAL_FORENSIC_REVIEW')}>🔬 Request External Forensic Review</button>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'ACCEPT_FOR_ANALYSIS')}>✓ Accept for Analysis</button>
                    <button type="button" className="source-inspect-btn" disabled={savingReview} onClick={() => submitReview(selected.evidence_id, 'EXCLUDE_FROM_ANALYSIS')}>✕ Exclude from Analysis</button>
                  </div>
                  {reviewSavedMsg && <div style={{ color: '#34d399', fontSize: '0.8rem', marginTop: '8px' }}>{reviewSavedMsg}</div>}
                  <div style={{ fontSize: '0.72rem', color: 'var(--ink-muted)', marginTop: '6px' }}>
                    Note: Accept/Exclude are internal workflow statuses, not legal admissibility findings.
                  </div>
                  {Array.isArray(selected.reviews) && selected.reviews.length > 0 && (
                    <div style={{ marginTop: '12px', borderTop: '1px solid var(--rule)', paddingTop: '8px' }}>
                      <strong style={{ fontSize: '0.8rem' }}>Review History ({selected.reviews.length})</strong>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginTop: '6px' }}>
                        {selected.reviews.map((rv) => (
                          <div key={rv.id} style={{ fontSize: '0.76rem', padding: '6px 8px', borderRadius: '6px', background: 'rgba(255,255,255,0.03)' }}>
                            <strong>{rv.action}</strong> {rv.note ? `— ${rv.note}` : ''}
                            <div style={{ fontSize: '0.68rem', color: 'var(--ink-muted)' }}>{rv.created_at}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  )
}
