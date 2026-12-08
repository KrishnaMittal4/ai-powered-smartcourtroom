from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_forensic_migration_creates_all_required_tables_with_nullable_case_ids():
    sql = (ROOT / "supabase_evidence_authenticity_migration.sql").read_text(encoding="utf-8").lower()

    tables = (
        "evidence_identity",
        "evidence_authenticity_analysis",
        "evidence_review",
        "evidence_custody_event",
        "standalone_evidence_analysis",
        "human_correction_dataset",
        "audit_report",
    )
    for table in tables:
        assert f"create table if not exists public.{table}" in sql
        assert f"alter table public.{table} enable row level security" in sql

    assert "case_id text not null" not in sql
    assert "alter column case_id drop not null" in sql
    assert "alter column analysis_id type text using analysis_id::text" in sql
    assert "foreign key (analysis_id)" in sql
    assert "not valid" in sql
    assert 'drop policy if exists "users manage own human corrections"' in sql
    assert 'drop policy if exists "users manage own audit reports"' in sql
    assert "create policy" not in sql


def test_manual_migration_artifact_matches_reviewed_migration():
    migration = (ROOT / "supabase_evidence_authenticity_migration.sql").read_text(encoding="utf-8")
    ready = (ROOT / "READY_TO_APPLY_SUPABASE_MIGRATION.sql").read_text(encoding="utf-8")
    assert ready == migration
