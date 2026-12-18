import json
import subprocess
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from api import jobs, worker
from api.main import create_app
from api.reports import ARTIFACTS
from cli import main as cli
from core import scanner
from core.rag.retriever import Retriever
from tests.test_pipeline import OfflineIndex

ROOT = Path(__file__).resolve().parents[2]
SUBMIT = {"repositoryUrl": "https://github.com/company/project.git/"}
SHA = "b" * 40


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path)


def test_health_tracks_managed_worker(app):
    with TestClient(app) as client:
        app.state.worker = Mock()
        app.state.worker.is_alive.return_value = True
        assert client.get("/api/health").json() == {"status": "ok"}
        app.state.worker.is_alive.return_value = False
        assert client.get("/api/health").status_code == 503


def test_backend_has_no_frontend_routes(app):
    with TestClient(app) as client:
        for path in ("/", "/sample", "/scans/example", "/assets/main.js"):
            assert client.get(path).status_code == 404
        assert all(route.path.startswith("/api/") for route in app.routes)


def test_render_terminates_https_before_the_app(app, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    with TestClient(app) as client:
        response = client.post("/api/scans", json=SUBMIT)
        cookie = response.headers["set-cookie"]
        assert "Secure" in cookie and "SameSite=strict" in cookie and "Path=/api" in cookie
        cross_site = client.post("/api/scans", json=SUBMIT, headers={"Sec-Fetch-Site": "cross-site"})
        assert cross_site.status_code == 403


def test_validation_limits_and_no_echo(app):
    with TestClient(app) as client:
        response = client.post("/api/scans", json={"repositoryUrl": "https://secret@github.com/a/b"})
        assert response.status_code == 422 and "secret" not in response.text
        assert client.post("/api/scans", content="URL").status_code == 415
        assert client.post("/api/scans", json={"x": "x" * 3000}).status_code == 413
        for _ in range(jobs.SUBMISSIONS_PER_MINUTE):
            assert client.post("/api/scans", json=SUBMIT).status_code == 202
        assert client.post("/api/scans", json=SUBMIT).status_code == 429


def test_recovery_and_expiry(app, monkeypatch):
    store = app.state.jobs
    monkeypatch.setattr(jobs, "CAPACITY", 2)
    first = store.enqueue("a/b", "owner", "local")
    second = store.enqueue("a/c", "owner", "local")
    assert store.claim()["id"] == first
    with pytest.raises(jobs.Busy):
        store.enqueue("a/d", "owner", "local")
    store.recover()
    assert store.read(first, "owner")["stage"] == "failed"
    assert store.read(second, "owner")["stage"] == "queued"
    with store.connect() as db:
        db.execute("UPDATE jobs SET expires = 0")
    assert store.read(first, "owner") is None
    assert store.claim() is None
    with store.connect() as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0


@pytest.mark.parametrize(("folder", "outcome", "code"), [
    ("demo", "REVIEW", 1), ("clean", "PASS", 0), ("unsupported", "INCOMPLETE", 2),
])
def test_full_scan_and_cli_parity(app, tmp_path, monkeypatch, folder, outcome, code):
    source = ROOT / "tests/fixtures" / folder
    if folder == "unsupported":
        source = tmp_path / "unsupported"
        source.mkdir()
        (source / "README.md").write_text("No code")

    @contextmanager
    def references(cache, as_of):
        index = OfflineIndex()
        yield Retriever(index, index.corpus, date(2026, 12, 17))

    def download(repo, destination, client):
        assert repo == "company/project"
        with ZipFile(destination, "w") as archive:
            for file in source.rglob("*"):
                if file.is_file():
                    archive.write(file, "repository/" + file.relative_to(source).as_posix())
        return SHA

    monkeypatch.setattr(scanner, "references", references)
    monkeypatch.setattr(cli, "references", references)
    monkeypatch.setattr(worker, "download", download)
    # run_scan runs in this test process, so do not install a permanent audit hook.
    monkeypatch.setattr(worker, "disable_network", lambda: None)
    store = app.state.jobs
    with TestClient(app) as client, TestClient(app) as other:
        response = client.post("/api/scans", json=SUBMIT)
        assert "HttpOnly" in response.headers["set-cookie"]
        job_id = response.json()["id"]
        path = f"/api/scans/{job_id}"
        assert client.get(path).json()["stage"] == "queued"
        assert client.get(path + "/report").status_code == 409
        worker.run_scan(store, store.claim(), tmp_path)
        status = client.get(path).json()
        assert status["stage"] == "complete" and status["sha"] == SHA
        assert "report" not in status
        for part in ["", "/report", *("/artifacts/" + name for name in ARTIFACTS)]:
            assert other.get(path + part).status_code == 404
        report = client.get(path + "/report")
        assert report.headers["cache-control"] == "private, no-store"
        assert report.json()["status"] == outcome
        assert str(tmp_path) not in report.text
        if folder == "demo":
            assert len(report.json()["findings"]) == 3
            assert "logging.info" not in report.text
        if folder == "unsupported":
            assert report.json()["errors"]
        output = tmp_path / "output"
        run = CliRunner().invoke(cli.main, ["scan", str(source), "--local", "-o", str(output)])
        assert run.exit_code == code
        for name in ARTIFACTS:
            download = client.get(path + "/artifacts/" + name)
            assert download.content == (output / name).read_bytes()
            assert "attachment" in download.headers["content-disposition"]
        assert client.get(path + "/artifacts/secret").status_code == 404
        with store.connect() as db:
            db.execute("UPDATE jobs SET expires = 0")
        assert client.get(path + "/report").status_code == 404


def test_timeout_and_cleanup(app, tmp_path):
    store = app.state.jobs
    key = store.enqueue("a/b", "owner", "local")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    worker.supervise(store, store.claim(), scratch, timeout=0)
    assert "timed out" in store.read(key, "owner")["message"]
    assert not list(scratch.iterdir())


def test_worker_failure_does_not_leak(app, tmp_path, monkeypatch):
    def fail(*args):
        raise ValueError("sensitive input")
    monkeypatch.setattr(worker, "download", fail)
    store = app.state.jobs
    key = store.enqueue("a/b", "owner", "local")
    worker.run_scan(store, store.claim(), tmp_path)
    result = store.read(key, "owner")
    assert result["stage"] == "failed"
    assert "sensitive" not in json.dumps(result)


def test_scanner_cannot_connect():
    # The hook lasts for the lifetime of one job, so test it in its own process.
    subprocess.run([sys.executable, "-c", """
import socket
from api.worker import disable_network
disable_network()
with socket.socket() as client:
    try:
        client.connect(("127.0.0.1", 1))
    except PermissionError:
        pass
    else:
        raise AssertionError("Local analysis unexpectedly allowed a connection")
"""], check=True, timeout=15)
