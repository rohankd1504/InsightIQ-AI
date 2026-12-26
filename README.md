# InsightIQ AI

**InsightIQ AI** is a unified, AI-powered data analytics and machine learning web platform that takes users from raw dataset upload to automated preprocessing, exploratory data analysis, interactive visualizations, ML model comparison, SHAP explainability, and natural-language AI interpretation—all in one interface.

## Live Demo

- **Web App (Vercel):** [https://insight-iq-ai-two.vercel.app](https://insight-iq-ai-two.vercel.app)
- **API Health (Render + Neon PostgreSQL):** [https://insightiq-ai-api-mijk.onrender.com/api/health](https://insightiq-ai-api-mijk.onrender.com/api/health)
- **Source Code:** [github.com/rohankd1504/InsightIQ-AI](https://github.com/rohankd1504/InsightIQ-AI)

> *Note: Hosted on free-tier infrastructure (Render Free sleeps when idle — the first request may take 30–60s to wake up).*

## Author

- **Rohan Dagade** — [GitHub](https://github.com/rohankd1504)

## Problem → Solution Mapping

| Existing Problem | InsightIQ AI Module |
| --- | --- |
| Manual data cleaning | **Automated Preprocessing Studio** (`/preprocess`) |
| Complex EDA process | **Automated EDA Engine** (`/eda`) |
| Difficulty understanding patterns | **Interactive Recharts Builder & Correlation Matrix** (`/eda`) |
| Separate ML tools required | **Integrated ML Studio** (`/ml-studio` — Classification, Regression, Clustering) |
| Difficult model interpretation | **Explainable AI with SHAP** (`/explainability` — Global + Local What-If) |
| Technical knowledge required | **Natural-Language AI Analyst** (`/analyst` — OpenAI / Gemini / Anthropic + built-in fallback) |
| Multiple tools & platforms | **Unified Next.js + FastAPI + PostgreSQL/Supabase Platform** |

## Project Structure

```
InsightIQ AI/
├── backend/              # FastAPI + pandas + scikit-learn + SHAP + SQLAlchemy
│   ├── app/routers/      # auth, datasets, analytics, preprocess, ml, assistant
│   └── app/services/     # data_loader, eda, preprocess, ml, shap, ai, sample_generator
├── frontend/             # Next.js 15 + React 19 + Tailwind v4 + Recharts
│   └── src/app/          # /, /datasets, /eda, /preprocess, /ml-studio, /explainability, /analyst, /settings
├── supabase/schema.sql   # PostgreSQL / Supabase schema with indexes & RLS
└── docker-compose.yml    # Full-stack local Postgres + Backend + Frontend
```

## Quick Start (Local Development)

### 1. Start the FastAPI Backend
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```
- API docs: http://localhost:8000/docs
- Uses **PostgreSQL** (`psycopg` v3) when `DATABASE_URL` is configured in `backend/.env`.
- **SQLite is strictly opt-in for offline local development/testing** (`ALLOW_SQLITE_FALLBACK=false` by default). The app never silently falls back to SQLite if a PostgreSQL `DATABASE_URL` is configured and fails to connect. To run offline with a local SQLite database (`backend/insightiq.db`), leave `DATABASE_URL` empty and explicitly pass:
  ```bash
  DATABASE_URL="" ALLOW_SQLITE_FALLBACK=true uvicorn app.main:app --reload --port 8000
  ```
- Seeds 3 built-in sample datasets on first boot: **Customer Churn (Classification)**, **Real Estate Housing Prices (Regression)**, and **Retail Customer Segments (Clustering)**.

### 2. Start the Next.js Frontend
```bash
cd frontend
npm run dev
```
- Open http://localhost:3000

## Connecting PostgreSQL (Neon / Supabase)

1. Create a PostgreSQL 14+ database (e.g. on [Neon](https://neon.tech) or [Supabase](https://supabase.com)).
2. Copy `backend/.env.example` to `backend/.env` and set:
   ```env
   DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require
   ALLOW_SQLITE_FALLBACK=false
   JWT_SECRET=<strong-random-secret>
   ```
   *(Standard `postgres://`, `postgresql://`, and `postgresql+psycopg2://` URLs are automatically normalized to `postgresql+psycopg://` for `psycopg` v3.)*
3. Apply database migrations from `backend/`:
   ```bash
   cd backend
   source .venv/bin/activate
   alembic upgrade head
   ```
   *(Alternatively, for Supabase SQL Editor setup, run [`supabase/schema.sql`](supabase/schema.sql).)*
4. Restart the backend. The sidebar **API Status** badge will show green `postgresql` only when `SELECT 1` succeeds against PostgreSQL.

## Natural-Language AI Analyst (No Paid Key Required)

1. **Default:** Uses the **smart built-in statistical analyst** (`builtin`) powered directly by your dataset's live Pandas EDA statistics, correlations, and ML Studio results—no API key needed.
2. **Preferred Hosted AI:** **Cloudflare Workers AI** (free-tier allocation where available). Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` in `backend/.env` (or enter them in **Settings**). Default model: `@cf/meta/llama-3.1-8b-instruct`.
3. **Optional BYO Keys:** Also supports **OpenAI**, **Google Gemini**, and **Anthropic Claude** via **Settings** (`/settings`) or server `.env`.
4. **Automatic Fallback:** If any hosted AI service is unavailable or unconfigured, InsightIQ AI seamlessly falls back to rule-based statistical explanations using actual Pandas and ML results.

## Cloud Deployment

- **Database:** Supabase (managed PostgreSQL)
- **Backend (`backend/`):** Deploy to Render, Railway, or Fly.io using `backend/Dockerfile`
- **Frontend (`frontend/`):** Deploy to Vercel with `NEXT_PUBLIC_API_URL` pointing to your deployed backend URL
