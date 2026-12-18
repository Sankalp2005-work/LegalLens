"""Start the worker and same-origin server on one host."""

import multiprocessing
import os

import uvicorn

from .main import DIST, app
from .worker import main as consume


def main():
    if not (DIST / "index.html").is_file():
        raise SystemExit("Build the site first with npm run build --prefix web")
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    stop = context.Event()
    worker = context.Process(target=consume, args=(ready, stop))
    worker.start()
    try:
        # Do not accept jobs if the cache is missing or another worker owns the queue.
        while not ready.wait(0.25):
            if not worker.is_alive():
                raise SystemExit("LegalLens worker could not start.")
        app.state.worker = worker
        uvicorn.run(
            app,
            host=os.getenv("LEGALLENS_HOST", "127.0.0.1"),
            port=int(os.getenv("PORT", "8000")),
            access_log=False,
        )
    finally:
        stop.set()
        worker.join()


if __name__ == "__main__":
    main()
