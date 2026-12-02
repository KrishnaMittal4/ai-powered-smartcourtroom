# SECURITY AUDIT REPORT

- **Secrets:** No secrets committed to source; `.env` excluded in `.gitignore` and `.dockerignore`.
- **Supabase RLS & Service-Role Safety:** `SUPABASE_SERVICE_ROLE_KEY` is backend-only and never exposed to `frontend/` or Vite bundles.
- **Private Case Isolation:** Private user cases are scoped by `user_id` and `case_id` in Supabase; `evaluation_data/` and `evaluation_framework/` are strictly isolated.
- **Uploads & Path Traversal:** Filenames are sanitized; `../../` traversal cannot escape upload directories.
- **Prompt Injection:** Retrieved document text is treated as untrusted data, separated from system instructions.
- **Dependency & Code Scanning:** GitHub CodeQL (`python`, `javascript-typescript`) and Dependabot (`pip`, `npm`, `github-actions`) configured.
- **CORS & Rate Limiting:** Configurable trusted origins and rate-limited expensive endpoints.
