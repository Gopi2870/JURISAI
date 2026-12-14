"""Lightweight ThreadPoolExecutor-backed background task queue and job status tracker."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import threading
from typing import Any, Callable, Optional
import uuid


class TaskQueue:
    """In-process background worker pool tracking per-job status and owner scope."""

    def __init__(self, max_workers: int = 4):
        self._executor = ThreadPoolExecutor(max_workers=max(1, int(max_workers)), thread_name_prefix="jurisai-job")
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def submit(
        self,
        fn: Callable[..., Any],
        *args,
        owner_id: Optional[str] = None,
        job_type: str = "generic",
        **kwargs,
    ) -> str:
        job_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._jobs[job_id] = {
                "job_id": job_id,
                "job_type": job_type,
                "owner_id": owner_id,
                "status": "pending",
                "created_at": now_iso,
                "started_at": None,
                "completed_at": None,
                "result": None,
                "error": None,
            }

        def _runner():
            with self._lock:
                self._jobs[job_id]["status"] = "running"
                self._jobs[job_id]["started_at"] = datetime.now(timezone.utc).isoformat()
            try:
                res = fn(*args, **kwargs)
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["result"] = res
                    self._jobs[job_id]["completed_at"] = datetime.now(timezone.utc).isoformat()
            except Exception as exc:
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["error"] = str(exc)
                    self._jobs[job_id]["completed_at"] = datetime.now(timezone.utc).isoformat()

        self._executor.submit(_runner)
        return job_id

    def get_job(self, job_id: str, owner_id: Optional[str] = None) -> Optional[dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if owner_id is not None and job.get("owner_id") not in (None, owner_id):
                return None
            return dict(job)

    def clear(self) -> None:
        with self._lock:
            self._jobs.clear()


task_queue = TaskQueue(max_workers=4)
