import os
import boto3
import asyncio
from typing import Optional
from dotenv import load_dotenv
import logging
from botocore.exceptions import ClientError
from src.core.config import FILE_AUDIO, FILE_METADATA

logger = logging.getLogger("Kokoro-TTS.Storage")

load_dotenv()

ENV = os.getenv("ENV", "development")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION_NAME = os.getenv("AWS_REGION_NAME", "us-east-1")
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")

_s3_client = None

def get_s3_client():
    global _s3_client
    if not _s3_client:
        _s3_client = boto3.client(
            "s3",
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION_NAME,
        )
    return _s3_client

def _upload_sync(job_id: str, local_dir: str):
    if not S3_BUCKET_NAME:
        return
    s3 = get_s3_client()
    for filename in [FILE_AUDIO, FILE_METADATA]:
        local_path = os.path.join(local_dir, filename)
        if os.path.exists(local_path):
            s3_key = f"jobs/{job_id}/{filename}"
            s3.upload_file(local_path, S3_BUCKET_NAME, s3_key)
            os.remove(local_path)
    try:
        os.rmdir(local_dir)
    except OSError:
        pass

async def upload_job_files(job_id: str, local_dir: str) -> None:
    if ENV != "production":
        return
    await asyncio.to_thread(_upload_sync, job_id, local_dir)

def _get_url_sync(job_id: str, filename: str) -> str:
    s3 = get_s3_client()
    s3_key = f"jobs/{job_id}/{filename}"
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": S3_BUCKET_NAME, "Key": s3_key},
        ExpiresIn=3600,
    )

async def get_job_file_url(job_id: str, filename: str) -> str:
    if ENV != "production" or not S3_BUCKET_NAME:
        return f"/jobs/{job_id}/{filename}"
    return await asyncio.to_thread(_get_url_sync, job_id, filename)

def _delete_sync(job_id: str, local_dir: str):
    if ENV == "production" and S3_BUCKET_NAME:
        s3 = get_s3_client()
        for filename in [FILE_AUDIO, FILE_METADATA]:
            s3_key = f"jobs/{job_id}/{filename}"
            try:
                s3.delete_object(Bucket=S3_BUCKET_NAME, Key=s3_key)
            except ClientError as e:
                logger.exception("Failed to delete %s from S3: %s", s3_key, e)

    for filename in [FILE_AUDIO, FILE_METADATA]:
        local_path = os.path.join(local_dir, filename)
        if os.path.exists(local_path):
            os.remove(local_path)
    try:
        os.rmdir(local_dir)
    except OSError:
        pass

async def delete_job_files(job_id: str, local_dir: str) -> None:
    await asyncio.to_thread(_delete_sync, job_id, local_dir)
