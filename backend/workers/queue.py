"""Single-worker background queue (SQLite stores state, threads do the work)."""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from backend.workers.pipeline import run_pipeline

logger = logging.getLogger("clipforge.queue")


class JobQueue:
    def __init__(self, max_workers: int = 1):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="clipforge-worker")
        self._lock = threading.Lock()
        self._futures: dict[str, object] = {}

    def submit(self, job_id: str, *, regenerate: bool = False) -> None:
        with self._lock:
            self._futures[job_id] = self._executor.submit(self._run, job_id, regenerate)

    def _run(self, job_id: str, regenerate: bool) -> None:
        logger.info("Starting %s pipeline for job %s", "regenerate" if regenerate else "processing", job_id)
        try:
            run_pipeline(job_id)
        except Exception:  # noqa: BLE001
            # run_pipeline handles its own errors; this is the last safety net.
            logger.exception("Unhandled worker error for job %s", job_id)
        finally:
            with self._lock:
                self._futures.pop(job_id, None)

    def is_running(self, job_id: str) -> bool:
        with self._lock:
            future = self._futures.get(job_id)
            return bool(future and not future.done())  # type: ignore[union-attr]

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=False)


job_queue = JobQueue(max_workers=1)
