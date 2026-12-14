import os
from minio import Minio
from dotenv import load_dotenv

load_dotenv()


def get_minio_client():
    client = Minio(
        endpoint=os.getenv("MINIO_ENDPOINT"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true"
    )

    return client


def test_minio_connection():
    client = get_minio_client()

    bucket_name = os.getenv("MINIO_BUCKET")

    if client.bucket_exists(bucket_name):
        print(f"Successfully connected! Bucket '{bucket_name}' exists.")
    else:
        print(f"Connected, but bucket '{bucket_name}' does not exist.")


if __name__ == "__main__":
    test_minio_connection()
