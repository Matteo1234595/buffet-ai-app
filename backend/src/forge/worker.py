"""Job worker: ``python -m forge.worker`` (``make worker``).

Connects as ``forge_worker`` (``FORGE_WORKER_DATABASE_URL``), the only role allowed to
claim jobs, and processes them one at a time, each inside a transaction bound to the
job's tenant (ISO-06). Stops cleanly on SIGINT/SIGTERM after the current job.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import time
from collections.abc import Callable, Mapping
from functools import partial
from types import FrameType

from sqlalchemy import Engine

from forge.config import ConfigError, Settings
from forge.ingestion.documents import EXTRACT_JOB, extract_document
from forge.ingestion.storage import DocumentStore, LocalDocumentStore
from forge.platform.db import make_engine
from forge.platform.jobs.queue import JobHandler, run_once
from forge.platform.observability.logging import configure_logging

IDLE_SECONDS = 1.0
MAX_BACKOFF_SECONDS = 60.0

logger = logging.getLogger(__name__)


def handlers(store: DocumentStore) -> Mapping[str, JobHandler]:
    return {EXTRACT_JOB: partial(extract_document, store=store)}


def serve(
    engine: Engine,
    worker_id: str,
    jobs: Mapping[str, JobHandler],
    should_stop: Callable[[], bool],
    sleep: Callable[[float], None] | None = None,
) -> None:
    """Process jobs until ``should_stop``. Database or storage unavailable while claiming
    or settling: the worker stays up and retries with a growing pause; a job left
    ``running`` is taken back when its lease expires (migration 0009, review F-02)."""
    pause = sleep or time.sleep  # looked up at call time, so tests can patch time.sleep
    failures = 0
    while not should_stop():
        try:
            worked = run_once(engine, worker_id, jobs)
        except Exception:
            failures += 1
            logger.error("worker loop error", extra={"event": "worker.loop_error"}, exc_info=True)
            # Bounded exponent: no overflow however long the database stays down (S-01).
            pause(min(MAX_BACKOFF_SECONDS, IDLE_SECONDS * 2 ** min(failures, 6)))
            continue
        failures = 0
        if not worked:
            pause(IDLE_SECONDS)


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
    serve(engine, worker_id, jobs, lambda: stopping)


if __name__ == "__main__":  # pragma: no cover
    main()
