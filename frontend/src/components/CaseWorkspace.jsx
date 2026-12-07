import { useEffect, useMemo, useRef, useState } from 'react'
import { apiFetch } from '../lib/auth.js'
import { renderMarkdown } from '../lib/safeHtml.js'
import Evidence from './Evidence.jsx'
import EvidenceGraph from './EvidenceGraph.jsx'
import CaseTimeline from './CaseTimeline.jsx'
import ContradictionsView from './ContradictionsView.jsx'
import SourceEvidencePanel from './SourceEvidencePanel.jsx'
import EvidenceGapsView from './EvidenceGapsView.jsx'
import EvidenceMatrixView from './EvidenceMatrixView.jsx'
import EvidenceAuthenticityView from './EvidenceAuthenticityView.jsx'
import CaseTransitionsView from './CaseTransitionsView.jsx'
import IntelligenceChangesView from './IntelligenceChangesView.jsx'

const A = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8080'

const NAV = [
  ['overview', 'Overview', '⌂'],
  ['documents', 'Documents', '▤'],
  ['ask', 'Ask LEXAI', '✦'],
  ['evidence_graph', 'Evidence Graph', '🕸️'],
  ['evidence_matrix', 'Evidence Matrix', '⊞'],
  ['evidence_integrity', 'Evidence Integrity', '🛡️'],
  ['evidence_gaps', 'Evidence Gaps', '⊘'],
  ['timeline', 'Timeline', '◷'],
  ['evidence', 'Evidence Board', '◇'],
  ['contradictions', 'Contradictions', '⚠'],
  ['transitions', 'BNS ↔ IPC', '⚖'],
  ['changes', 'Changes', '⟳'],
  ['issues', 'Issue Map', '⌘'],
  ['arguments', 'Arguments', '⚖'],
  ['research', 'Research Notes', '♡'],
  ['moot', 'Moot Court', '🏛'],
  ['brief', 'Case Brief', '▣'],
  ['settings', 'Settings', '⚙'],
]

const GROUPS = [
  ['CASE', ['overview', 'documents', 'ask']],
  ['INTELLIGENCE', ['evidence_graph', 'evidence_matrix', 'evidence_integrity', 'evidence_gaps', 'timeline', 'evidence', 'contradictions', 'transitions', 'changes', 'issues']],
  ['ADVOCACY', ['arguments', 'moot']],
  ['WORK PRODUCT', ['research', 'brief']],
  ['', ['settings']],
]

function label(k) {
  return NAV.find((x) => x[0] === k)?.[1] || k
}

function src(x) {
  const f = x.source_file || x.source_a || x.source_b
  const p = x.page || x.page_a || x.page_b
  return f ? `${f}${p ? ` · p.${p}` : ''}` : ''
}

function friendly(e) {
  const m = e?.message || String(e || 'Something went wrong.')
  if (/429|rate limit|too many/i.test(m)) return 'AI provider is temporarily busy. Your case data is safe; please retry shortly.'
  if (/422|validation/i.test(m)) return 'Please complete the required field before continuing.'
  if (/502|provider/i.test(m)) return 'The AI provider could not complete this analysis. Your case data is safe.'
  if (/503|corpus|not enabled|not deployed/i.test(m)) return 'Case-only analysis is active. Add case PDFs to run evidence verification.'
  if (/network|failed to fetch|cannot reach/i.test(m)) return 'Network error. Check your connection and try again.'
  return m
}

function Toast({ toast, onClose }) {
  if (!toast) return null
  return (
    <div className={`lex-toast ${toast.type || 'success'}`}>
      <span>{toast.type === 'error' ? '!' : toast.type === 'info' ? '…' : '✓'}</span>
      <div>{toast.text}</div>
      <button onClick={onClose}>×</button>
    </div>
  )
}

function SectionTitle({ eyebrow, title, children }) {
  return (
    <div className="workspace-section-title">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h3>{title}</h3>
      </div>
      {children}
    </div>
  )
}

function PrivateEvidenceVerification({ verification, onOpen }) {
  const v = verification?.verification_type === 'private_evidence' ? verification : verification?.private_evidence
  if (!v) return null
  const claims = v.claims || []
  return (
    <section className="private-verification">
      <div className="private-verification-head">
        <div>
          <span className="eyebrow">PRIVATE EVIDENCE VERIFICATION</span>
          <h3>Claim-level source verification</h3>
        </div>
        <span className="evidence-strength-pill">
          {v.overview?.supported || 0} supported · {v.overview?.disputed || 0} disputed
        </span>
      </div>
      {!claims.length ? (
        <p className="muted">No material claims were extracted for verification.</p>
      ) : (
        <div className="private-claim-list">
          {claims.map((c, i) => (
            <article className={`private-claim ${c.status}`} key={i}>
              <div className="private-claim-top">
                <b>
                  {c.status === 'supported' ? '✓' : c.status === 'partially_supported' ? '◐' : '!'} {c.status.replaceAll('_', ' ').toUpperCase()}
                </b>
                <span>Evidence strength: {c.evidence_strength}</span>
              </div>
              <p className="private-claim-text">{c.claim}</p>
              <div className="private-attribution">
                <strong>{c.attribution?.label || 'Attribution'}</strong>
                <p>{c.attribution?.reason}</p>
              </div>
              {c.corroborated && <div className="verification-good">✓ Corroborated across multiple uploaded documents</div>}
              {c.contradicted && <div className="verification-warn">⚠ Conflicting evidence detected in retrieved sources</div>}
              <div className="private-source-list">
                {(c.sources || []).map((x, j) => (
                  <div className="private-verify-source" key={j}>
                    <div>
                      <b>{x.source_file}{x.page ? ` · p.${x.page}` : ''}</b>
                      <small>{x.case_role?.replaceAll('_', ' ') || 'CASE EVIDENCE'} · support {Math.round((x.support_score || 0) * 100)}%</small>
                    </div>
                    <p>{x.passage}</p>
                    <button className="source-link" onClick={() => onOpen?.(x.source_file)}>View source →</button>
                  </div>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

function UploadedJudgmentVerification({ verification, sources, answer, question }) {
  const j = verification?.verification_type === 'judgment' ? verification?.judgment : verification?.judgment
  if (!j) return null
  return (
    <section className="uploaded-judgment-verification">
      <div className="private-verification-head">
        <div>
          <span className="eyebrow">JUDGMENT CITATION VERIFICATION</span>
          <h3>Uploaded judgment · court-aware verification</h3>
        </div>
        <span className="evidence-strength-pill">Private upload · judgment policy</span>
      </div>
      <Evidence entry={{ verification: j, sources: sources || [], not_found: false, answer: answer || '', question: question || '' }} />
    </section>
  )
}

export default function CaseWorkspace({
  activeCase,
  capabilities = {},
  onCaseChanged,
  onBack,
  onDeleteCase,
  initialTab = 'overview',
  initialQuestion = '',
  initialMode = null,
}) {
  const globalCorpusAvailable = capabilities.global_judgment_corpus === true
  const [tab, setTab] = useState(initialTab || 'overview')
  const [docs, setDocs] = useState([])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [q, setQ] = useState(initialQuestion || '')
  const [mode, setMode] = useState('case')
  const [analysisMode, setAnalysisMode] = useState('fast') // 'fast' | 'deep'
  const [streamingAsk, setStreamingAsk] = useState(false)
  const [out, setOut] = useState(null)
  const [notes, setNotes] = useState([])
  const [side, setSide] = useState('defence')
  const [issue, setIssue] = useState('')
  const [uploading, setUploading] = useState(false)
  const [intel, setIntel] = useState(null)
  const [intelStatus, setIntelStatus] = useState('missing')
  const [intelUpdated, setIntelUpdated] = useState(null)
  const [intelError, setIntelError] = useState('')
  const [toast, setToast] = useState(null)
  const [viewer, setViewer] = useState(null)
  const [viewerUrl, setViewerUrl] = useState(null)
  const [viewerPage, setViewerPage] = useState(1)
  const [activeSource, setActiveSource] = useState(null)
  const [deleteConfirm, setDeleteConfirm] = useState(false)
  const [deleteText, setDeleteText] = useState('')
  const [evidenceFilter, setEvidenceFilter] = useState('all')
  const [issueMap, setIssueMap] = useState(null)
  const [issueMapStatus, setIssueMapStatus] = useState('missing')
  const [analysisStage, setAnalysisStage] = useState('')
  const [analysisProgress, setAnalysisProgress] = useState(null) // { stage, stage_label, progress_pct, status }

  const input = useRef()
  const askAbortRef = useRef(null)
  const pollAbortRef = useRef(null)
  const activeJobIdRef = useRef(null)
  const analysisRunningRef = useRef(false)

  const req = async (u, o) => {
    const ctrl = new AbortController()
    const tid = setTimeout(() => ctrl.abort(), 120000)
    let r
    try {
      r = await apiFetch(A + u, { ...o, signal: ctrl.signal })
    } catch (err) {
      clearTimeout(tid)
      if (err?.name === 'AbortError') throw Error('Request timed out (the server is taking too long). Please retry.')
      throw Error(`Cannot reach LEXAI at ${A}. Check that the backend is running.`)
    }
    clearTimeout(tid)
    let d = {}
    const ct = r.headers.get('content-type') || ''
    if (ct.includes('application/json')) {
      try {
        d = await r.json()
      } catch {}
    }
    if (!r.ok) throw Error(typeof d.detail === 'string' ? d.detail : `Request failed (${r.status})`)
    return d
  }

  const load = async () => {
    const [d, n, i, m] = await Promise.all([
      req(`/cases/${activeCase.id}/documents`),
      req(`/cases/${activeCase.id}/notes`),
      req(`/cases/${activeCase.id}/intelligence`),
      req(`/cases/${activeCase.id}/issue-map`).catch(() => ({ status: 'missing' })),
    ])
    setDocs(d.documents || [])
    setNotes(n.notes || [])
    setIntel(i.intelligence || null)
    setIntelStatus(i.status || 'missing')
    setIntelUpdated(i.updated_at || null)
    setIssueMap(m.issue_map || null)
    setIssueMapStatus(m.status || 'missing')
    return { documents: d.documents || [], intelStatus: i.status || 'missing' }
  }

  useEffect(() => {
    setTab(initialTab || 'overview')
    if (initialQuestion) setQ(initialQuestion)
    setOut(null)
    setIntelError('')
    pollAbortRef.current?.abort()
    activeJobIdRef.current = null
    analysisRunningRef.current = false
    let cancelled = false
    load()
      .then((res) => {
        if (cancelled) return
        const docsCount = res?.documents?.length || 0
        const st = res?.intelStatus || 'missing'
        if (docsCount > 0 && (st === 'missing' || st === 'stale') && !analysisRunningRef.current) {
          setTimeout(() => {
            if (!cancelled && !analysisRunningRef.current) analyzeCase()
          }, 400)
        }
      })
      .catch((e) => !cancelled && setMsg(friendly(e)))
    return () => {
      cancelled = true
      pollAbortRef.current?.abort()
    }
  }, [activeCase?.id, initialTab])

  useEffect(() => {
    return () => {
      if (viewerUrl) URL.revokeObjectURL(viewerUrl)
      askAbortRef.current?.abort()
      pollAbortRef.current?.abort()
    }
  }, [viewerUrl])

  // Smart polling for background document processing (only runs while any doc is still indexing)
  useEffect(() => {
    if (!activeCase?.id) return
    const pendingStatuses = new Set(['uploaded', 'queued', 'extracting', 'chunking', 'embedding', 'indexing'])
    const hasPending = docs.some((d) => pendingStatuses.has((d.processing_status || '').toLowerCase()))
    if (!hasPending) return
    const tid = setInterval(async () => {
      try {
        const d = await req(`/cases/${activeCase.id}/documents`)
        setDocs(d.documents || [])
      } catch {}
    }, 2000)
    return () => clearInterval(tid)
  }, [activeCase?.id, docs])

  const askCaseStream = async () => {
    const question = q.trim()
    if (question.length < 3) return
    askAbortRef.current?.abort()
    const ctrl = new AbortController()
    askAbortRef.current = ctrl
    setBusy(true)
    setStreamingAsk(true)
    setMsg('')
    setOut({ answer: '', sources: [], verification: null, mode, analysis_mode: analysisMode, timings: null })

    try {
      const r = await apiFetch(`${A}/cases/${activeCase.id}/query/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question,
          mode,
          top_k: analysisMode === 'deep' ? 6 : 4,
          verify: true,
          analysis_mode: analysisMode,
        }),
        signal: ctrl.signal,
      })
      if (!r.ok || !r.body) {
        // Fallback to non-streaming endpoint
        const fallback = await post(`/cases/${activeCase.id}/query`, {
          question,
          mode,
          top_k: analysisMode === 'deep' ? 6 : 4,
          verify: true,
          analysis_mode: analysisMode,
        })
        setOut(fallback)
        return
      }

      const reader = r.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let currentEvent = 'message'

      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''
        for (const rawLine of lines) {
          const line = rawLine.trimEnd()
          if (line.startsWith('event:')) {
            currentEvent = line.slice(6).trim()
          } else if (line.startsWith('data:')) {
            const rawJson = line.slice(5).trim()
            if (!rawJson) continue
            try {
              const payload = JSON.parse(rawJson)
              if (currentEvent === 'sources') {
                setOut((prev) => ({ ...(prev || {}), sources: payload.sources || [], analysis_mode: payload.analysis_mode }))
              } else if (currentEvent === 'token') {
                setOut((prev) => ({ ...(prev || {}), answer: (prev?.answer || '') + (payload.token || '') }))
              } else if (currentEvent === 'verification') {
                setOut((prev) => ({ ...(prev || {}), verification: payload.verification }))
              } else if (currentEvent === 'done') {
                setOut((prev) => ({
                  ...(prev || {}),
                  answer: payload.answer ?? prev?.answer ?? '',
                  timings: payload.timings || prev?.timings,
                  analysis_mode: payload.analysis_mode || prev?.analysis_mode,
                }))
              } else if (currentEvent === 'error') {
                throw Error(payload.error || 'Streaming query failed.')
              }
            } catch (parseErr) {
              if (currentEvent === 'error') throw parseErr
            }
          }
        }
      }
    } catch (e) {
      if (e?.name !== 'AbortError') {
        setMsg(friendly(e))
        setToast({ type: 'error', text: friendly(e) })
      }
    } finally {
      setBusy(false)
      setStreamingAsk(false)
    }
  }

  const post = async (u, body) =>
    req(u, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    })

  const run = async (fn) => {
    setBusy(true)
    setMsg('')
    try {
      await fn()
    } catch (e) {
      setMsg(friendly(e))
      setToast({ type: 'error', text: friendly(e) })
    } finally {
      setBusy(false)
      setAnalysisStage('')
      setAnalysisProgress(null)
    }
  }

  const counts = useMemo(
    () => ({
      timeline: intel?.timeline?.length || 0,
      evidence: intel?.evidence?.length || 0,
      contradictions: intel?.contradictions?.length || 0,
      issues: intel?.legal_issues?.length || 0,
    }),
    [intel]
  )

  if (!activeCase) return null

  const analyzeCase = () => {
    if (analysisRunningRef.current) return Promise.resolve()
    analysisRunningRef.current = true
    pollAbortRef.current?.abort()
    const pollCtrl = new AbortController()
    pollAbortRef.current = pollCtrl
    const targetCaseId = activeCase.id

    return run(async () => {
      setIntelError('')
      setAnalysisStage('Waking analysis service…')
      setAnalysisProgress({ stage: 'queued', stage_label: 'Queued', progress_pct: 5, status: 'queued' })
      setToast({
        type: 'info',
        text: 'Starting Case Intelligence… Your existing analysis will stay visible until the update succeeds.',
      })
      try {
        await apiFetch(`${A}/health`, { signal: pollCtrl.signal })
      } catch {}
      const started = await post(`/cases/${targetCaseId}/intelligence/analyze`)
      const jobId = started.job_id
      if (!jobId) throw Error('The server did not create an analysis job. Please retry.')
      activeJobIdRef.current = jobId

      const deadline = Date.now() + 180000
      let finalJob = null
      let consecutiveNetErrors = 0

      while (Date.now() < deadline) {
        if (pollCtrl.signal.aborted || activeJobIdRef.current !== jobId) return
        await new Promise((r) => setTimeout(r, 2200))
        if (pollCtrl.signal.aborted || activeJobIdRef.current !== jobId) return

        let res
        try {
          res = await apiFetch(`${A}/cases/${targetCaseId}/intelligence/status/${jobId}`, { signal: pollCtrl.signal })
          consecutiveNetErrors = 0
        } catch (netErr) {
          if (netErr?.name === 'AbortError') return
          consecutiveNetErrors += 1
          if (consecutiveNetErrors >= 3) {
            throw Error('Lost connection while checking analysis progress. Please retry.')
          }
          await new Promise((r) => setTimeout(r, 1500 * consecutiveNetErrors))
          continue
        }

        if (res.status === 401 || res.status === 403) {
          throw Error('Session expired or unauthorized. Please sign in again.')
        }
        if (res.status === 404) {
          // Worker may have restarted after persisting to Supabase; check authoritative endpoint once
          const savedIntel = await req(`/cases/${targetCaseId}/intelligence`).catch(() => null)
          if (savedIntel && savedIntel.status === 'ready' && savedIntel.intelligence) {
            finalJob = { status: 'completed', result: savedIntel }
            break
          }
          throw Error('Analysis job was interrupted (server restarted). Please retry.')
        }

        const j = await res.json().catch(() => ({}))
        if (!res.ok) {
          throw Error(typeof j.detail === 'string' ? j.detail : `Status check failed (${res.status})`)
        }

        setAnalysisStage(j.stage_label || j.message || j.stage || 'Analyzing case…')
        setAnalysisProgress({
          stage: j.stage || 'processing',
          stage_label: j.stage_label || j.message || 'Analyzing…',
          progress_pct: j.progress_pct ?? null,
          status: j.status,
        })

        if (j.status === 'completed') {
          finalJob = j
          break
        }
        if (j.status === 'failed') {
          throw Error(j.error?.message || j.message || 'Case Intelligence could not be completed.')
        }
      }

      if (pollCtrl.signal.aborted || activeJobIdRef.current !== jobId) return
      if (!finalJob) throw Error('Case analysis timed out. Please retry shortly.')

      let d = finalJob.result || {}
      if (!d.intelligence) {
        d = await req(`/cases/${targetCaseId}/intelligence`)
      }
      setIntel(d.intelligence || null)
      setIntelStatus(d.status || 'ready')
      setIntelUpdated(d.updated_at || Date.now() / 1000)
      setIntelError('')
      const warnings = d.warnings || d.intelligence?._generation?.warnings || []
      setToast({
        type: warnings.length ? 'info' : 'success',
        text: warnings.length
          ? 'Case Intelligence completed with a warning: ' + warnings[0]
          : 'Case Intelligence ready. Evidence Graph, Timeline, Contradictions and Brief are synchronized.',
      })
    }).catch((err) => {
      const emsg = friendly(err)
      setIntelError(emsg)
    }).finally(() => {
      analysisRunningRef.current = false
      setAnalysisStage('')
      setAnalysisProgress(null)
    })
  }

  const buildIssueMap = () =>
    run(async () => {
      setToast({
        type: 'info',
        text: globalCorpusAvailable
          ? 'Linking case issues to evidence and judgment authorities…'
          : 'Mapping case issues to private evidence…',
      })
      const d = await post(`/cases/${activeCase.id}/issue-map/build`)
      setIssueMap(d.issue_map || null)
      setIssueMapStatus('ready')
      setToast({
        type: 'success',
        text: globalCorpusAvailable
          ? 'Issue Map ready: case evidence is linked to supporting and contrary authorities.'
          : 'Private Issue Map ready. Global authority mapping is disabled in this deployment.',
      })
    })

  const openPdf = async (d, page = 1) => {
    try {
      const targetPage = Math.max(1, Number(page) || 1)
      setToast({ type: 'info', text: `Opening ${d.name}${targetPage > 1 ? ` (Page ${targetPage})` : ''}…` })
      const r = await apiFetch(`${A}/cases/${activeCase.id}/documents/${d.id}/file`)
      if (!r.ok) throw Error('Could not open this PDF.')
      const blob = await r.blob()
      if (viewerUrl) URL.revokeObjectURL(viewerUrl)
      const url = URL.createObjectURL(blob)
      setViewer(d)
      setViewerPage(targetPage)
      setViewerUrl(url)
      setToast(null)
    } catch (e) {
      setToast({ type: 'error', text: friendly(e) })
    }
  }

  const openSourceFinding = (sourceObj) => {
    if (!sourceObj) return
    setActiveSource(sourceObj)
  }

  const upload = async (e) => {
    const chosen = [...e.target.files]
    if (!chosen.length) return
    setUploading(true)
    setMsg('')
    try {
      const f = new FormData()
      chosen.forEach((x) => f.append('files', x))
      await req(`/cases/${activeCase.id}/documents`, { method: 'POST', body: f })
      await load()
      await onCaseChanged?.()
      setToast({
        type: 'success',
        text: `Added ${chosen.length} private PDF${chosen.length === 1 ? '' : 's'}. Automatically running Case Intelligence…`,
      })
      setTab('overview')
      setTimeout(() => {
        analyzeCase()
      }, 400)
    } catch (err) {
      setToast({ type: 'error', text: friendly(err) })
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const render = (o) => (
    <div className="intel-grid">
      {Object.entries(o || {})
        .filter(([k]) => !['retrieval_sources', 'case_sources'].includes(k))
        .map(([k, v]) => (
          <div className="intel-row" key={k}>
            <b>{k.replaceAll('_', ' ')}</b>
            <div>
              {Array.isArray(v) ? (
                v.map((x, i) => (
                  <div className="intel-item" key={i}>
                    {typeof x === 'object'
                      ? Object.entries(x).map(([a, b]) => (
                          <p key={a}>
                            <strong>{a.replaceAll('_', ' ')}:</strong> {String(b ?? '—')}
                          </p>
                        ))
                      : String(x)}
                  </div>
                ))
              ) : typeof v === 'object' ? (
                JSON.stringify(v)
              ) : (
                String(v ?? '—')
              )}
            </div>
          </div>
        ))}
    </div>
  )

  const exportExecutiveBrief = () => {
    if (!activeCase) return
    const win = window.open('', '_blank')
    if (!win) {
      setToast({ type: 'error', text: 'Popup blocked. Please allow popups to export the brief.' })
      return
    }

    const title = activeCase.title || 'Case Brief'
    const dateStr = new Date().toLocaleDateString('en-IN', {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })
    const summary = intel?.summary || 'No summary generated yet.'
    const parties = intel?.parties || []
    const facts = intel?.important_facts || []
    const issues = intel?.legal_issues || []
    const timeline = intel?.timeline || []
    const evidence = intel?.evidence || []
    const contradictions = intel?.contradictions || []

    const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Executive Brief — ${title}</title>
  <style>
    @page { size: A4; margin: 20mm; }
    body { font-family: 'Times New Roman', Times, serif, system-ui; color: #111827; line-height: 1.5; margin: 0; padding: 24px; background: #fff; }
    .header-bar { border-bottom: 2px solid #111827; padding-bottom: 12px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: flex-end; }
    .court-title { font-size: 20px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; margin: 0; }
    .court-sub { font-size: 11px; color: #4b5563; text-transform: uppercase; letter-spacing: 0.08em; margin-top: 4px; }
    .brief-meta { font-size: 12px; text-align: right; color: #374151; }
    .case-title { font-size: 18px; font-weight: 700; margin: 16px 0 8px; color: #0f172a; }
    .section { margin-bottom: 22px; page-break-inside: avoid; }
    .section-head { font-size: 13px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: #1e293b; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; margin-bottom: 10px; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 8px; }
    th, td { border: 1px solid #d1d5db; padding: 6px 10px; text-align: left; vertical-align: top; }
    th { background: #f8fafc; font-weight: 700; color: #334155; }
    .severity-high { color: #dc2626; font-weight: 700; }
    .severity-medium { color: #d97706; font-weight: 700; }
    .severity-low { color: #2563eb; font-weight: 700; }
    .print-actions { position: fixed; top: 16px; right: 16px; display: flex; gap: 10px; background: #fff; padding: 8px 12px; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.15); border: 1px solid #cbd5e1; z-index: 1000; }
    .btn-print { background: #1e293b; color: #fff; border: none; padding: 8px 16px; font-size: 13px; font-weight: 600; border-radius: 6px; cursor: pointer; }
    .footer-stamp { margin-top: 40px; padding-top: 16px; border-top: 1px dashed #94a3b8; display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: #64748b; }
    @media print { .print-actions { display: none; } body { padding: 0; } }
  </style>
</head>
<body>
  <div class="print-actions">
    <button class="btn-print" onclick="window.print()">🖨️ Print / Save as PDF</button>
  </div>
  <div class="header-bar">
    <div>
      <h1 class="court-title">EXECUTIVE JUDICIAL DOSSIER</h1>
      <div class="court-sub">AI-Powered Smart Courtroom · Formal Advocate Brief</div>
    </div>
    <div class="brief-meta">
      <strong>Date Generated:</strong> ${dateStr}<br />
      <strong>Matter Scope:</strong> Private Confidential Dossier
    </div>
  </div>
  <div class="case-title">${title}</div>
  <p style="font-size: 12px; color: #4b5563; margin-top: 0;">${activeCase.description || ''}</p>
  <div class="section">
    <div class="section-head">1. Executive Matter Synopsis</div>
    <p style="font-size: 13px; text-align: justify; margin: 6px 0;">${summary}</p>
  </div>
  ${parties.length > 0 ? `
  <div class="section">
    <div class="section-head">2. Parties & Roles</div>
    <table>
      <thead><tr><th>Name</th><th>Role</th><th>Source Document</th></tr></thead>
      <tbody>
        ${parties.map(p => `<tr><td><b>${p.name || '-'}</b></td><td>${p.role || '-'}</td><td>${p.source_file || '-'} ${p.page ? `(p. ${p.page})` : ''}</td></tr>`).join('')}
      </tbody>
    </table>
  </div>` : ''}
  ${facts.length > 0 ? `
  <div class="section">
    <div class="section-head">3. Material Facts Grounded in Record</div>
    <ul style="font-size: 12px; padding-left: 20px; margin: 6px 0;">
      ${facts.map(f => `<li style="margin-bottom: 4px;">${f.fact || f} ${f.source_file ? `<span style="color: #6b7280;">(${f.source_file}${f.page ? `, p. ${f.page}` : ''})</span>` : ''}</li>`).join('')}
    </ul>
  </div>` : ''}
  ${issues.length > 0 ? `
  <div class="section">
    <div class="section-head">4. Key Legal Issues & Statutory Bases</div>
    <ul style="font-size: 12px; padding-left: 20px; margin: 6px 0;">
      ${issues.map(iss => `<li style="margin-bottom: 6px;"><b>${iss.issue || iss}</b> ${iss.basis ? `<br/><span style="color:#4b5563;">Statutory Basis: ${iss.basis}</span>` : ''}</li>`).join('')}
    </ul>
  </div>` : ''}
  ${timeline.length > 0 ? `
  <div class="section">
    <div class="section-head">5. Chronological Case Timeline</div>
    <table>
      <thead><tr><th>Date</th><th>Milestone Event</th><th>Exhibit Grounding</th></tr></thead>
      <tbody>
        ${timeline.map(t => `<tr><td style="white-space: nowrap;"><b>${t.date || '-'}</b></td><td>${t.event || '-'}</td><td>${t.source_file || '-'} ${t.page ? `(p. ${t.page})` : ''}</td></tr>`).join('')}
      </tbody>
    </table>
  </div>` : ''}
  ${contradictions.length > 0 ? `
  <div class="section">
    <div class="section-head">6. Evidentiary Contradictions & Discrepancies</div>
    <table>
      <thead><tr><th>Issue / Topic</th><th>Statement A</th><th>Statement B</th><th>Severity</th></tr></thead>
      <tbody>
        ${contradictions.map(c => `<tr>
          <td><b>${c.issue || '-'}</b><br/><small style="color:#64748b;">${c.explanation || ''}</small></td>
          <td>"${c.statement_a || ''}"<br/><small style="color:#64748b;">${c.source_a || ''} ${c.page_a ? `(p. ${c.page_a})` : ''}</small></td>
          <td>"${c.statement_b || ''}"<br/><small style="color:#64748b;">${c.source_b || ''} ${c.page_b ? `(p. ${c.page_b})` : ''}</small></td>
          <td><span class="severity-${(c.severity || 'medium').toLowerCase()}">${(c.severity || 'Medium').toUpperCase()}</span></td>
        </tr>`).join('')}
      </tbody>
    </table>
  </div>` : ''}
  ${evidence.length > 0 ? `
  <div class="section">
    <div class="section-head">7. Extracted Exhibits & Evidence Items</div>
    <table>
      <thead><tr><th>Exhibit Label</th><th>Category</th><th>Supports</th><th>Caveat / Condition</th></tr></thead>
      <tbody>
        ${evidence.map(e => `<tr><td><b>${e.label || '-'}</b></td><td>${e.type || '-'}</td><td>${e.supports || '-'}</td><td>${e.caveat || '-'}</td></tr>`).join('')}
      </tbody>
    </table>
  </div>` : ''}
  <div class="footer-stamp">
    <div>
      <b>Counsel Certification:</b> Certified accurate and strictly grounded against uploaded evidence records.<br />
      <b>AI-Powered Smart Courtroom</b>
    </div>
    <div style="text-align: right;">
      © 2026 Krishna Mittal. All Rights Reserved.
    </div>
  </div>
</body>
</html>`

    win.document.write(html)
    win.document.close()
  }

  return (
    <section className="case-workspace-v3 page-enter">
      <Toast toast={toast} onClose={() => setToast(null)} />
      <input ref={input} hidden multiple type="file" accept=".pdf,application/pdf" onChange={upload} />

      <header className="case-v3-head">
        <div>
          <button className="back-link" onClick={onBack}>
            ← My Cases
          </button>
          <span className="eyebrow">PRIVATE CASE WORKSPACE</span>
          <h1>{activeCase.title}</h1>
          <p>{activeCase.description || 'Private evidence, grounded research and courtroom intelligence.'}</p>
        </div>
        <div className="case-head-actions">
          <span className={`intel-badge ${intelStatus}`}>
            {intelStatus === 'ready'
              ? '✓ Intelligence ready'
              : intelStatus === 'stale'
              ? '↻ Analysis outdated'
              : '○ Not analyzed'}
          </span>
          <button
            type="button"
            className="btn-secondary btn-export-brief"
            onClick={exportExecutiveBrief}
            title="Generate court-ready printable Executive Case Brief"
          >
            📥 Export Brief
          </button>
          <button className="btn-primary" disabled={uploading} onClick={() => input.current?.click()}>
            {uploading ? 'Uploading…' : '＋ Add PDFs'}
          </button>
        </div>
      </header>

      {msg && (
        <div className="case-message case-message-error">
          {msg}
          <button onClick={() => setMsg('')}>×</button>
        </div>
      )}

      <div className="case-v3-layout">
        {/* Navigation Sidebar */}
        <aside className="case-nav" aria-label="Case workspace navigation">
          {GROUPS.map(([g, ids]) => (
            <div className="case-nav-group" key={g || 'settings'}>
              {g && <span>{g}</span>}
              {ids.map((id) => {
                const n = NAV.find((x) => x[0] === id)
                return (
                  <button
                    key={id}
                    className={tab === id ? 'active' : ''}
                    onClick={() => {
                      setTab(id)
                      setOut(null)
                    }}
                  >
                    <i>{n[2]}</i>
                    {n[1]}
                    {id === 'contradictions' && counts.contradictions > 0 ? (
                      <em>{counts.contradictions}</em>
                    ) : null}
                  </button>
                )
              })}
            </div>
          ))}
        </aside>

        {/* Main Content Pane */}
        <main className="case-v3-main">
          {/* 1. OVERVIEW */}
          {tab === 'overview' && (
            <>
              <div className="intel-hero">
                <div>
                  <span className="eyebrow">CASE INTELLIGENCE</span>
                  <h2>
                    {intelStatus === 'ready'
                      ? intel?._incomplete_structured_analysis
                        ? 'Case summary ready · structured sections need review'
                        : 'Your case is mapped and ready'
                      : 'Analyze once. Reuse everywhere.'}
                  </h2>
                  <p>
                    {intelStatus === 'ready'
                      ? intel?._incomplete_structured_analysis
                        ? 'LEXAI recovered the case summary, but Timeline, Evidence or Legal Issues could not be reliably structured. Re-analyze after checking the source PDFs.'
                        : 'LEXAI has structured the material facts, timeline, evidence and conflicts from your private case sources.'
                      : 'One coordinated analysis populates Overview, Timeline, Evidence, Contradictions and Case Brief without repeated LLM calls.'}
                  </p>
                </div>
                <button
                  className="btn-primary btn-glow"
                  disabled={busy || !docs.length}
                  onClick={analyzeCase}
                >
                  {busy ? analysisStage || 'Analyzing case…' : intelStatus === 'ready' ? '↻ Re-analyze Case' : '✦ Analyze Case'}
                </button>

                {/* Real-time job progress panel */}
                {busy && analysisProgress && (
                  <div className="job-progress-panel" style={{
                    marginTop: '1rem',
                    padding: '1rem',
                    borderRadius: '10px',
                    background: 'var(--surface)',
                    border: '1px solid var(--rule)',
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                      <span style={{ fontWeight: 600, fontSize: '0.85rem', color: 'var(--gold)' }}>CASE PROCESSING</span>
                      {analysisProgress.progress_pct != null && (
                        <span style={{ fontSize: '0.8rem', color: 'var(--ink)', opacity: 0.7 }}>
                          {analysisProgress.progress_pct}%
                        </span>
                      )}
                    </div>

                    {/* Stage steps */}
                    {[
                      { key: 'preparing_documents',  label: 'Document Preparation' },
                      { key: 'extracting_text',       label: 'Text Extraction' },
                      { key: 'chunking_embeddings',   label: 'Chunking & Embeddings' },
                      { key: 'retrieving_context',    label: 'Context Retrieval' },
                      { key: 'generating_analysis',   label: 'AI Analysis' },
                      { key: 'normalizing',           label: 'Validation' },
                    ].map((s) => {
                      const stages = ['preparing_documents','extracting_text','chunking_embeddings','retrieving_context','generating_analysis','normalizing','completed']
                      const curIdx = stages.indexOf(analysisProgress.stage)
                      const stepIdx = stages.indexOf(s.key)
                      const isDone = curIdx > stepIdx
                      const isActive = curIdx === stepIdx
                      return (
                        <div key={s.key} style={{
                          display: 'flex', alignItems: 'center', gap: '0.6rem',
                          padding: '0.3rem 0',
                          borderBottom: '1px solid var(--rule)',
                          opacity: isDone ? 1 : isActive ? 1 : 0.4,
                        }}>
                          <span style={{ fontSize: '1rem', width: '1.2rem', textAlign: 'center' }}>
                            {isDone ? '✓' : isActive ? '●' : '○'}
                          </span>
                          <span style={{
                            fontSize: '0.82rem',
                            fontWeight: isActive ? 600 : 400,
                            color: isDone ? 'var(--gold)' : isActive ? 'var(--ink)' : 'var(--ink)',
                          }}>
                            {s.label}
                          </span>
                        </div>
                      )
                    })}

                    {/* Progress bar */}
                    {analysisProgress.progress_pct != null && (
                      <div style={{
                        marginTop: '0.75rem', height: '4px',
                        background: 'var(--rule)', borderRadius: '2px', overflow: 'hidden'
                      }}>
                        <div style={{
                          width: `${analysisProgress.progress_pct}%`,
                          height: '100%',
                          background: 'var(--gold)',
                          transition: 'width 0.5s ease',
                          borderRadius: '2px',
                        }} />
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="metric-grid">
                <div>
                  <strong>{docs.length}</strong>
                  <span>Private documents</span>
                </div>
                <div style={{ cursor: 'pointer' }} onClick={() => setTab('timeline')}>
                  <strong>{counts.timeline}</strong>
                  <span>Timeline events</span>
                </div>
                <div style={{ cursor: 'pointer' }} onClick={() => setTab('evidence')}>
                  <strong>{counts.evidence}</strong>
                  <span>Evidence items</span>
                </div>
                <div
                  className={counts.contradictions ? 'metric-alert' : ''}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setTab('contradictions')}
                >
                  <strong>{counts.contradictions}</strong>
                  <span>Conflicts detected</span>
                </div>
              </div>

              {intelStatus === 'stale' && (
                <div className="stale-banner">
                  ⚠ Documents changed since the last analysis. Update Case Intelligence before relying on cached findings.
                </div>
              )}

              {intelStatus === 'ready' && (
                <div className="overview-grid">
                  <section className="overview-card wide">
                    <span className="eyebrow">EXECUTIVE SUMMARY</span>
                    <p className="summary-copy">{intel?.summary || 'No summary extracted.'}</p>
                  </section>
                  <section className="overview-card">
                    <span className="eyebrow">KEY LEGAL ISSUES</span>
                    {(intel?.legal_issues || []).slice(0, 5).map((x, i) => (
                      <button key={i} onClick={() => setTab('arguments')} className="issue-row">
                        <span>{i + 1}</span>
                        {x.issue || String(x)}
                      </button>
                    ))}
                  </section>
                  <section className="overview-card">
                    <span className="eyebrow">INTELLIGENCE MODULES</span>
                    <button className="finding-neutral" onClick={() => setTab('evidence_graph')}>
                      🕸️ Evidence & Claim Graph <b>Explore →</b>
                    </button>
                    <button className="finding-neutral" onClick={() => setTab('timeline')}>
                      ◷ {counts.timeline} Chronological Milestones <b>View →</b>
                    </button>
                    {counts.contradictions ? (
                      <button className="finding-alert" onClick={() => setTab('contradictions')}>
                        ⚠ {counts.contradictions} Potential Contradiction{counts.contradictions === 1 ? '' : 's'} <b>Review →</b>
                      </button>
                    ) : (
                      <button className="finding-neutral" onClick={() => setTab('contradictions')}>
                        ⚡ Cross-Document Contradiction Detector <b>Inspect →</b>
                      </button>
                    )}
                  </section>
                </div>
              )}

              {!docs.length && (
                <div className="empty-workspace">
                  <div>📄</div>
                  <h3>Add case documents to begin</h3>
                  <p>Upload an FIR, charge sheet, witness statement, order or evidence report.</p>
                  <button className="btn-primary" onClick={() => input.current?.click()}>
                    Add Private PDFs
                  </button>
                </div>
              )}
            </>
          )}

          {/* 2. DOCUMENTS */}
          {tab === 'documents' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE MATERIAL" title="Private Documents">
                <button className="btn-primary" onClick={() => input.current?.click()}>
                  ＋ Add PDFs
                </button>
              </SectionTitle>
              <p className="muted">
                Uploaded judgments and case documents are securely indexed for citation verification and intelligence analysis.
              </p>
              {!docs.length ? (
                <div className="empty-workspace">
                  <div>📄</div>
                  <h3>No private PDFs yet</h3>
                  <p>Add source material to build a private hybrid index.</p>
                </div>
              ) : (
                <div className="document-grid">
                  {docs.map((d) => {
                    const st = (d.processing_status || 'ready').toLowerCase()
                    const isReady = st === 'ready'
                    const isFailed = st === 'failed'
                    const statusText = isReady
                      ? `✓ Ready (${d.page_count || '?'}p · ${d.chunk_count || '?'} passages)`
                      : isFailed
                      ? `✕ Failed: ${d.processing_error || 'Processing error'}`
                      : `⏳ ${d.stage_label || 'Processing…'}${d.progress_pct != null ? ` (${d.progress_pct}%)` : ''}`
                    return (
                    <article className="document-card" key={d.id}>
                      <div className="doc-icon">PDF</div>
                      <div className="doc-body">
                        <h4>{d.name}</h4>
                        <p>{(d.size_bytes / 1048576).toFixed(2)} MB · Private case source</p>
                        <span className={`status-pill ${isReady ? 'indexed' : isFailed ? 'failed' : 'processing'}`}>
                          {statusText}
                        </span>
                      </div>
                      <div className="doc-actions">
                        {isFailed && (
                          <button
                            className="btn-quiet"
                            onClick={() =>
                              run(async () => {
                                await post(`/cases/${activeCase.id}/documents/${d.id}/retry`)
                                await load()
                                setToast({ type: 'info', text: `Retrying processing for ${d.name}…` })
                              })
                            }
                          >
                            ↻ Retry
                          </button>
                        )}
                        <button className="btn-quiet" onClick={() => openPdf(d)}>
                          View
                        </button>
                        <button
                          className="btn-quiet danger-text"
                          onClick={() =>
                            run(async () => {
                              await req(`/cases/${activeCase.id}/documents/${d.id}`, { method: 'DELETE' })
                              await load()
                              setToast({ type: 'success', text: `Removed ${d.name}. Case Intelligence now needs an update.` })
                            })
                          }
                        >
                          Remove
                        </button>
                      </div>
                    </article>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {/* 3. ASK LEXAI */}
          {tab === 'ask' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="GROUNDED RESEARCH" title="Ask LEXAI" />
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                <div className="scope-switch" style={{ marginBottom: 0 }}>
                  {(globalCorpusAvailable
                    ? [
                        ['case', 'Case Documents'],
                        ['global', 'Judgments'],
                        ['both', 'Both'],
                      ]
                    : [['case', 'Case Documents']]
                  ).map(([v, l]) => (
                    <button key={v} className={mode === v ? 'active' : ''} onClick={() => setMode(v)}>
                      {l}
                    </button>
                  ))}
                </div>
                <div className="scope-switch" style={{ marginBottom: 0 }} title="Fast Mode optimizes for low latency; Deep Analysis runs broader retrieval & full citation cross-checking.">
                  <button
                    type="button"
                    className={analysisMode === 'fast' ? 'active' : ''}
                    onClick={() => setAnalysisMode('fast')}
                  >
                    ⚡ Fast Mode
                  </button>
                  <button
                    type="button"
                    className={analysisMode === 'deep' ? 'active' : ''}
                    onClick={() => setAnalysisMode('deep')}
                  >
                    🔬 Deep Analysis
                  </button>
                </div>
              </div>
              <div className="case-ask-box">
                <textarea
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Ask about facts, evidence, witnesses, legal issues or precedent…"
                />
                <button
                  className="btn-primary"
                  disabled={q.trim().length < 3 || busy}
                  onClick={askCaseStream}
                >
                  {streamingAsk ? 'Streaming…' : busy ? 'Researching…' : analysisMode === 'deep' ? 'Run Deep Analysis →' : 'Ask Fast →'}
                </button>
              </div>
              {out && (
                <div className="grounded-result page-enter">
                  <div className="result-head">
                    <div>
                      <span className="eyebrow">
                        LEXAI ANALYSIS · {out.analysis_mode === 'deep' ? 'DEEP LEGAL ANALYSIS' : 'FAST MODE'}
                        {out.timings?.cache_hit ? ' · ⚡ CACHED' : out.timings?.total_ms ? ` · ⏱ ${(out.timings.total_ms / 1000).toFixed(2)}s` : ''}
                      </span>
                      <h3>Grounded answer</h3>
                    </div>
                    <button
                      className="btn-quiet"
                      onClick={() =>
                        run(async () => {
                          await post(`/cases/${activeCase.id}/notes`, {
                            title: q,
                            content: out.answer,
                            kind: 'ai-research',
                          })
                          await load()
                          setToast({ type: 'success', text: 'Research saved to this case.' })
                        })
                      }
                    >
                      ♡ Save to Case
                    </button>
                  </div>
                  <div className="case-answer-box">
                    <div className="answer-content markdown-body" dangerouslySetInnerHTML={{ __html: renderMarkdown(out.answer) }} />
                  </div>
                  <div className="source-stack">
                    {out.sources?.map((s, i) => (
                      <article className={`source-card ${s.scope === 'private' ? 'private' : ''}`} key={i}>
                        <b>{s.scope === 'private' ? '🔒 CASE EVIDENCE' : '⚖ LEGAL AUTHORITY'}</b>
                        <h4>
                          {s.source_file}
                          {s.page ? ` · p.${s.page}` : ''}
                        </h4>
                        <p>{s.text}</p>
                      </article>
                    ))}
                  </div>
                  {(out.verification?.verification_type === 'judgment' || out.verification?.judgment) && (
                    <UploadedJudgmentVerification
                      verification={out.verification}
                      sources={out.sources}
                      answer={out.answer}
                      question={q}
                    />
                  )}
                  <PrivateEvidenceVerification
                    verification={out.verification}
                    onOpen={(name) => {
                      const d = docs.find((d) => d.name === name)
                      if (d) openPdf(d)
                    }}
                  />
                </div>
              )}
            </div>
          )}

          {/* 4. FEATURE 1: LEGAL EVIDENCE & CLAIM GRAPH */}
          {tab === 'evidence_graph' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Legal Evidence & Claim Graph" />
              <EvidenceGraph
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
                onOpenDocument={(docName, page, node) => {
                  if (node) {
                    openSourceFinding({
                      document_name: docName || node.source_document,
                      page_number: page || node.page,
                      passage: node.passage,
                      confidence: node.confidence,
                      linked_finding: node.label,
                    })
                    return
                  }
                  const d = docs.find((doc) => doc.name === docName)
                  if (d) openPdf(d, page || 1)
                }}
              />
            </div>
          )}

          {/* EVIDENCE INTEGRITY */}
          {tab === 'evidence_integrity' && (
            <section className="tab-panel active">
              <SectionTitle eyebrow="STAGE 1: EVIDENCE TRUST" title="Evidence Authenticity & Integrity" />
              <EvidenceAuthenticityView caseId={activeCaseId} />
            </section>
          )}

          {/* EVIDENCE MATRIX (PHASE 3) */}
          {tab === 'evidence_matrix' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Structured Evidence Matrix" />
              <EvidenceMatrixView
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
                onViewSource={openSourceFinding}
                onJumpToTab={(t) => setTab(t)}
              />
            </div>
          )}

          {/* EVIDENCE GAPS (PHASE 2) */}
          {tab === 'evidence_gaps' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Evidence Gap Analyzer" />
              <EvidenceGapsView
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
                onViewSource={openSourceFinding}
                onJumpToTab={(t) => setTab(t)}
              />
            </div>
          )}

          {/* STATUTORY TRANSITIONS (PHASE 4) */}
          {tab === 'transitions' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="INDIAN LAW TRANSITION ENGINE" title="IPC / CrPC / IEA ↔ BNS / BNSS / BSA" />
              <CaseTransitionsView
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
                onViewSource={openSourceFinding}
              />
            </div>
          )}

          {/* INTELLIGENCE CHANGE TRACKER (PHASE 5) */}
          {tab === 'changes' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="VERSION HISTORY" title="Case Intelligence Change Tracker" />
              <IntelligenceChangesView
                caseId={activeCase.id}
                intelUpdated={intelUpdated}
                analyzing={busy && Boolean(analysisProgress)}
                onViewSource={openSourceFinding}
              />
            </div>
          )}

          {/* 5. FEATURE 4: CASE TIMELINE */}
          {tab === 'timeline' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Chronological Case Timeline & Conflict Tracker">
                {intelStatus !== 'ready' && (
                  <button className="btn-primary" onClick={analyzeCase} disabled={busy}>
                    {busy ? 'Analyzing…' : 'Analyze Case'}
                  </button>
                )}
              </SectionTitle>
              <CaseTimeline
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
              />
            </div>
          )}

          {/* 6. EVIDENCE BOARD */}
          {tab === 'evidence' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Evidence Board" />
              {intelStatus === 'ready' ? (
                <>
                  <div className="evidence-filters">
                    {['all', 'testimonial', 'documentary', 'digital', 'forensic', 'physical'].map((f) => (
                      <button
                        key={f}
                        className={evidenceFilter === f ? 'active' : ''}
                        onClick={() => setEvidenceFilter(f)}
                      >
                        {f[0].toUpperCase() + f.slice(1)}
                      </button>
                    ))}
                  </div>
                  {(intel?.evidence || []).length ? (
                    <div className="evidence-board">
                      {(intel?.evidence || [])
                        .filter((x) => evidenceFilter === 'all' || x.type === evidenceFilter)
                        .map((x, i) => (
                          <article className="evidence-card-v3" key={i}>
                            <div className="evidence-card-head">
                              <span>E-{String(i + 1).padStart(3, '0')}</span>
                              <em>{x.type || 'other'}</em>
                            </div>
                            <h4>{x.label || 'Evidence item'}</h4>
                            <p>{x.summary}</p>
                            <div className="evidence-meta">
                              <span>
                                Supports <b>{x.supports || 'unknown'}</b>
                              </span>
                              {x.caveat && <span className="caveat">⚠ {x.caveat}</span>}
                            </div>
                            <button
                              className="source-link"
                              onClick={() => {
                                const d = docs.find((d) => d.name === x.source_file)
                                if (d) openPdf(d)
                              }}
                            >
                              {src(x)}
                            </button>
                          </article>
                        ))}
                    </div>
                  ) : (
                    <EmptyStructured
                      title="No evidence items extracted"
                      text="The case analysis completed, but no structured evidence items were produced. Re-analyze to retry targeted extraction."
                      onAnalyze={analyzeCase}
                    />
                  )}
                </>
              ) : (
                <EmptyIntel onAnalyze={analyzeCase} />
              )}
            </div>
          )}

          {/* 7. FEATURE 5: CONTRADICTIONS */}
          {tab === 'contradictions' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE INTELLIGENCE" title="Cross-Document Contradiction Detector">
                {intelStatus !== 'ready' && (
                  <button className="btn-primary" onClick={analyzeCase}>
                    Analyze Case
                  </button>
                )}
              </SectionTitle>
              <ContradictionsView
                caseId={activeCase.id}
                intelStatus={intelStatus}
                intelUpdated={intelUpdated}
                intelError={intelError}
                analyzing={busy && Boolean(analysisProgress)}
                analysisProgress={analysisProgress}
                onAnalyze={analyzeCase}
              />
            </div>
          )}

          {/* 8. LEGAL ISSUE MAP */}
          {tab === 'issues' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE → EVIDENCE → LAW" title="Legal Issue Map">
                <button
                  className="btn-primary"
                  disabled={busy || intelStatus !== 'ready'}
                  onClick={buildIssueMap}
                >
                  {busy ? 'Mapping…' : issueMapStatus === 'ready' ? '↻ Refresh Issue Map' : '✦ Build Issue Map'}
                </button>
              </SectionTitle>
              <p className="muted">
                Links each extracted legal issue to private case evidence and retrieved authorities with document/page provenance.
              </p>
              {intelStatus !== 'ready' ? (
                <EmptyIntel onAnalyze={analyzeCase} />
              ) : !(intel?.legal_issues || []).length ? (
                <EmptyStructured
                  title="No legal issues extracted"
                  text="Issue Map needs structured legal issues from Case Intelligence. Re-analyze the case to run targeted issue extraction."
                  onAnalyze={analyzeCase}
                />
              ) : issueMapStatus !== 'ready' ? (
                <div className="empty-workspace">
                  <div>⌘</div>
                  <h3>Build the legal issue map</h3>
                  <p>
                    LEXAI will reuse saved Case Intelligence, preserve document/page provenance, and synthesize supporting or contrary authorities.
                  </p>
                  <button className="btn-primary" onClick={buildIssueMap}>
                    Build Issue Map
                  </button>
                </div>
              ) : (
                <div className="issue-map-grid">
                  {(issueMap?.issues || []).map((x, i) => (
                    <article className="issue-map-card" key={i}>
                      <div className="issue-map-head">
                        <span>ISSUE {i + 1}</span>
                        <h4>{x.issue}</h4>
                        {x.basis && <p>{x.basis}</p>}
                      </div>
                      <div className="issue-map-cols">
                        <section>
                          <b>CASE EVIDENCE</b>
                          {(x.case_evidence || []).length ? (
                            (x.case_evidence || []).map((e, j) => (
                              <div className="map-source" key={j}>
                                <p>{e.text}</p>
                                <button
                                  className="source-link"
                                  onClick={() => {
                                    const d = docs.find((d) => d.name === e.source_file)
                                    if (d) openPdf(d)
                                  }}
                                >
                                  {e.source_file}
                                  {e.page ? ` · p.${e.page}` : ''}
                                </button>
                              </div>
                            ))
                          ) : (
                            <small>No direct evidence link established.</small>
                          )}
                        </section>
                        <section>
                          <b>SUPPORTING AUTHORITIES</b>
                          {(x.supporting_authorities || []).map((a, j) => (
                            <div className="map-authority support" key={j}>
                              <strong>{a.case_name}</strong>
                              <p>{a.reason}</p>
                              <small>
                                {a.source_file}
                                {a.legal_role && ` · ${a.legal_role}`}
                              </small>
                            </div>
                          ))}
                          {!(x.supporting_authorities || []).length && (
                            <small>No supporting authority confidently classified.</small>
                          )}
                        </section>
                        <section>
                          <b>CONTRARY / DISTINGUISHABLE</b>
                          {(x.contrary_authorities || []).map((a, j) => (
                            <div className="map-authority contrary" key={j}>
                              <strong>{a.case_name}</strong>
                              <p>{a.reason}</p>
                              <small>
                                {a.source_file}
                                {a.legal_role && ` · ${a.legal_role}`}
                              </small>
                            </div>
                          ))}
                          {!(x.contrary_authorities || []).length && (
                            <small>No contrary authority confidently classified.</small>
                          )}
                        </section>
                      </div>
                      {(x.related_authorities || []).length > 0 && (
                        <details className="related-authorities">
                          <summary>Related authorities ({x.related_authorities.length})</summary>
                          {x.related_authorities.map((a, j) => (
                            <p key={j}>
                              <b>{a.case_name}</b> — {a.reason}
                            </p>
                          ))}
                        </details>
                      )}
                    </article>
                  ))}
                </div>
              )}
              {issueMap?.disclaimer && <p className="muted">⚠ {issueMap.disclaimer}</p>}
            </div>
          )}

          {/* 9. ARGUMENTS */}
          {tab === 'arguments' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="ADVOCACY" title="Legal Argument Builder" />
              <div className="argument-builder-v3">
                <label>
                  Representing
                  <select value={side} onChange={(e) => setSide(e.target.value)}>
                    <option value="prosecution">Prosecution</option>
                    <option value="defence">Defence</option>
                    <option value="petitioner">Petitioner</option>
                    <option value="respondent">Respondent</option>
                  </select>
                </label>
                <label>
                  Legal issue
                  <input
                    value={issue}
                    onChange={(e) => setIssue(e.target.value)}
                    placeholder="e.g. Reliability of eyewitness testimony"
                  />
                </label>
                <div className="builder-flags">
                  <span>✓ Case evidence</span>
                  <span>✓ Precedent analysis</span>
                  <span>✓ Case intelligence</span>
                </div>
                <button
                  className="btn-primary"
                  disabled={issue.trim().length < 3 || busy}
                  onClick={() =>
                    run(async () =>
                      setOut(
                        await post(`/cases/${activeCase.id}/argument`, {
                          side,
                          issue: issue.trim(),
                        })
                      )
                    )
                  }
                >
                  Build cited argument →
                </button>
              </div>
              {out && render(out)}
            </div>
          )}

          {/* 10. RESEARCH NOTES */}
          {tab === 'research' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="WORK PRODUCT" title="Research Notebook" />
              <div className="notes-grid">
                {notes.length ? (
                  notes.map((n) => (
                    <article className="research-note-v3" key={n.id}>
                      <span>{n.kind}</span>
                      <h4>{n.title}</h4>
                      <p>{n.content}</p>
                      <button
                        className="btn-quiet danger-text"
                        onClick={() =>
                          run(async () => {
                            await req(`/cases/${activeCase.id}/notes/${n.id}`, { method: 'DELETE' })
                            await load()
                            setToast({ type: 'success', text: 'Research note deleted.' })
                          })
                        }
                      >
                        Delete
                      </button>
                    </article>
                  ))
                ) : (
                  <div className="empty-workspace">
                    <div>♡</div>
                    <h3>No saved research yet</h3>
                    <p>Save useful Ask LEXAI answers to build a case notebook.</p>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 11. MOOT COURT */}
          {tab === 'moot' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="ADVOCACY" title="Case-aware Moot Court" />
              <div className="court-mini">
                <div className="bench-mini">
                  ⚖ <b>THE BENCH</b>
                  <small>Case intelligence + relevant authorities</small>
                </div>
                <div className="counsel-row">
                  <span>Petitioner / Prosecution</span>
                  <span>Respondent / Defence</span>
                </div>
              </div>
              <div className="argument-builder-v3">
                <label>
                  Issue / proposition
                  <input
                    value={issue}
                    onChange={(e) => setIssue(e.target.value)}
                    placeholder="Frame the issue the Bench should hear"
                  />
                </label>
                <button
                  className="btn-primary"
                  disabled={issue.trim().length < 3 || busy}
                  onClick={() =>
                    run(async () =>
                      setOut(
                        await post(`/cases/${activeCase.id}/moot-court`, {
                          issue: issue.trim(),
                        })
                      )
                    )
                  }
                >
                  Start case moot →
                </button>
              </div>
              {out && render(out)}
            </div>
          )}

          {/* 12. CASE BRIEF */}
          {tab === 'brief' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="WORK PRODUCT" title="Automatic Case Brief">
                <button
                  className="btn-primary"
                  disabled={intelStatus !== 'ready'}
                  onClick={() => run(async () => setOut(await post(`/cases/${activeCase.id}/brief`)))}
                >
                  Build from saved analysis
                </button>
              </SectionTitle>
              <p className="muted">Rendered from cached Case Intelligence without another analysis call.</p>
              {intelStatus !== 'ready' && <EmptyIntel onAnalyze={analyzeCase} />}
              {out && render(out)}
            </div>
          )}

          {/* 13. SETTINGS */}
          {tab === 'settings' && (
            <div className="case-panel-v3">
              <SectionTitle eyebrow="CASE SETTINGS" title="Workspace controls" />
              <div className="settings-card">
                <h4>Private workspace</h4>
                <p>
                  This workspace is private and isolated to your account. All case PDFs are indexed with end-to-end provenance.
                </p>
              </div>
              <div className="danger-zone">
                <span className="eyebrow">DANGER ZONE</span>
                <h4>Delete this case permanently</h4>
                <p>Deletes private PDFs, the case index, cached intelligence and saved research.</p>
                <button className="btn-danger" onClick={() => setDeleteConfirm(true)}>
                  Delete Case
                </button>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* Reusable Source Traceability Panel */}
      <SourceEvidencePanel
        source={activeSource}
        docs={docs}
        onClose={() => setActiveSource(null)}
        onOpenPdf={(d, page) => openPdf(d, page)}
      />

      {/* PDF Source Viewer Drawer */}
      {viewer && viewerUrl && (
        <div className="pdf-drawer">
          <div className="pdf-drawer-head">
            <div>
              <span className="eyebrow">SOURCE DOCUMENT{viewerPage > 1 ? ` · PAGE ${viewerPage}` : ''}</span>
              <h3>{viewer.name}</h3>
            </div>
            <button
              className="icon-btn"
              onClick={() => {
                URL.revokeObjectURL(viewerUrl)
                setViewer(null)
                setViewerUrl(null)
              }}
            >
              ×
            </button>
          </div>
          <iframe title={viewer.name} src={`${viewerUrl}#page=${viewerPage}`} />
        </div>
      )}

      {/* Delete Confirmation Modal */}
      {deleteConfirm && (
        <div className="modal-backdrop">
          <div className="danger-modal">
            <div className="danger-symbol">!</div>
            <h2>Delete {activeCase.title}?</h2>
            <p>This permanently removes the case, private PDFs, indexes, intelligence cache and notes.</p>
            <label>
              Type <b>DELETE</b> to confirm
              <input autoFocus value={deleteText} onChange={(e) => setDeleteText(e.target.value)} />
            </label>
            <div className="modal-actions">
              <button className="btn-quiet" onClick={() => setDeleteConfirm(false)}>
                Cancel
              </button>
              <button
                className="btn-danger"
                disabled={deleteText !== 'DELETE'}
                onClick={async () => {
                  await onDeleteCase?.()
                  setDeleteConfirm(false)
                }}
              >
                Delete permanently
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function EmptyIntel({ onAnalyze }) {
  return (
    <div className="empty-workspace">
      <div>✦</div>
      <h3>Case Intelligence required</h3>
      <p>Analyze the case once to populate this section without repeated AI calls.</p>
      <button className="btn-primary" onClick={onAnalyze}>
        Analyze Case
      </button>
    </div>
  )
}

function EmptyStructured({ title, text, onAnalyze }) {
  return (
    <div className="empty-workspace">
      <div>○</div>
      <h3>{title}</h3>
      <p>{text}</p>
      <button className="btn-primary" onClick={onAnalyze}>
        Re-analyze Case
      </button>
    </div>
  )
}
