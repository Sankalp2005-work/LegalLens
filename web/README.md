# LegalLens web scanner

The React client sends a public GitHub repository URL to FastAPI. A separate worker downloads a pinned archive, runs the [local scanner](../core/scanner.py) and renders both files. You can close the tab and reopen the scan URL in the same browser for up to 24 hours.

Follow [Deploy LegalLens on Render](../docs/DEPLOYMENT.md) to run the frontend, API, and worker together. On the free instance, reports can disappear before the 24-hour expiry when the service sleeps or restarts.

## Run locally

Start at the repository root with Python 3.11 and Node.js 22.12 or newer. Create a virtual environment with `python -m venv .venv` and activate it. On Windows use `.\.venv\Scripts\Activate.ps1`. On Linux install the system `libseccomp` library before starting the worker.

```sh
python -m pip install -e ".[test]" -r api/requirements.txt
python -m core.knowledge_base.ingest_to_vectorstore
npm ci --prefix web
npm run build --prefix web
python -m api
```

Open [the scanner](http://127.0.0.1:8000/), press `/` to focus the search bar, and paste a repository root such as `https://github.com/chalk/ansi-styles`. Press Enter or select the magnifying glass to scan. The [sample report](http://127.0.0.1:8000/sample) uses the [demo fixture](../tests/fixtures/demo) and the [checked-in downloads](../docs/demo/).

Preloading downloads MiniLM once and indexes the bundled references under `.local`. Keep that directory outside any untrusted checkout. The worker runs local mode with GDPR references and needs no API keys. GitHub access is unauthenticated. Rate limits and repository visibility can prevent a scan.

For UI development keep the API running and run `npm run dev --prefix web` in a second terminal. Vite proxies `/api` to the local service. Rebuild before using the compiled version on port 8000.

## What gets stored

- A random HttpOnly session cookie grants access to the submitting browser. Cookies become Secure on HTTPS. The API checks ownership on the status, report, and download routes. A missing or expired session returns HTTP 404.
- The queue, repository identifier, commit, findings, and two text downloads live in `.local/web/jobs.sqlite3`. Job access expires 24 hours after submission. The worker removes expired rows on its next queue check. Reports can include file paths and dependency identifiers.
- Source archives and extracted trees live under `.local/web/scratch` for one attempt. The supervisor removes the job folder even on timeouts. On startup the worker clears abandoned scan folders, marks interrupted attempts as failed, and preserves queued jobs.
- The worker logs outcomes and duration. Keep request bodies, cookies, URLs, and job paths out of proxy logs.

## Limits and isolation

| Limit | Default |
| --- | --- |
| Submissions | 5 per minute per client or session |
| Jobs | 12 active or queued, one running at a time |
| Runtime | 180 seconds per attempt |
| Repository | 25 MiB download, 100 MiB expanded, 8 MiB per file, 5,000 entries |

The fetcher resolves the default branch and checks the exact GitHub archive redirect. Links, unsafe paths, and special files cause a failed job. The worker closes its HTTP client before extraction. The analysis child blocks Python socket connections and adds a syscall filter on Linux. Windows development uses the Python guard only. These controls do not provide a full operating-system sandbox.

## Verify changes

```sh
python -m pytest -q tests api/tests
npm run build --prefix web
cd web
npx playwright install chromium
npm test
```

To use an installed Chrome instead, set `PLAYWRIGHT_CHANNEL=chrome` before running the browser tests. The suite starts Vite preview on port 4173 and simulates API responses. The Python suite uses offline fixtures, checks session isolation and cleanup, and compares both downloads with the CLI.

For a live smoke test, submit a small public project, refresh during the scan, and download both files. Use the linked commit to obtain the same source snapshot and run `legallens scan PATH --local --cache-dir .local -o .local/comparison`. Check the outcome, warnings, and downloads against that directory. An unsupported repository should return **INCOMPLETE**. A fetch failure should show a retry message without a report.

## Single-host operation

Build the client before starting the server. To manage the two processes separately, run `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --no-access-log` and `python -m api.worker` from the project root. Both use `LEGALLENS_DATA` for job state and the worker uses `LEGALLENS_CACHE` for a preloaded reference cache. Use dedicated writable directories on local disk and a single worker per queue.

For public hosting, place the service behind HTTPS, restrict forwarded headers to the trusted proxy, enforce resource limits, and isolate the worker in an unprivileged environment without credentials. Monitor worker availability and disk space. To roll back, drain the queue, stop both web processes, restore the previous API and matching compiled client, and restart both. The CLI and GitHub Action have independent entry points.
