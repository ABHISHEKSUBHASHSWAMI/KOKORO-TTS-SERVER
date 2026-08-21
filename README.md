# KokoroTTS Server

**Next-Generation Cross-Platform Speech Synthesis Cluster**

A highly scalable, asynchronous Text-to-Speech (TTS) job engine which wraps the state-of-the-art Kokoro TTS model in a modular, robust, and enterprise-grade Python architecture.

Unlike synchronous HTTP TTS APIs that block threads and crash under load, it operates as an independent cluster manager with a multiprocessing pool of isolated workers, PostgreSQL persistence, and zero-polling WebSockets for real-time progress streaming.

---

## Features

- **Hardware Agnostic**: Automatically detects and utilizes CUDA (Nvidia), MPS (Apple Silicon), or seamlessly falls back to CPU for inference.
- **Async Job Engine**: Fire-and-forget `POST /job` endpoint that instantly delegates work to a background queue.
- **Lazy Worker Scaling**: The ClusterManager utilizes an O(1) event-driven architecture, instantly scaling up to 24 isolated worker processes only when needed, and destroying them to garbage collect VRAM after 5 seconds of inactivity.
- **Cloud Storage Integration**: Built-in S3 support using boto3 in non-blocking thread pools. When ENV=production, audio and metadata are uploaded to AWS S3, and presigned URLs are served to the API. In ENV=development, local storage is used.
- **Job Lifecycle API**: Complete CRUD control. Cancel running jobs (which kills the underlying OS process), restart jobs, and list paginated history.
- **Zero-Polling WebSockets**: Stream character-level progress and ETA updates directly to clients in real-time.
- **Minimalist Web UI**: Includes a responsive, glassmorphism Web UI served directly from the FastAPI root to test speech generation visually.

---

## Architecture Overview

```
.
├── alembic/          # Database migration environment
├── src/
│   ├── api/          # FastAPI routes, WebSockets, and Pydantic models
│   ├── core/         # Global config, DB initialization, S3 storage, and Voice Maps
│   ├── services/     # Cluster manager, async PubSub, and worker processes
│   └── main.py       # Application lifespan and entrypoint
├── public/           # Static Web UI (index.html)
├── data/             # Persistent storage (audio outputs)
├── tests/            # Unit testing suite
├── scripts/          # ML Model processing and conversion tools
├── alembic.ini       # Alembic configuration
├── server.py         # Uvicorn runner
└── requirements.txt  # Dependencies
```

---

## Installation

Kokoro-TTS server requires **ffmpeg** (for MP3 conversion), **espeak-ng** (for Kokoro phonemization), and **PostgreSQL**.

### 1. System Dependencies

**macOS** (Using Homebrew)
```bash
brew install ffmpeg espeak postgresql
```

**Ubuntu / Debian Linux**
```bash
sudo apt-get update
sudo apt-get install -y ffmpeg espeak-ng postgresql
```

**Windows**
We recommend using [winget](https://learn.microsoft.com/en-us/windows/package-manager/winget/) or [Chocolatey](https://chocolatey.org/):
```powershell
# Using winget
winget install ffmpeg
winget install espeak-ng
winget install PostgreSQL.PostgreSQL
```

### 2. Python Environment
Clone the repository and set up your virtual environment:
```bash
git clone https://github.com/yourusername/kokoro-tts-server.git
cd kokoro-tts-server
python -m venv .venv

# On macOS/Linux:
source .venv/bin/activate
# On Windows:
# ./.venv/Scripts/activate

pip install -r requirements.txt
```

### 3. Configure Environment
Copy `.env.example` to `.env`. Configure your PostgreSQL credentials (`DATABASE_URL` and `SYNC_DATABASE_URL`). Configure your AWS S3 credentials if you plan to run the cluster in `production` mode.

### 4. Database Migrations
Initialize your database schema using Alembic:
```bash
alembic upgrade head
```

---

## Running the Server

Start the application cluster using the provided runner script:

```bash
python server.py
```

- The FastAPI application will bind to `http://0.0.0.0:8000`.
- The Web UI dashboard will be available at `http://localhost:8000/`.

## API Documentation

The Kokoro-TTS Server features a robust asynchronous JSON API and WebSocket interface.

For full API documentation, request/response examples, and WebSocket event payloads, please see the [API Documentation](docs/api.md).

---

## Running Tests

The test suite uses an isolated temporary SQLite database managed via SQLAlchemy.

```bash
pytest tests/
```

---

## License
MIT License
