# Legal Lens

Legal Lens is a demo web app for Indian legal procedure questions. It searches a small curated knowledge base first, tolerates common English/Hinglish spelling variation, and labels any mock or AI fallback clearly. It is an educational prototype, not a legal service.

## Features

- Curated guidance for 12 common topics, with source links, steps, documents, authorities and warnings.
- English, Hindi and Hinglish query normalization with typo-tolerant topic ranking.
- Safe fallback path with a mock mode for demos and optional server-side Anthropic configuration.
- Search history stored in the browser, debounced suggestions, related questions and answer feedback.
- API validation, a 30-request-per-minute per-IP limit, and a configurable single-origin CORS policy.

## Screenshots

- **Desktop screenshot placeholder:** add a capture of the desktop answer view at `docs/screenshots/desktop.png`.
- **Mobile screenshot placeholder:** add a capture of the mobile menu and answer view at `docs/screenshots/mobile.png`.

## Architecture

```text
Browser (React + Vite)
  ├─ localStorage: private recent-search history
  └─ /api requests (Vite proxy locally; VITE_API_BASE_URL after deployment)
       ↓
FastAPI backend
  ├─ validation, CORS and in-memory per-IP rate limit
  ├─ normalizer → typo fixer → TF-IDF/fuzzy topic ranker
  ├─ knowledge_base.json → curated answer
  ├─ optional LLM fallback → clearly marked answer
  └─ redacted query log and anonymous feedback log
```

The app has no user accounts or database. Query and feedback logs are local files on the backend and may be lost when a host restarts or redeploys.

## Local setup

Requirements: Python 3.11+, Node.js 18+ and npm.

### Windows

Open two terminals from the repository root.

Backend:

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --port 8001
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

### macOS or Linux

Open two terminals from the repository root.

Backend:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn app.main:app --reload --port 8001
```

Frontend:

```sh
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The API health indicator should show **API connected**. Interactive API docs are at `http://localhost:8001/docs`.

By default, `MOCK_LLM=true` avoids external API calls. To use Anthropic, set `MOCK_LLM=false`, `ANTHROPIC_API_KEY`, and optionally `LLM_MODEL` in `backend/.env`. Never put the key in frontend variables or commit it.

## API reference

All API routes are under `/api`. The API permits 30 requests per IP in a rolling 60-second window; excess requests receive HTTP `429` and a `Retry-After` header.

| Method and path | Purpose |
|---|---|
| `GET /api/health` | Health check: `{"status":"ok"}` |
| `GET /api/suggestions` | Six sample questions |
| `GET /api/topics` | Topic IDs, titles and categories |
| `POST /api/ask` | Ask a question, 3–300 characters: `{"query":"How do I file an RTI?"}` |
| `POST /api/feedback` | Submit a vote: `{"query":"...","source":"curated","vote":"up"}` |

`POST /api/ask` returns whether the answer is matched, its topic and confidence, structured guidance, sources, related questions, suggestions, a disclaimer, and a `source` label (`curated`, `ai` or `fallback`).

## Deploy a demo

Push this repository to a Git provider first. Deploy the backend and frontend as separate services. In every case, use the backend's exact public frontend origin for `FRONTEND_ORIGIN`, and set the frontend's `VITE_API_BASE_URL` to the backend URL with no trailing slash. Vite embeds `VITE_*` values at build time, so redeploy after changing one.

### Render backend + Vercel frontend

1. In Render, create a Web Service from the repository. Select the Docker runtime, keep the repository root as the build context, and set the Dockerfile path to `backend/Dockerfile`.
2. Set the backend environment variables: `FRONTEND_ORIGIN=https://<your-site>.vercel.app` and `MOCK_LLM=true`. If using Anthropic, instead set `MOCK_LLM=false` and add `ANTHROPIC_API_KEY` as a secret. `LLM_MODEL` is optional.
3. Set the health-check path to `/api/health`. Render supplies `PORT`; the Dockerfile binds Uvicorn to it.
4. In Vercel, import the same repository. Set the project root directory to `frontend`, framework preset to Vite, build command to `npm run build`, and output directory to `dist`.
5. Add `VITE_API_BASE_URL=https://<your-backend>.onrender.com` to the Vercel project's environment variables, deploy, then update Render's `FRONTEND_ORIGIN` to the exact Vercel origin and redeploy the backend.
6. Open the frontend URL, ask a sample question, and check `<backend-url>/api/health` and `<backend-url>/docs`.

Render's free web services currently spin down after 15 minutes without traffic, and a waking service can take about a minute. Treat that as a demo limitation. Its free filesystem is ephemeral, so local logs are not durable. See [Render's free plan limits](https://render.com/docs/free).

### Railway backend alternative

1. Create a Railway project from the GitHub repository.
2. Set the service's Dockerfile path to `backend/Dockerfile` with the repository root as the build context (Railway supports `RAILWAY_DOCKERFILE_PATH=backend/Dockerfile`).
3. Add `FRONTEND_ORIGIN`, `MOCK_LLM=true` and, only if needed, `ANTHROPIC_API_KEY` and `LLM_MODEL` as service variables.
4. Generate a public domain in the service's Networking settings. Use that domain as `VITE_API_BASE_URL` in the frontend and make sure `FRONTEND_ORIGIN` matches the frontend's deployed origin.
5. Deploy and verify `/api/health` and `/docs`.

Railway's current Free plan provides $1 of monthly usage credit; the new-user trial has a one-time $5 credit for up to 30 days. Check current usage and plan limits before relying on it for a continuously available demo: [Railway free trial](https://docs.railway.com/pricing/free-trial) and [plans](https://docs.railway.com/pricing/plans).

### Netlify frontend alternative

1. Import the repository as a new Netlify site.
2. Set the base directory to `frontend`, build command to `npm run build`, and publish directory to `dist`.
3. Add `VITE_API_BASE_URL=https://<your-backend-domain>` to the site's build environment variables and deploy.
4. Set the backend's `FRONTEND_ORIGIN` to the exact Netlify site origin, then redeploy the backend if that value changed.
5. Verify the site, `/api/health` on the backend, and one sample question.

Netlify documents these Vite build defaults as `npm run build` and `dist`: [Vite on Netlify](https://docs.netlify.com/build/frameworks/framework-setup-guides/vite/). Vercel's Vite guide explains the `VITE_` environment-variable prefix: [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite).

## Add a legal topic in five steps

1. Open `backend/app/data/knowledge_base.json` and copy an existing topic object as a schema example; assign a unique, stable `id`.
2. Write the category, English/Hindi titles, searchable English/Hinglish terms, and sample questions in English, Hinglish and Hindi.
3. Add a plain-language answer with summary, steps, documents, authority and warnings; avoid unsupported fees, deadlines or legal claims.
4. Add official source links and a `last_verified` month; check current law and state-specific requirements before including them.
5. Add the new topic's related IDs, then run the backend tests and review how its queries rank in `tests/eval_set.csv` before submitting the change.

## Tests and search evaluation

From `backend`, activate the virtual environment and run:

```sh
python -m pytest -v
```

`tests/eval_set.csv` has 120 fixed queries (10 per topic). The evaluation reports top-1/top-3 accuracy and fails below 90% top-3. Current measured results are **96.7% top-1** and **100% top-3**. Keep evaluation labels fixed while improving topic data.

## Limitations and ethics

See [the one-page limitations and ethics note](docs/LIMITATIONS_AND_ETHICS.md) before presenting the demo.

## Future improvements

1. Expand curated coverage to more Indian states and state-specific processes.
2. Add voice input and accessible speech output.
3. Add Marathi, Bengali and other regional languages after validating translations.
4. Ground the fallback model with retrieval over current official documents.
5. Build a vetted legal-aid and lawyer directory with clear eligibility and referral rules.
