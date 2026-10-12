# Legal Lens

Legal Lens is a starter project for an online legal-guidance chat for Indian citizens. Phase 0 sets up a FastAPI backend and a React page that checks the backend through Vite's development proxy.

## Requirements

- Python 3.11 or newer
- Node.js 18 or newer and npm

## LLM fallback

The app uses curated answers first. Questions without a strong curated match can use the backend LLM fallback. For local development without an API key, copy `backend/.env.example` to `backend/.env` and keep `MOCK_LLM=true`; this returns a clearly labelled canned response. To enable Anthropic, set `MOCK_LLM=false`, add `ANTHROPIC_API_KEY` and choose `LLM_MODEL` in `backend/.env`. Keep that file private and never put the key in frontend code. Real Anthropic requests may incur API charges. If the provider is unavailable, the API returns suggestions instead of an error page.

## Run on Windows

From the project root, open two terminals.

Terminal 1 — backend:

```powershell
cd backend
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Terminal 2 — frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the frontend terminal (usually http://localhost:5173). The page should show **API connected**. FastAPI's interactive docs are at http://localhost:8000/docs.

## Run on macOS or Linux

From the project root, open two terminals.

Terminal 1 — backend:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Terminal 2 — frontend:

```sh
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the frontend terminal (usually http://localhost:5173). The page should show **API connected**. FastAPI's interactive docs are at http://localhost:8000/docs.

## Health endpoint

`GET /api/health` returns `{"status":"ok"}`. The frontend calls `/api/health`; Vite forwards that request to the backend at `http://localhost:8000`.

## Backend tests and search evaluation

From the `backend` directory, activate the virtual environment and run:

```powershell
python -m pytest -v
```

The suite covers normalization, Hinglish and Devanagari handling, typo correction, API validation, and the mocked LLM paths. `backend/tests/eval_set.csv` contains 120 fixed query variations (10 for each curated topic). The ranker evaluation reports top-1 and top-3 accuracy and fails if top-3 falls below 90%. Current results: **96.7% top-1 (116/120)** and **100% top-3 (120/120)**. Keep the expected topic labels fixed when improving the knowledge base; use the test's worst-query report to choose new keywords, sample questions, or Hinglish mappings.
