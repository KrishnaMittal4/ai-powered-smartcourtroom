# CI/CD ARCHITECTURE

- **PR & Main CI (`.github/workflows/ci.yml`):** Runs backend unit/regression tests, frontend `npm ci && npm run build`, and `ci_ai_regression.py`.
- **CodeQL (`.github/workflows/codeql.yml`):** Automated static security analysis for Python and JavaScript/TypeScript.
- **Dependabot (`.github/dependabot.yml`):** Weekly dependency PRs for `pip`, `npm`, and `github-actions`.
- **Manual Research Benchmark (`.github/workflows/research_benchmark.yml`):** `workflow_dispatch` workflow for running Phase 3 benchmarks and uploading `SMARTCOURTROOM_RESEARCH_EVALUATION_REPORT.md` as an artifact.
- **Rollback:** Roll back to previous Git tag/commit or previous Docker image; verify Supabase schema compatibility before rolling back migrations.
