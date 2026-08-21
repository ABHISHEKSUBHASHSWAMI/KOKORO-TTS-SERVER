"""Isolated worker process for generating TTS audio via Kokoro on Apple MPS."""

import os
import json
import queue
import multiprocessing as mp
import time
import torch
import soundfile as sf
import traceback
import subprocess
import logging
import numpy as np
from kokoro import KPipeline
from dotenv import load_dotenv

from src.core.config import JOBS_DIR, SAMPLE_RATE, REPO_ID, FILE_AUDIO, FILE_METADATA

logger = logging.getLogger("Kokoro-TTS.Worker")

load_dotenv()


def _init_device_and_pipeline() -> dict:
    """Initializes the PyTorch device and the base Kokoro pipeline."""
    if torch.cuda.is_available():
        device = "cuda"
    elif torch.backends.mps.is_available():
        device = "mps"
    else:
        device = "cpu"

    base_pipeline = KPipeline(repo_id=REPO_ID, lang_code="a")
    base_pipeline.model.to(device)
    return {"a": base_pipeline}


def _get_pipeline(voice: str, pipelines: dict) -> KPipeline:
    """Returns a cached pipeline for the requested language code."""
    lang_code = voice[0]
    if lang_code not in pipelines:
        p = KPipeline(repo_id=REPO_ID, lang_code=lang_code, model=False)
        p.model = pipelines["a"].model
        pipelines[lang_code] = p
    return pipelines[lang_code]


def _save_audio_and_metadata(
    job_dir: os.PathLike, final_audio: np.ndarray, chunk_metadata: list
) -> None:
    """Saves the generated audio to wav, converts to mp3, and saves metadata."""
    wav_path = job_dir / "audio.wav"
    mp3_path = job_dir / FILE_AUDIO

    sf.write(str(wav_path), final_audio, SAMPLE_RATE)

    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(wav_path), "-b:a", "192k", str(mp3_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
            text=True,
        )
    except subprocess.CalledProcessError as e:
        logger.exception("FFmpeg conversion failed: %s", e.stderr)
        raise RuntimeError("Failed to convert audio to MP3 format.") from e
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)

    meta_path = job_dir / FILE_METADATA
    total_duration = round(len(final_audio) / SAMPLE_RATE, 3)
    with open(meta_path, "w") as f:
        json.dump(
            {
                "sample_rate": SAMPLE_RATE,
                "total_duration_sec": total_duration,
                "chunks": chunk_metadata,
            },
            f,
            indent=2,
        )


def _process_job(
    task: dict, pipelines: dict, status_queue: mp.Queue, worker_id: int
) -> None:
    """Processes a single TTS job request."""
    job_id = task["job_id"]
    text = task["text"]
    voice = task["voice"]
    speed = task["speed"]

    status_queue.put(
        {
            "type": "job_start",
            "id": worker_id,
            "job_id": job_id,
            "total_chars": len(text),
        }
    )

    job_dir = JOBS_DIR / job_id
    os.makedirs(job_dir, exist_ok=True)

    try:
        pipeline = _get_pipeline(voice, pipelines)
        generator = pipeline(text, voice=voice, speed=speed)

        all_audio = []
        chunk_metadata = []
        current_samples = 0
        chars_processed = 0

        for i, (gs, ps, audio) in enumerate(generator):
            all_audio.append(audio)
            chunk_samples = len(audio)
            duration_sec = round(chunk_samples / SAMPLE_RATE, 3)

            chunk_metadata.append(
                {
                    "chunk_index": i,
                    "text": gs,
                    "phonemes": ps,
                    "duration_sec": duration_sec,
                    "start_sample": current_samples,
                    "end_sample": current_samples + chunk_samples,
                }
            )
            current_samples += chunk_samples
            chars_processed += len(gs)

            status_queue.put(
                {
                    "type": "job_progress",
                    "id": worker_id,
                    "job_id": job_id,
                    "chars_processed": chars_processed,
                }
            )

        if not all_audio:
            raise ValueError("No audio generated.")

        final_audio = np.concatenate(all_audio)

        _save_audio_and_metadata(job_dir, final_audio, chunk_metadata)

        status_queue.put({"type": "job_done", "id": worker_id, "job_id": job_id})
    except Exception as e:
        status_queue.put(
            {
                "type": "job_error",
                "id": worker_id,
                "job_id": job_id,
                "error": str(e),
            }
        )


def worker_process(
    worker_id: int,
    task_queue: mp.Queue,
    status_queue: mp.Queue,
    idle_timeout: int,
) -> None:
    """
    Independent worker process. Runs on a dedicated CPU thread and interfaces
    with the PyTorch backend. Writes output audio and JSON metadata directly
    to the local filesystem.
    """
    status_queue.put({"type": "worker_booting", "id": worker_id})
    pipelines = _init_device_and_pipeline()
    status_queue.put({"type": "worker_ready", "id": worker_id})

    while True:
        try:
            task = task_queue.get(timeout=idle_timeout)
        except queue.Empty:
            status_queue.put(
                {"type": "worker_shutdown", "id": worker_id, "reason": "idle"}
            )
            break

        if task is None:  # Explicit poison pill
            status_queue.put(
                {"type": "worker_shutdown", "id": worker_id, "reason": "shutdown"}
            )
            break

        _process_job(task, pipelines, status_queue, worker_id)
