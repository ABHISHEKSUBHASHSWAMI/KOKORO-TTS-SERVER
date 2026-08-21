# Kokoro-TTS API Documentation

The Kokoro-TTS API provides a robust, asynchronous interface for submitting Text-to-Speech jobs, tracking their progress, and managing the cluster lifecycle.

Base URL: `http://localhost:8000`

---

## 1. Discovery

### `GET /voices`
Returns a nested dictionary of all available Kokoro TTS voices categorized by language and gender.

**Response (200 OK)**
```json
{
  "American English": {
    "Female": {
      "Heart": "af_heart",
      "Alloy": "af_alloy"
    }
  }
}
```

---

## 2. Job Lifecycle

### `POST /job`
Submit a synthesis job asynchronously. Returns a tracking ID immediately.

**Request Body**
```json
{
  "text": "The script you want to synthesize.",
  "voice": "af_heart",
  "speed": 1.0
}
```

**Response (200 OK)**
```json
{
  "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443",
  "status": "pending"
}
```

---

### `GET /jobs`
List all jobs across the cluster, ordered by creation date (newest first). Max limit is 100.

**Query Parameters**
- `status` (optional): Filter by `pending`, `processing`, `completed`, or `error`.

**Response (200 OK)**
```json
[
  {
    "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443",
    "status": "completed",
    "progress": 93,
    "total_chars": 93,
    "created_at": "2026-08-22T01:46:36",
    "text": "The script you want to synthesize.",
    "voice": "af_heart"
  }
]
```

---

### `GET /job/{job_id}`
Poll for the current status of a specific job. If the job is `completed`, this endpoint also returns the URLs (or presigned S3 URLs) to access the generated assets.

**Response (200 OK - Processing)**
```json
{
  "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443",
  "status": "processing",
  "progress": 50,
  "total_chars": 93,
  "error": null
}
```

**Response (200 OK - Completed)**
```json
{
  "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443",
  "status": "completed",
  "progress": 93,
  "total_chars": 93,
  "error": null,
  "audio_url": "/jobs/c974644e-.../audio.mp3",
  "metadata_url": "/jobs/c974644e-.../metadata.json"
}
```

---

### `DELETE /job/{job_id}`
Cancel a job. 
- If the job is `pending` or `processing`, the backend will forcibly terminate the isolated OS worker instantly and release the GPU VRAM. 
- If the job is `completed`, it will securely delete the files from the local disk (or S3 bucket).

**Response (200 OK)**
```json
{
  "status": "deleted",
  "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443"
}
```

---

### `POST /job/{job_id}/restart`
Restarts a failed, cancelled, or completed job without requiring the client to re-submit the text payload. The job is placed back into the `pending` queue.

**Response (200 OK)**
```json
{
  "status": "pending",
  "job_id": "c974644e-1a7b-4e90-909e-e42bcdfb3443"
}
```

---

## 3. Real-time Streaming

### `WS /ws/status/{job_id}`
Connect to this WebSocket endpoint immediately after creating a job to stream generation progress natively without HTTP polling overhead.

**Emitted Events**

*Initial connection:*
```json
{"status": "pending", "progress": 0, "total": 93}
```

*During generation:*
```json
{"status": "processing", "progress": 45, "total": 93}
```

*Upon Completion:*
```json
{"status": "completed"}
```

*If failed:*
```json
{"status": "error", "error": "CUDA Out of Memory"}
```
