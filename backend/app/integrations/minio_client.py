import os
from dotenv import load_dotenv
from minio import Minio

from app.core import config

load_dotenv()


def get_minio_bucket() -> str:
    bucket = os.getenv("MINIO_BUCKET") or config.MINIO_BUCKET
    if not bucket:
        raise RuntimeError("MINIO_BUCKET is not configured")
    return bucket


def get_minio_public_base_url() -> str:
    base_url = os.getenv("MINIO_PUBLIC_BASE_URL") or config.MINIO_PUBLIC_BASE_URL
    if not base_url:
        raise RuntimeError("MINIO_PUBLIC_BASE_URL is not configured")
    return base_url.rstrip("/")


def get_minio_client() -> Minio:
    endpoint = os.getenv("MINIO_ENDPOINT") or config.MINIO_ENDPOINT
    access_key = os.getenv("MINIO_ACCESS_KEY") or config.MINIO_ACCESS_KEY
    secret_key = os.getenv("MINIO_SECRET_KEY") or config.MINIO_SECRET_KEY
    secure_raw = os.getenv("MINIO_SECURE")
    secure = (
        secure_raw.lower() == "true"
        if secure_raw is not None
        else config.MINIO_SECURE
    )

    if not endpoint or not access_key or not secret_key:
        raise RuntimeError("MinIO connection configuration is incomplete")

    return Minio(
        endpoint=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        secure=secure,
    )


def ensure_bucket_exists(client: Minio, bucket_name: str) -> None:
    if not client.bucket_exists(bucket_name):
        client.make_bucket(bucket_name)


def test_minio_connection() -> bool:
    client = get_minio_client()
    bucket_name = get_minio_bucket()
    exists = client.bucket_exists(bucket_name)
    if exists:
        print(f"Successfully connected! Bucket '{bucket_name}' exists.")
    else:
        print(f"Connected, but bucket '{bucket_name}' does not exist.")
    return exists


if __name__ == "__main__":
    test_minio_connection()
