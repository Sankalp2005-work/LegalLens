# LegalLens web scanner

The React client sends a public GitHub repository URL to FastAPI. A separate worker fetches files from one pinned commit, runs the [local scanner](../core/scanner.py) and renders both files. You can close the tab and reopen the scan URL in the same browser for up to 24 hours.

Follow the [Vercel and Render setup guide](../docs/DEPLOYMENT.md) to deploy this directory to Vercel and the API and worker to Render. On Render Free, reports disappear when the service sleeps, restarts or redeploys.

## Run locally

Start at the repository root with Python 3.11 and Node.js 22.12 or newer. Create a virtual environment with `python -m venv .venv` and activate it. On Windows use `.\.venv\Scripts\Activate.ps1`. On Linux install the system `libseccomp` library before starting the worker.

```sh
python -m pip install -e ".[test]" -r api/requirements.txt
python -m core.knowledge_base.ingest_to_vectorstore
npm ci --prefix web
python -m api
```

In a second terminal at the repository root, run `npm run dev --prefix web`. Vite forwards `/api` to `http://127.0.0.1:8000`. The production build uses the equivalent Render rewrite in [vercel.json](vercel.json).

Open [the scanner](http://localhost:5173/), press `/` to focus the search bar, and paste a repository root such as `https://github.com/chalk/ansi-styles`. Press Enter or select the magnifying glass to scan. The [sample report](http://localhost:5173/sample) and [downloads](public/demo/) work with just Vite running.

Preloading downloads MiniLM once and indexes the bundled references under `.local`. Keep that directory outside any untrusted checkout. The worker runs local mode with GDPR references and needs no API keys. GitHub access is unauthenticated. Rate limits and repository visibility can prevent a scan.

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
| GitHub file list | 4 MiB, up to 5,000 entries |
| Scan inputs | 25 MiB download, 100 MiB expanded, 8 MiB per file |
| Individual downloads | Up to 128 files, four requests at a time |

The worker checks the default branch's file list before downloading the repository. For ordinary projects it verifies the GitHub archive redirect and downloads a ZIP. If large assets push the project above 25 MiB or an individual file above 8 MiB, the worker can fetch only supported sources, manifests, lockfiles and potential pip includes (`.txt` and `.in`). It verifies each file against its Git blob ID. This lets a project with large audio or video files fit the same scan budget.

If the selection exceeds 128 files or 25 MiB, the worker tries the normal compressed ZIP within the same limits. For larger projects, run the [CLI](../README.md#review-a-project) on a local checkout. Links, unsafe paths, special files and truncated file lists cause a failed job. The worker closes its HTTP client before extraction. The analysis child blocks Python socket connections and adds a syscall filter on Linux. Windows development uses the Python guard only. These controls do not provide a full operating-system sandbox.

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

## API and worker

`python -m api` starts both backend processes. Both use `LEGALLENS_DATA` for job state and the worker uses `LEGALLENS_CACHE` for a preloaded reference cache. Use dedicated writable directories on local disk and a single worker per queue.

For public hosting, place the service behind HTTPS, restrict forwarded headers to the trusted proxy, enforce resource limits, and isolate the worker in an unprivileged environment without credentials. Monitor worker availability and disk space. The CLI and GitHub Action have independent entry points.
