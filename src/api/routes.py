"""FastAPI router containing all HTTP and WebSocket endpoints."""

import uuid
import asyncio
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from src.api.models import TTSRequest
from src.services.manager import cluster
from src.core.db import get_db, Job
from src.core.voices import VOICE_MAP
from src.core.storage import get_job_file_url
from src.core.config import JobStatus, FILE_AUDIO, FILE_METADATA

router = APIRouter()


@router.get("/voices", tags=["Discovery"], summary="List available voices")
async def get_voices() -> Dict[str, Any]:
    """Returns the available Kokoro voices grouped by language and gender."""
    return VOICE_MAP


@router.post("/job", tags=["Job Lifecycle"], summary="Submit a new TTS job")
async def create_job(req: TTSRequest) -> Dict[str, str]:
    """Submit a TTS job asynchronously. Returns a job ID immediately."""
    job_id = str(uuid.uuid4())

    async with get_db() as session:
        job = Job(
            id=job_id,
            text=req.text,
            voice=req.voice,
            speed=req.speed,
            status=JobStatus.PENDING.value,
            total_chars=len(req.text)
        )
        session.add(job)
        await session.commit()

    cluster.submit_task(
        {
            "job_id": job_id,
            "text": req.text,
            "voice": req.voice,
            "speed": req.speed,
        }
    )

    return {"job_id": job_id, "status": JobStatus.PENDING.value}


@router.get("/jobs", tags=["Job Lifecycle"], summary="List all jobs")
async def get_all_jobs(status: Optional[str] = None) -> List[Dict[str, Any]]:
    """List all jobs, optionally filtered by status."""
    async with get_db() as session:
        stmt = select(Job).order_by(Job.created_at.desc()).limit(100)
        if status:
            stmt = stmt.where(Job.status == status)
        
        result = await session.execute(stmt)
        jobs = result.scalars().all()
        
        return [
            {
                "job_id": j.id,
                "status": j.status,
                "progress": j.progress,
                "total_chars": j.total_chars,
                "created_at": j.created_at,
                "text": j.text,
                "voice": j.voice,
            }
            for j in jobs
        ]


@router.get(
    "/job/{job_id}",
    tags=["Job Lifecycle"],
    summary="Fetch job status and URLs",
    responses={404: {"description": "Job not found"}},
)
async def get_job(job_id: str) -> Dict[str, Any]:
    """Poll for current job status from the database."""
    async with get_db() as session:
        job = await session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        resp: Dict[str, Any] = {
            "job_id": job.id,
            "status": job.status,
            "progress": job.progress,
            "total_chars": job.total_chars,
            "error": job.error_message,
        }

        if job.status == JobStatus.COMPLETED.value:
            resp["audio_url"] = await get_job_file_url(job_id, FILE_AUDIO)
            resp["metadata_url"] = await get_job_file_url(job_id, FILE_METADATA)

        return resp


@router.delete(
    "/job/{job_id}", tags=["Job Lifecycle"], summary="Cancel or delete a job"
)
async def delete_job(job_id: str) -> Dict[str, str]:
    """Cancel a job (kills worker if running) and delete all DB/S3 data."""
    await cluster.cancel_job(job_id)
    return {"status": "deleted", "job_id": job_id}


@router.post(
    "/job/{job_id}/restart",
    tags=["Job Lifecycle"],
    summary="Restart a failed or cancelled job",
    responses={404: {"description": "Job not found"}},
)
async def restart_job(job_id: str) -> Dict[str, str]:
    """Restarts a failed or cancelled job."""
    async with get_db() as session:
        job = await session.get(Job, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        
        text = job.text
        voice = job.voice
        speed = job.speed

    # Delete old artifacts & kill if currently running
    await cluster.cancel_job(job_id)

    # Re-insert into DB
    async with get_db() as session:
        new_job = Job(
            id=job_id,
            text=text,
            voice=voice,
            speed=speed,
            status=JobStatus.PENDING.value,
            total_chars=len(text) if text else 0
        )
        session.add(new_job)
        await session.commit()

    cluster.submit_task(
        {
            "job_id": job_id,
            "text": text,
            "voice": voice,
            "speed": speed,
        }
    )

    return {"status": JobStatus.PENDING.value, "job_id": job_id}


@router.websocket("/ws/status/{job_id}")
async def websocket_status(websocket: WebSocket, job_id: str) -> None:
    """Stream live progress events via WebSocket without polling."""
    await websocket.accept()

    queue: asyncio.Queue = asyncio.Queue()

    if job_id not in cluster.subscriptions:
        cluster.subscriptions[job_id] = []

    cluster.subscriptions[job_id].append(queue)

    try:
        # Send initial sync state from the database.
        async with get_db() as session:
            job = await session.get(Job, job_id)

        if job:
            status = job.status
            await websocket.send_json(
                {
                    "status": status,
                    "progress": job.progress,
                    "total": job.total_chars,
                }
            )

            if status in (
                JobStatus.COMPLETED.value,
                JobStatus.ERROR.value,
            ):
                await websocket.close(code=1000)
                return

        # Stream live events from the PubSub broker.
        while True:
            event = await queue.get()

            await websocket.send_json(event)

            if event.get("status") in (
                JobStatus.COMPLETED.value,
                JobStatus.ERROR.value,
            ):
                await websocket.close(code=1000)
                return

    except WebSocketDisconnect:
        pass

    finally:
        subscriptions = cluster.subscriptions.get(job_id)

        if subscriptions and queue in subscriptions:
            subscriptions.remove(queue)

        if subscriptions == []:
            del cluster.subscriptions[job_id]
