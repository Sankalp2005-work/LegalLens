# Deploy LegalLens

Deploy Render first. Its HTTPS address is the only value you need to supply to Vercel. If you want to host the frontend on Render, use that same address and skip the Vercel step.

Before connecting either service, commit and push the current app to the branch you plan to deploy. Check that the remote contains `render.yaml`, `.dockerignore`, `api/`, `cli/`, `core/`, `docs/demo/`, `web/` (including the lockfile and `vercel.ts`), `pyproject.toml`, and `README.md`. Keep local credentials, `.local/`, `.venv/`, and `node_modules/` out of Git.

## 1. Render backend and optional Render frontend

In [Render](https://dashboard.render.com/), select **New → Blueprint**, connect the repository, select the branch, and use [render.yaml](../render.yaml) at the repository root. Review the plan and disk cost before applying the Blueprint.

The Blueprint creates **one paid web service** with [2 GB of memory](https://render.com/docs/compute-plans) for the local MiniLM model and Chroma index. A [persistent disk](https://render.com/docs/disks) keeps SQLite jobs and reports across restarts. Reports still expire after 24 hours. The model is preloaded into the image at build time.

For a manual setup, use **New → Web Service** with these same settings.

| Render setting | Value |
| --- | --- |
| Name | `legallens-api` |
| Root directory | Leave blank (repository root) |
| Runtime | Docker |
| Dockerfile path | `./api/Dockerfile` |
| Docker context | `.` |
| Docker command | Leave blank. The image starts `python -m api` |
| Instance | One `1c-2g` (Standard) |
| Disk | `legallens-jobs`, 1 GB at `/var/data` |
| Health check | `/api/health` |
| Custom environment variables | None |

The [web Dockerfile](../api/Dockerfile) builds the frontend with Node 22, `npm ci`, and `npm run build` in `web/`. FastAPI serves the resulting `web/dist/` at the service root, including direct visits to `/sample` and `/scans/<id>`. The repository's top-level Dockerfile runs the CLI.

The web container listens on `0.0.0.0:$PORT` and uses `LEGALLENS_DATA=/var/data/jobs` and `LEGALLENS_CACHE=/opt/legallens/.local`. Render supplies `PORT` and `RENDER=true`. Keep the worker and API together on one instance because they share the same SQLite files and worker lock. No separate worker service, database, or model API key is required.

Open `/api/health` on the assigned Render URL and confirm it returns `{"status":"ok"}`. Copy the HTTPS origin shown by Render, including any generated suffix.

## 2. Vercel frontend

In [Vercel](https://vercel.com/new), import the same repository. Set **Root Directory** to `web` so Vercel finds [vercel.ts](../web/vercel.ts). Set the environment variable before the first build.

| Vercel setting | Value |
| --- | --- |
| Root directory | `web` |
| Framework preset | Vite |
| Node.js | 22.x |
| Install command | `npm ci` |
| Build command | `npm run build` |
| Output directory | `dist` |
| Environment variable | `LEGALLENS_API_ORIGIN` |
| Value | Your actual Render HTTPS origin, e.g. `https://legallens-api-abc1.onrender.com` |
| Environments | Production and Preview if you use preview builds |

Use the origin alone, without `/api`, credentials, or a query string. Redeploy Vercel after changing the variable. If previews use the production origin, they share its scan queue.

The [Vercel rewrites](https://vercel.com/docs/routing/rewrites) proxy `/api/*` to Render with the same path and serve `index.html` for both frontend routes. This keeps the HttpOnly session cookie on the site that submitted the job. Open a report on the same hostname and in the same browser that submitted it. Switching between the Render and Vercel URLs starts a different session.

## 3. Verify the deployment

1. Open `/api/health` on each deployed hostname. Expect JSON. If Vercel serves HTML, check the project root and rewrites.
2. Load `/sample` directly, refresh, and download both files.
3. Submit a small public repository such as `https://github.com/chalk/ansi-styles`. Refresh the scan page, wait for completion, and download the report and notices.
4. Check the same scan URL in a private window. The report should be inaccessible there.
