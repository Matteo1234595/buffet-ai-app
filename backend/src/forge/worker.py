"""Job worker: ``python -m forge.worker`` (``make worker``).

Connects as ``forge_worker`` (``FORGE_WORKER_DATABASE_URL``), the only role allowed to
claim jobs, and processes them one at a time, each inside a transaction bound to the
job's tenant (ISO-06). Stops cleanly on SIGINT/SIGTERM after the current job.
"""

from __future__ import annotations

import os
import signal
import socket
import time
from collections.abc import Mapping
from functools import partial
from types import FrameType

from forge.config import ConfigError, Settings
from forge.ingestion.documents import EXTRACT_JOB, extract_document
from forge.ingestion.storage import DocumentStore, LocalDocumentStore
from forge.platform.db import make_engine
from forge.platform.jobs.queue import JobHandler, run_once
from forge.platform.observability.logging import configure_logging

IDLE_SECONDS = 1.0


def handlers(store: DocumentStore) -> Mapping[str, JobHandler]:
    return {EXTRACT_JOB: partial(extract_document, store=store)}


def main() -> None:
    configure_logging()
    settings = Settings.from_env()
    url = os.environ.get("FORGE_WORKER_DATABASE_URL")
    if not url:
        raise ConfigError("FORGE_WORKER_DATABASE_URL is required by the worker")
    if not settings.document_storage_dir:
        raise ConfigError("FORGE_DOCUMENT_STORAGE_DIR is required by the worker")
    engine = make_engine(url)
    jobs = handlers(LocalDocumentStore(settings.document_storage_dir))
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    stopping = False

    def stop(_signum: int, _frame: FrameType | None) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while not stopping:
        if not run_once(engine, worker_id, jobs):
            time.sleep(IDLE_SECONDS)


if __name__ == "__main__":  # pragma: no cover
    main()
