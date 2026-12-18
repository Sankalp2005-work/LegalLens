# Deploy LegalLens to Vercel and Render

Use the same Git repository for two deployments. **Share the Vercel URL** with users.

| Host | What runs there | Configuration |
| --- | --- | --- |
| Vercel | React site, sample report and both sample downloads | [web/vercel.json](../web/vercel.json) |
| Render | FastAPI and one scan worker sharing SQLite | [api/Dockerfile](../api/Dockerfile) and [render.yaml](../render.yaml) |

## 1. Prepare the switch

1. Download any reports you want to keep before redeploying. The old Render session cookie will not transfer to the new Vercel domain.
2. In the [Render dashboard](https://dashboard.render.com/), open your existing Docker web service and copy its public HTTPS URL. Keep this service so the backend URL stays the same.
3. Compare that URL with `https://legallens-zk78.onrender.com` in [web/vercel.json](../web/vercel.json). If it differs, replace just the origin in the first rewrite's `destination`. Keep `/api/:path*` at the end. Vercel previews and production use this same backend.
4. To keep the old homepage available during the switch, pause Render auto-deploys before pushing. The new backend serves only API routes.
5. Commit and push the changes to `master`. Include the new files in `web/public/demo/` and the moved `cli/Dockerfile`.

## 2. Deploy the frontend on Vercel

[Import the Git repository](https://vercel.com/new) and choose **Root Directory** `web`. Vercel reads the build settings and routes from [vercel.json](../web/vercel.json) in that directory.

| Setting | Value |
| --- | --- |
| Production branch | `master` |
| Root Directory | `web` |
| Framework Preset | Vite |
| Node.js | `22.x` |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Environment Variables | None required |

Deploy and open `/sample` on the Vercel domain. Refresh the page and try both downloads. These files are static and work even when the backend is asleep.

## 3. Configure the existing Render backend

Open **Settings** on your existing Render web service. Set the following values and deploy the latest commit if it has not already deployed. Restore auto-deploys if you paused them.

| Setting | Value |
| --- | --- |
| Branch | `master` |
| Root Directory | Leave blank for the repository root |
| Runtime | Docker |
| Dockerfile Path | `./api/Dockerfile` |
| Docker Build Context | `.` |
| Docker Command | Leave blank to use `python -m api` |
| Health Check Path | `/api/health` |
| Instance | Free, one instance |
| Persistent Disk | None |
| Build Filters → Ignored Paths | `web/**` |
| Custom environment variables | None required |

The build needs `api/`, `core/`, `cli/` and the root Python package files. The image preloads the model and index, binds to `0.0.0.0:$PORT` and starts the worker. The [build filter](https://render.com/docs/monorepo-support) skips redeployments for frontend-only commits.

For a **new backend only**, use **New → Blueprint** with [render.yaml](../render.yaml) at the repository root. It defines one Free Docker service. Skip this step when reusing a manually configured service. If Render assigns a new URL, update the Vercel rewrite in step 1 and redeploy Vercel.

## 4. Verify the connection

1. Open `/api/health` on the Render domain, then on the Vercel domain. Both should return `{"status":"ok"}`. A 404 at the Render root `/` is expected. If only the Vercel check fails, verify the project root and rewrite destination.
2. On Vercel, submit a small public repository such as `https://github.com/chalk/ansi-styles`. Refresh `/scans/<id>` in the same browser. After the scan completes, download the report and notices.
3. Open that scan link in a private window. The report should be inaccessible. If the old frontend had its own Render service, retire only that frontend after verification. Keep the API service running.

[Vercel rewrites](https://vercel.com/docs/routing/rewrites) forward `/api/*` to Render while keeping the browser on the Vercel origin. This preserves the HttpOnly session cookie without cross-origin requests. Always reopen a scan on the same hostname. No `VITE_API_URL`, CORS allowlist, database URL or model API key is needed.

[Render Free](https://render.com/docs/free) sleeps after 15 idle minutes. The homepage and sample stay available on Vercel. A scan first checks the API and can take about a minute to connect. The client retries the health check for up to two minutes and sends the scan submission once. Reports expire after 24 hours at most. Sleep, restarts and redeploys clear the local SQLite database earlier. Download reports as soon as they are ready.
