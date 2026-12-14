
import qrcode
import uuid

from io import BytesIO
from urllib.parse import urlparse

from app.integrations.minio_client import get_minio_client
import os


def generate_qr_and_upload(url: str) -> str:
    # 1. Validate the URL
    parsed_url = urlparse(url)

    if parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError("A valid HTTPS URL is required")

    # 2. Generate the QR code
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4
    )

    qr.add_data(url)
    qr.make(fit=True)

    qr_image = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    # 3. Store the image in memory
    image_buffer = BytesIO()
    qr_image.save(image_buffer, format="PNG")
    image_buffer.seek(0)

    # 4. Generate a unique object name
    object_name = f"qr-codes/{uuid.uuid4()}.png"

    # 5. Upload to MinIO
    client = get_minio_client()
    bucket_name = os.getenv("MINIO_BUCKET")

    client.put_object(
        bucket_name=bucket_name,
        object_name=object_name,
        data=image_buffer,
        length=image_buffer.getbuffer().nbytes,
        content_type="image/png"
    )

    # 6. Construct the public image URL
    public_base_url = os.getenv("MINIO_PUBLIC_BASE_URL")

    image_url = (
        f"{public_base_url.rstrip('/')}/"
        f"{bucket_name}/{object_name}"
    )

    return image_url