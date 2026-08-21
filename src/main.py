"""Main entrypoint for the FastAPI application."""

import asyncio
from fastapi import FastAPI
from contextlib import asynccontextmanager

from src.core.db import init_db
from src.services.manager import cluster
from src.api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events for the FastAPI application."""
    # Startup actions
    await init_db()
    _ = asyncio.create_task(cluster.status_loop())
    yield
    # Shutdown actions
    cluster.shutdown()


from fastapi.staticfiles import StaticFiles

app = FastAPI(
    title="Kokoro-TTS Server",
    description="Next-Generation Cross-Platform Speech Synthesis Cluster. \n\nCheck out the UI at `/` and the WebSocket endpoint at `/ws/status/{job_id}`.",
    version="1.0.0",
    lifespan=lifespan,
)


app.include_router(router)

# Mount jobs output for audio playback
app.mount("/jobs", StaticFiles(directory="data/jobs"), name="jobs")

# Mount public UI
app.mount("/", StaticFiles(directory="public", html=True), name="public")
