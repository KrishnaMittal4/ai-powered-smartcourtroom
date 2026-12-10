-- Backend-only forensic persistence migration. Re-running this file is safe.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS public.evidence_identity (
    evidence_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    case_id TEXT,
    user_id TEXT NOT NULL,
    original_filename TEXT NOT NULL DEFAULT '',
    validated_mime_type TEXT,
    file_size BIGINT NOT NULL DEFAULT 0,
    original_sha256 TEXT NOT NULL,
    upload_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    uploader_id TEXT NOT NULL,
    storage_reference TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.evidence_authenticity_analysis (
    id TEXT PRIMARY KEY,
    evidence_id TEXT NOT NULL,
    case_id TEXT,
    user_id TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    original_sha256 TEXT,
    current_sha256 TEXT,
    source_type TEXT NOT NULL DEFAULT 'CASE_MANAGED',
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

CREATE TABLE IF NOT EXISTS public.evidence_review (
    id TEXT PRIMARY KEY,
    analysis_id TEXT,
    evidence_id TEXT NOT NULL,
    case_id TEXT,
    reviewer_user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT DEFAULT '',
    review_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.evidence_custody_event (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_id TEXT NOT NULL,
    case_id TEXT,
    user_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id TEXT NOT NULL,
    analysis_version TEXT,
    details_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS public.standalone_evidence_analysis (
    id TEXT PRIMARY KEY,
    evidence_id TEXT NOT NULL UNIQUE,
    user_id TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    analysis_version TEXT NOT NULL,
    findings JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.human_correction_dataset (
    id TEXT PRIMARY KEY,
    evidence_id TEXT NOT NULL,
    case_id TEXT,
    ai_assessment TEXT NOT NULL,
    reviewer_action TEXT NOT NULL,
    reason TEXT DEFAULT '',
    analysis_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.audit_report (
    report_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_id TEXT NOT NULL,
    analysis_id TEXT,
    case_id TEXT,
    user_id TEXT NOT NULL,
    report_format TEXT NOT NULL,
    report_sha256 TEXT NOT NULL,
    signing_status TEXT NOT NULL DEFAULT 'UNSIGNED',
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bring existing versions of the forensic tables into line without discarding rows.
ALTER TABLE public.evidence_identity
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'CASE_MANAGED',
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS user_id TEXT,
    ADD COLUMN IF NOT EXISTS original_filename TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS validated_mime_type TEXT,
    ADD COLUMN IF NOT EXISTS file_size BIGINT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS original_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS upload_timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS uploader_id TEXT,
    ADD COLUMN IF NOT EXISTS storage_reference TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE public.evidence_authenticity_analysis
    ADD COLUMN IF NOT EXISTS id TEXT,
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS user_id TEXT,
    ADD COLUMN IF NOT EXISTS sha256 TEXT,
    ADD COLUMN IF NOT EXISTS original_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS current_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'CASE_MANAGED',
    ADD COLUMN IF NOT EXISTS analysis_version TEXT,
    ADD COLUMN IF NOT EXISTS integrity_status TEXT,
    ADD COLUMN IF NOT EXISTS provenance_status TEXT,
    ADD COLUMN IF NOT EXISTS metadata_status TEXT,
    ADD COLUMN IF NOT EXISTS synthetic_signal TEXT,
    ADD COLUMN IF NOT EXISTS manipulation_signal TEXT,
    ADD COLUMN IF NOT EXISTS corroboration_status TEXT,
    ADD COLUMN IF NOT EXISTS timeline_status TEXT,
    ADD COLUMN IF NOT EXISTS overall_review_status TEXT,
    ADD COLUMN IF NOT EXISTS findings JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS limitations JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- Preserve the existing review-to-analysis relationship while changing UUID
-- identifiers to the text representation used by the application schema.
DO $$
DECLARE
    fk RECORD;
BEGIN
    FOR fk IN
        SELECT conname
        FROM pg_constraint
        WHERE contype = 'f'
          AND conrelid = 'public.evidence_review'::regclass
          AND confrelid = 'public.evidence_authenticity_analysis'::regclass
    LOOP
        EXECUTE format('ALTER TABLE public.evidence_review DROP CONSTRAINT %I', fk.conname);
    END LOOP;
END
$$;

ALTER TABLE public.evidence_authenticity_analysis
    ALTER COLUMN id DROP DEFAULT;
ALTER TABLE public.evidence_authenticity_analysis
    ALTER COLUMN id TYPE TEXT USING id::TEXT,
    ALTER COLUMN case_id DROP NOT NULL;

ALTER TABLE public.evidence_review
    ADD COLUMN IF NOT EXISTS id TEXT,
    ADD COLUMN IF NOT EXISTS analysis_id TEXT,
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS reviewer_user_id TEXT,
    ADD COLUMN IF NOT EXISTS action TEXT,
    ADD COLUMN IF NOT EXISTS note TEXT DEFAULT '',
    ADD COLUMN IF NOT EXISTS review_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE public.evidence_review
    ALTER COLUMN id DROP DEFAULT,
    ALTER COLUMN id TYPE TEXT USING id::TEXT,
    ALTER COLUMN analysis_id TYPE TEXT USING analysis_id::TEXT,
    ALTER COLUMN case_id DROP NOT NULL;

ALTER TABLE public.evidence_custody_event
    ADD COLUMN IF NOT EXISTS event_id UUID DEFAULT gen_random_uuid(),
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS user_id TEXT,
    ADD COLUMN IF NOT EXISTS event_type TEXT,
    ADD COLUMN IF NOT EXISTS timestamp TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS actor_id TEXT,
    ADD COLUMN IF NOT EXISTS analysis_version TEXT,
    ADD COLUMN IF NOT EXISTS details_json JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE public.standalone_evidence_analysis
    ADD COLUMN IF NOT EXISTS id TEXT,
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS user_id TEXT,
    ADD COLUMN IF NOT EXISTS sha256 TEXT,
    ADD COLUMN IF NOT EXISTS analysis_version TEXT,
    ADD COLUMN IF NOT EXISTS findings JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE public.human_correction_dataset
    ADD COLUMN IF NOT EXISTS id TEXT,
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS ai_assessment TEXT,
    ADD COLUMN IF NOT EXISTS reviewer_action TEXT,
    ADD COLUMN IF NOT EXISTS reason TEXT DEFAULT '',
    ADD COLUMN IF NOT EXISTS analysis_version TEXT,
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE public.human_correction_dataset
    ALTER COLUMN id DROP DEFAULT;
ALTER TABLE public.human_correction_dataset
    ALTER COLUMN id TYPE TEXT USING id::TEXT,
    ALTER COLUMN case_id DROP NOT NULL;

ALTER TABLE public.audit_report
    ADD COLUMN IF NOT EXISTS report_id UUID DEFAULT gen_random_uuid(),
    ADD COLUMN IF NOT EXISTS evidence_id TEXT,
    ADD COLUMN IF NOT EXISTS analysis_id TEXT,
    ADD COLUMN IF NOT EXISTS case_id TEXT,
    ADD COLUMN IF NOT EXISTS user_id TEXT,
    ADD COLUMN IF NOT EXISTS report_format TEXT,
    ADD COLUMN IF NOT EXISTS report_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS signing_status TEXT NOT NULL DEFAULT 'UNSIGNED',
    ADD COLUMN IF NOT EXISTS generated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_evd_auth_case_evd
    ON public.evidence_authenticity_analysis(case_id, evidence_id, sha256, analysis_version);
CREATE INDEX IF NOT EXISTS idx_evidence_review_owner
    ON public.evidence_review(reviewer_user_id, evidence_id, created_at);
CREATE INDEX IF NOT EXISTS idx_evidence_identity_user_evidence
    ON public.evidence_identity(user_id, evidence_id);
CREATE INDEX IF NOT EXISTS idx_evidence_identity_case
    ON public.evidence_identity(case_id);
CREATE INDEX IF NOT EXISTS idx_evidence_identity_sha
    ON public.evidence_identity(original_sha256);
CREATE INDEX IF NOT EXISTS idx_evd_custody_evidence_time
    ON public.evidence_custody_event(evidence_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_evd_custody_user
    ON public.evidence_custody_event(user_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_standalone_analysis_owner
    ON public.standalone_evidence_analysis(user_id, evidence_id);
CREATE INDEX IF NOT EXISTS idx_audit_report_owner
    ON public.audit_report(user_id, evidence_id, generated_at);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'evidence_review_analysis_id_fkey'
          AND conrelid = 'public.evidence_review'::regclass
    ) THEN
        ALTER TABLE public.evidence_review
            ADD CONSTRAINT evidence_review_analysis_id_fkey
            FOREIGN KEY (analysis_id)
            REFERENCES public.evidence_authenticity_analysis(id)
            ON DELETE CASCADE
            NOT VALID;
    END IF;
END
$$;

ALTER TABLE public.evidence_identity ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_authenticity_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_review ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evidence_custody_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.standalone_evidence_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.human_correction_dataset ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_report ENABLE ROW LEVEL SECURITY;

-- The application uses its own authenticated backend identity and service role.
-- Do not create auth.uid()-based policies over lexai_users UUIDs; direct client
-- access remains denied unless a matching end-user identity model is introduced.
DROP POLICY IF EXISTS "Users manage own evidence identity" ON public.evidence_identity;
DROP POLICY IF EXISTS "Users manage own evidence authenticity" ON public.evidence_authenticity_analysis;
DROP POLICY IF EXISTS "Users manage own evidence reviews" ON public.evidence_review;
DROP POLICY IF EXISTS "Users manage own evidence custody" ON public.evidence_custody_event;
DROP POLICY IF EXISTS "Users manage own standalone evidence" ON public.standalone_evidence_analysis;
DROP POLICY IF EXISTS "Users manage own human corrections" ON public.human_correction_dataset;
DROP POLICY IF EXISTS "Users manage own audit reports" ON public.audit_report;
