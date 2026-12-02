# DEPLOYMENT GUIDE

## Docker Compose (Local / Staging)
```bash
cp .env.example .env
docker compose up --build
```
- **Backend:** `http://localhost:8080` (`/health`, `/ready`)
- **Frontend:** `http://localhost:80` (or `http://localhost:5173` in Vite dev mode)

## Render / Vercel Production
- **Backend (Render):** Uses root `Dockerfile`; set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `LEXAI_STORAGE_BACKEND=supabase` in Render Environment Variables.
- **Frontend (Vercel):** Uses `frontend/`; set `VITE_API_BASE` to the Render backend URL.
