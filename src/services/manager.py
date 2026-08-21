"""Cluster Manager for tracking worker pools, queues, and SQLite database state."""

import asyncio
import multiprocessing as mp
import logging
from typing import Dict, Any

from src.services.worker import worker_process
from src.core.db import get_db, Job
from src.core.config import MAX_WORKERS, IDLE_TIMEOUT, JOBS_DIR, JobStatus
from src.core.storage import upload_job_files, delete_job_files

logger = logging.getLogger("Kokoro-TTS.Manager")


class ClusterManager:
    """
    Centralized process manager that dynamically scales MPS workers
    and manages PostgreSQL status updates and WebSocket broadcasting.
    """

    def __init__(self) -> None:
        self.task_queue = mp.Queue()
        self.status_queue = mp.Queue()

        self.active_workers: Dict[int, mp.Process] = {}
        self.worker_counter = 0
        self.idle_workers = 0
        self.worker_job_map: Dict[str, int] = {}
        self._running = True

        self.subscriptions: Dict[str, list] = {}

    def submit_task(self, task: dict) -> None:
        """Enqueue task and instantly scale up if no idle workers exist."""
        self.task_queue.put(task)

        # Cleanup dead processes
        dead_wids = [wid for wid, p in self.active_workers.items() if not p.is_alive()]
        for wid in dead_wids:
            self.active_workers[wid].join()
            self.active_workers.pop(wid, None)

        if self.idle_workers == 0 and len(self.active_workers) < MAX_WORKERS:
            self.worker_counter += 1
            wid = self.worker_counter
            p = mp.Process(
                target=worker_process,
                args=(wid, self.task_queue, self.status_queue, IDLE_TIMEOUT),
            )
            p.start()
            self.active_workers[wid] = p

    async def broadcast(self, job_id: str, payload: dict) -> None:
        if job_id in self.subscriptions:
            for queue in self.subscriptions[job_id]:
                await queue.put(payload)

    async def _handle_job_start(self, st: dict, wid: int, job_id: str) -> None:
        self.idle_workers = max(0, self.idle_workers - 1)
        self.worker_job_map[job_id] = wid
        try:
            async with get_db() as session:
                job = await session.get(Job, job_id)
                if job:
                    job.status = JobStatus.PROCESSING.value
                    job.total_chars = st["total_chars"]
                    await session.commit()
        except Exception as e:
            logger.exception("Failed to update job %s to processing: %s", job_id, e)

        await self.broadcast(
            job_id,
            {
                "status": JobStatus.PROCESSING.value,
                "progress": 0,
                "total": st["total_chars"],
            },
        )

    async def _handle_job_progress(self, st: dict, job_id: str) -> None:
        chars_processed = st["chars_processed"]
        try:
            async with get_db() as session:
                job = await session.get(Job, job_id)
                if job:
                    job.progress = chars_processed
                    await session.commit()
        except Exception as e:
            logger.exception("Failed to update progress for job %s: %s", job_id, e)

        await self.broadcast(
            job_id, {"status": JobStatus.PROCESSING.value, "progress": chars_processed}
        )

    async def _handle_job_done(self, job_id: str) -> None:
        self.idle_workers += 1
        self.worker_job_map.pop(job_id, None)
        local_dir = str(JOBS_DIR / job_id)

        # Upload to S3 if configured
        await upload_job_files(job_id, local_dir)

        try:
            async with get_db() as session:
                job = await session.get(Job, job_id)
                if job:
                    job.status = JobStatus.COMPLETED.value
                    job.progress = job.total_chars
                    await session.commit()
        except Exception as e:
            logger.exception("Failed to mark job %s as completed in DB: %s", job_id, e)

        await self.broadcast(job_id, {"status": JobStatus.COMPLETED.value})

    async def _handle_job_error(self, st: dict, job_id: str) -> None:
        self.idle_workers += 1
        error_msg = st.get("error", "Unknown error")
        try:
            async with get_db() as session:
                job = await session.get(Job, job_id)
                if job:
                    job.status = JobStatus.ERROR.value
                    job.error_message = error_msg
                    await session.commit()
        except Exception as e:
            logger.exception("Failed to mark job %s as error in DB: %s", job_id, e)

        await self.broadcast(
            job_id, {"status": JobStatus.ERROR.value, "error": error_msg}
        )

    async def status_loop(self) -> None:
        """Consume worker events and route them instantly."""
        loop = asyncio.get_event_loop()
        while self._running:
            try:
                st = await loop.run_in_executor(None, self.status_queue.get)
                if st is None:
                    break

                wid = st["id"]
                st_type = st["type"]
                job_id = st.get("job_id")

                if st_type == "worker_ready":
                    self.idle_workers += 1
                elif st_type == "worker_shutdown":
                    self.idle_workers = max(0, self.idle_workers - 1)
                    self.active_workers.pop(wid, None)
                elif job_id:
                    if st_type == "job_start":
                        await self._handle_job_start(st, wid, job_id)
                    elif st_type == "job_progress":
                        await self._handle_job_progress(st, job_id)
                    elif st_type == "job_done":
                        await self._handle_job_done(job_id)
                    elif st_type == "job_error":
                        await self._handle_job_error(st, job_id)

            except Exception as e:
                logger.exception(
                    "Status loop encountered an error: %s", e, exc_info=True
                )
                await asyncio.sleep(1)

    async def cancel_job(self, job_id: str) -> None:
        """Force kills the worker processing this job and cleans up state."""
        wid = self.worker_job_map.pop(job_id, None)
        if wid and wid in self.active_workers:
            p = self.active_workers[wid]
            if p.is_alive():
                p.terminate()
                p.join(timeout=1)
            self.active_workers.pop(wid, None)
            self.idle_workers = max(0, self.idle_workers - 1)

        local_dir = str(JOBS_DIR / job_id)
        await delete_job_files(job_id, local_dir)

        try:
            async with get_db() as session:
                job = await session.get(Job, job_id)
                if job:
                    await session.delete(job)
                    await session.commit()
        except Exception as e:
            logger.exception("Failed to delete cancelled job %s from DB: %s", job_id, e)

        await self.broadcast(
            job_id, {"status": JobStatus.ERROR.value, "error": "Job cancelled"}
        )

    def shutdown(self) -> None:
        self._running = False
        for _ in range(len(self.active_workers)):
            self.task_queue.put(None)
        self.status_queue.put(None)

        for p in self.active_workers.values():
            p.join(timeout=2)
            if p.is_alive():
                p.terminate()

        self.task_queue.close()
        self.status_queue.close()


cluster = ClusterManager()
