# Deploy LegalLens on Render

[LegalLens](https://legallens-zk78.onrender.com/) runs as a single Render web service. The [web Dockerfile](../api/Dockerfile) builds the React frontend and copies it into the Python image. FastAPI serves the site and the API from the same domain. The scan worker starts alongside FastAPI and shares its SQLite database.

## Configure the web service

For the existing deployment, open its settings in the [Render dashboard](https://dashboard.render.com/). For a new deployment, choose **New → Web Service** and connect the repository.

| Setting | Value |
| --- | --- |
| Branch | `master` |
| Root directory | Leave blank so the build can access the whole repository |
| Runtime | Docker |
| Dockerfile path | `./api/Dockerfile` |
| Docker build context | `.` |
| Docker command | Leave blank to use `python -m api` |
| Health check path | `/api/health` |
| Instance | Free for a demo |
| Persistent disk | None on Free |
| Custom environment variables | None required |

The top-level [Dockerfile](../Dockerfile) runs the command-line scanner and expects a repository mounted at `/repo`. If the deployment log says that `/repo` is missing, change the service's Dockerfile path to `./api/Dockerfile` and redeploy.

The web image listens on `0.0.0.0:$PORT` and includes the MiniLM model and Chroma index. Keep one instance so the API and worker can access the same jobs. The frontend uses relative `/api/` paths.

## Report storage

On [Render Free](https://render.com/docs/free), the service sleeps after 15 minutes without traffic. The first visit after that can take about a minute. Sleep, restarts, and redeploys clear the local job database. Download reports you need to keep as soon as they are ready.

The optional [Blueprint](../render.yaml) provisions **paid** compute and a 1 GB [persistent disk](https://render.com/docs/disks) at `/var/data`. For an existing service, upgrade the instance and attach the disk at that path if you need persistence. Jobs live under `/var/data/jobs` and expire after 24 hours even with persistent storage.

## Verify a deployment

1. Open [the health endpoint](https://legallens-zk78.onrender.com/api/health) and confirm it returns `{"status":"ok"}`.
2. Refresh [the sample report](https://legallens-zk78.onrender.com/sample) and download both files.
3. Submit a small public repository such as `https://github.com/chalk/ansi-styles`. Refresh the scan page in the same browser and verify that the report and notices download.
4. Open that scan URL in a private window. The report should be inaccessible without the original session cookie.
