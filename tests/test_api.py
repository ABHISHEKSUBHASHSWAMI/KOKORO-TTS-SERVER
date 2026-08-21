import pytest
from httpx import AsyncClient


async def test_get_voices(async_client: AsyncClient):
    """Test the /voices endpoint returns the voice map."""
    response = await async_client.get("/voices")
    assert response.status_code == 200
    data = response.json()
    assert "American English" in data
    assert "Heart" in data["American English"]["Female"]
    assert data["American English"]["Female"]["Heart"] == "af_heart"


async def test_create_job(async_client: AsyncClient):
    """Test submitting a job to the /job endpoint."""
    payload = {"text": "Hello world", "voice": "af_heart", "speed": 1.0}
    response = await async_client.post("/job", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "job_id" in data
    assert data["status"] == "pending"


async def test_get_job_status(async_client: AsyncClient):
    """Test fetching a job's status from the SQLite DB."""
    # 1. Create job
    payload = {"text": "Test status"}
    create_resp = await async_client.post("/job", json=payload)
    job_id = create_resp.json()["job_id"]

    # 2. Check status
    get_resp = await async_client.get(f"/job/{job_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["job_id"] == job_id
    assert data["status"] == "pending"
    assert data["progress"] == 0
    assert data["total_chars"] == len("Test status")


async def test_get_job_not_found(async_client: AsyncClient):
    """Test fetching a non-existent job returns 404."""
    response = await async_client.get("/job/invalid-uuid-1234")
    assert response.status_code == 404


async def test_get_all_jobs(async_client: AsyncClient):
    """Test listing all jobs."""
    # Create two jobs
    await async_client.post("/job", json={"text": "First", "voice": "af_heart"})
    await async_client.post("/job", json={"text": "Second", "voice": "af_heart"})

    resp = await async_client.get("/jobs")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 2
    assert "job_id" in data[0]
    assert data[0]["status"] == "pending"


async def test_delete_job(async_client: AsyncClient):
    """Test deleting a job."""
    create_resp = await async_client.post("/job", json={"text": "To be deleted"})
    job_id = create_resp.json()["job_id"]

    del_resp = await async_client.delete(f"/job/{job_id}")
    assert del_resp.status_code == 200
    assert del_resp.json()["status"] == "deleted"

    get_resp = await async_client.get(f"/job/{job_id}")
    assert get_resp.status_code == 404


async def test_restart_job(async_client: AsyncClient):
    """Test restarting a job."""
    create_resp = await async_client.post("/job", json={"text": "To be restarted"})
    job_id = create_resp.json()["job_id"]

    restart_resp = await async_client.post(f"/job/{job_id}/restart")
    assert restart_resp.status_code == 200
    assert restart_resp.json()["status"] == "pending"
    assert restart_resp.json()["job_id"] == job_id
