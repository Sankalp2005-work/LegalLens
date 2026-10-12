# Legal Lens

Legal Lens is a starter project for an online legal-guidance chat for Indian citizens. Phase 0 sets up a FastAPI backend and a React page that checks the backend through Vite's development proxy.

## Requirements

- Python 3.11 or newer
- Node.js 18 or newer and npm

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
