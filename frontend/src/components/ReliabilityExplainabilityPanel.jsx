export default function ReliabilityExplainabilityPanel({ reliability }) {
  if (!reliability) return null

  const claims = reliability.claims || []
  const counts = reliability.claim_counts || {}
  const cit = reliability.citations_v2 || {}

  return (
    <section
      aria-label="Answer Reliability and Explainability"
      style={{
        marginTop: 14,
        padding: 14,
        borderRadius: 10,
        background: 'rgba(15, 23, 42, 0.7)',
        border: '1px solid rgba(56, 189, 248, 0.25)',
        color: '#e2e8f0',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, marginBottom: 10 }}>
        <div>
          <div style={{ fontSize: 11, fontWeight: 700, color: '#38bdf8', letterSpacing: 1 }}>
            EVIDENCE &amp; RELIABILITY SUMMARY
          </div>
          <div style={{ fontSize: 13, color: '#94a3b8' }}>
            Evidence Coverage: <strong style={{ color: '#f8fafc' }}>{reliability.evidence_coverage_pct ?? 0}%</strong>
            {' · '}Supported: {counts.SUPPORTED ?? 0}
            {' · '}Partial: {counts.PARTIALLY_SUPPORTED ?? 0}
            {' · '}Unsupported: {counts.UNSUPPORTED ?? 0}
            {' · '}Contradicted: {counts.CONTRADICTED ?? 0}
            {' · '}Verified Citations: {cit.verified_citations_count ?? 0}/{cit.total_cited_claims ?? 0}
          </div>
        </div>
        {reliability.provenance_completeness_pct !== undefined && (
          <div style={{ fontSize: 12, color: '#94a3b8' }}>
            Provenance Completeness: <strong>{reliability.provenance_completeness_pct}%</strong>
          </div>
        )}
      </div>

      {reliability.insufficient_evidence_triggered && (
        <div style={{ padding: 10, borderRadius: 8, background: 'rgba(245, 158, 11, 0.15)', border: '1px solid rgba(245, 158, 11, 0.4)', fontSize: 13, marginBottom: 10 }}>
          {reliability.refusal_message}
        </div>
      )}

      {claims.length > 0 && (
        <div style={{ display: 'grid', gap: 8 }}>
          {claims.map((c) => (
            <div key={c.claim_id} style={{ padding: 10, borderRadius: 8, background: 'rgba(255,255,255,0.03)', fontSize: 13 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                <strong>{c.claim_text}</strong>
                <span style={{ fontSize: 11, fontWeight: 700, color: c.verification_status === 'SUPPORTED' ? '#4ade80' : c.verification_status === 'CONTRADICTED' ? '#f87171' : '#fbbf24' }}>
                  {c.verification_status}
                </span>
              </div>
              <div style={{ fontSize: 12, color: '#94a3b8', marginTop: 4 }}>
                Role: {c.passage_role || 'uncertain'}
                {c.supporting_citations?.length ? ` · Source: ${c.supporting_citations.join(', ')}` : ''}
                {c.page_numbers?.length ? ` (Page ${c.page_numbers.join(', ')})` : ''}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
