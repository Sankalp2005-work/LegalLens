"""One queue consumer. Each scan runs in a fresh, time-limited child process."""

import errno
import logging
import multiprocessing
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import date
from pathlib import Path

import httpx

from .jobs import DATA, ROOT, Jobs
from .reports import artifacts, report_data
from .repository import ScanFailure, download, extract

CACHE = Path(os.getenv("LEGALLENS_CACHE", ROOT / ".local")).resolve()
TIMEOUT = 180
FAILURE = "The scanner could not finish this repository. Please try again."
logger = logging.getLogger("legallens.worker")


def disable_network():
    """Close the HTTP client first, then block connections for the rest of this child."""
    if sys.platform == "linux":
        import pyseccomp as seccomp

        policy = seccomp.SyscallFilter(defaction=seccomp.ALLOW)
        for call in ("connect", "sendto", "sendmsg", "sendmmsg"):
            policy.add_rule(seccomp.ERRNO(errno.EPERM), call)
        policy.load()

    def guard(event, args):
        if event in {"socket.connect", "socket.sendto", "socket.sendmsg", "socket.getaddrinfo"}:
            raise PermissionError("The local scanner is offline.")

    sys.addaudithook(guard)


def analyze(root: Path, cache: Path):
    from core.reasoning.compliance_llm import ComplianceLLM
    from core.scanner import references, scan

    with references(cache, date.today()) as retriever:
        return scan(root, retriever, ComplianceLLM())


def run_scan(jobs: Jobs, job: dict, folder: Path):
    job_id = job["id"]
    archive = folder / "repository.zip"
    try:
        with httpx.Client(timeout=20, headers={"Accept-Encoding": "identity"}) as client:
            sha = download(job["repository"], archive, client)
        disable_network()
        extract(archive, folder / "source")
        jobs.progress(job_id, "scanning", sha)
        result = analyze(folder / "source", CACHE)
        jobs.progress(job_id, "preparing", sha)
        jobs.finish(job_id, report_data(result), artifacts(result))
    except ScanFailure as error:
        jobs.fail(job_id, str(error))
    except httpx.HTTPError:
        jobs.fail(job_id, "Could not reach GitHub. Check the repository and try again.")
    except Exception as error:
        logger.error("Scan failed (%s)", type(error).__name__)
        jobs.fail(job_id, FAILURE)


def supervise(jobs: Jobs, job: dict, scratch: Path, timeout=TIMEOUT):
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=scratch, prefix="scan-") as folder:
        child = multiprocessing.get_context("spawn").Process(
            target=run_scan, args=(jobs, job, Path(folder)), daemon=True,
        )
        child.start()
        try:
            child.join(timeout)
            if child.is_alive():
                jobs.fail(job["id"], "The scan timed out. Try a smaller repository.")
            elif child.exitcode:
                jobs.fail(job["id"], FAILURE)
        finally:
            if child.is_alive():
                child.kill()
                child.join()
            child.close()
    with jobs.connect() as db:
        stage = db.execute("SELECT stage FROM jobs WHERE id = ?", (job["id"],)).fetchone()
    logger.info("Scan %s in %.1fs", stage[0] if stage else "expired", time.monotonic() - start)


def main(ready=None, stop=None):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not (CACHE / "models/all-MiniLM-L6-v2/onnx/model.onnx").is_file():
        raise SystemExit("Preload .local first with python -m core.knowledge_base.ingest_to_vectorstore")
    jobs = Jobs(DATA / "jobs.sqlite3")
    scratch = DATA / "scratch"
    scratch.mkdir(exist_ok=True)
    # A separate SQLite file gives us a crash-safe cross-platform process lock.
    with closing(sqlite3.connect(DATA / "worker.lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise SystemExit("A worker is already running for this queue.") from None
        jobs.recover()
        for folder in scratch.glob("scan-*"):
            if folder.is_dir() and not folder.is_symlink():
                shutil.rmtree(folder)
        logger.info("Worker ready")
        if ready is not None:
            ready.set()
        while stop is None or not stop.is_set():
            job = jobs.claim()
            if job is None:
                time.sleep(0.75)
                continue
            try:
                supervise(jobs, job, scratch)
            except Exception as error:
                logger.error("Worker error (%s)", type(error).__name__)
                jobs.fail(job["id"], FAILURE)


if __name__ == "__main__":
    main()
