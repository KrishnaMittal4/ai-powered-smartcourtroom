-- Backward-compatible Supabase migration for Evidence Authenticity & Human Review
CREATE TABLE IF NOT EXISTS evidence_authenticity_analysis (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    analysis_version TEXT NOT NULL,
    integrity_status TEXT NOT NULL,
    provenance_status TEXT NOT NULL,
    metadata_status TEXT NOT NULL,
    synthetic_signal TEXT NOT NULL,
    manipulation_signal TEXT NOT NULL,
    corroboration_status TEXT NOT NULL,
    timeline_status TEXT NOT NULL,
    overall_review_status TEXT NOT NULL,
    findings JSONB NOT NULL DEFAULT '{}'::jsonb,
    limitations JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_evd_auth_case_evd
    ON evidence_authenticity_analysis(case_id, evidence_id, sha256, analysis_version);

ALTER TABLE evidence_authenticity_analysis ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users manage own evidence authenticity"
    ON evidence_authenticity_analysis
    FOR ALL
    USING (auth.uid()::text = user_id)
    WITH CHECK (auth.uid()::text = user_id);

CREATE TABLE IF NOT EXISTS evidence_review (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    analysis_id UUID REFERENCES evidence_authenticity_analysis(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    reviewer_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE evidence_review ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users manage own evidence reviews"
    ON evidence_review
    FOR ALL
    USING (auth.uid()::text = reviewer_user_id)
    WITH CHECK (auth.uid()::text = reviewer_user_id);
