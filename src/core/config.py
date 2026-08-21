"""Configuration settings for the Kokoro TTS Cluster."""

import os
from pathlib import Path
from enum import Enum
import logging
from dotenv import load_dotenv

load_dotenv()

# Central Logging Configuration
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("Kokoro-TTS")

# Base Paths
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
JOBS_DIR = DATA_DIR / "jobs"

# Bootstrap directories
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(JOBS_DIR, exist_ok=True)

# Database Config
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/kokorotts")
SYNC_DATABASE_URL = os.getenv("SYNC_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/kokorotts")

# Cluster Settings
MAX_WORKERS = 24
IDLE_TIMEOUT = 5

# Audio Generation
SAMPLE_RATE = 24000
REPO_ID = "hexgrad/Kokoro-82M"

# Constants
FILE_AUDIO = "audio.mp3"
FILE_METADATA = "metadata.json"


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"
