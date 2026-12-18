"""Same-origin API and compiled React app. Start with uvicorn api.main:app."""

import asyncio
import hashlib
import json
import os
import re
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .jobs import DATA, RETENTION, ROOT, Busy, Jobs
from .reports import ARTIFACTS
from .repository import parse_repository

DIST = ROOT / "web" / "dist"
COOKIE = "legallens_session"


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repositoryUrl: str = Field(max_length=512)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_app(data: Path = DATA) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    jobs = Jobs(data / "jobs.sqlite3")
    app.state.jobs = jobs

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; object-src 'none'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/api/health")
    def health():
        worker = getattr(app.state, "worker", None)
        if worker is not None and not worker.is_alive():
            raise HTTPException(503, "Scan worker unavailable.")
        return {"status": "ok"}

    @app.post("/api/scans", status_code=202)
    async def submit(request: Request, response: Response):
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise HTTPException(403, "Submit from the LegalLens website.")
        if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
            raise HTTPException(415, "Use JSON for scan requests.")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 2048:
                raise HTTPException(413, "This repository address is too long.")
            body.extend(chunk)
        try:
            submission = Submission.model_validate_json(body)
            repo = parse_repository(submission.repositoryUrl)
        except ValidationError:
            raise HTTPException(422, "Enter a GitHub repository URL.") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        token = request.cookies.get(COOKIE, "")
        if not re.fullmatch("[a-zA-Z0-9_-]{43}", token):
            token = secrets.token_urlsafe(32)
        client = request.client.host if request.client else "unknown"
        try:
            job_id = await asyncio.to_thread(jobs.enqueue, repo, digest(token), digest(client))
        except Busy as exc:
            raise HTTPException(429, str(exc), headers={"Retry-After": "60"}) from None
        response.set_cookie(
            COOKIE, token, max_age=RETENTION, samesite="strict", httponly=True,
            secure=request.url.scheme == "https" or os.getenv("RENDER") == "true", path="/api",
        )
        return {"id": job_id}

    def get_job(request: Request, job_id: str, results: bool = False) -> dict:
        owner = digest(request.cookies.get(COOKIE, ""))
        job = jobs.read(job_id, owner, results=results)
        if not job:
            raise HTTPException(404, "This scan has expired or belongs to a different browser.")
        if results and job["stage"] != "complete":
            raise HTTPException(409, "This scan has no completed report.")
        return job

    @app.get("/api/scans/{job_id}")
    def status(request: Request, job_id: str):
        return get_job(request, job_id)

    @app.get("/api/scans/{job_id}/report")
    def report(request: Request, job_id: str):
        return json.loads(get_job(request, job_id, True)["report"])

    @app.get("/api/scans/{job_id}/artifacts/{name}")
    def artifact(request: Request, job_id: str, name: str):
        if name not in ARTIFACTS:
            raise HTTPException(404)
        files = json.loads(get_job(request, job_id, True)["artifacts"])
        # Match the CLI's UTF-8 text writer on both Windows and Unix.
        return Response(files[name].replace("\n", os.linesep), media_type="text/plain", headers={
            "Content-Disposition": f'attachment; filename="{name}"',
        })

    @app.get("/api/sample/artifacts/{name}")
    def sample(name: str):
        if name not in ARTIFACTS:
            raise HTTPException(404)
        return FileResponse(ROOT / "docs" / "demo" / name, filename=name, media_type="text/plain")

    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/")
    @app.get("/sample")
    @app.get("/scans/{job_id}")
    def index():
        return FileResponse(DIST / "index.html")

    return app


app = create_app()
