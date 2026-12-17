import uuid
from io import BytesIO
from urllib.parse import urlparse

import qrcode
from qrcode.image.svg import SvgPathImage

from app.integrations.minio_client import (
    ensure_bucket_exists,
    get_minio_bucket,
    get_minio_client,
    get_minio_public_base_url,
)


def validate_qr_url(url: str) -> str:
    parsed_url = urlparse(url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
        raise ValueError("A valid HTTP or HTTPS URL is required")
    return url


def _build_qr(url: str) -> qrcode.QRCode:
    validate_qr_url(url)
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr


def generate_qr_png_bytes(url: str) -> bytes:
    """Generate a print-sized QR PNG image encoding url."""
    qr = _build_qr(url)
    qr_image = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    qr_image.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_qr_svg_bytes(url: str) -> bytes:
    """Generate a scalable QR SVG image encoding url."""
    qr = _build_qr(url)
    qr_image = qr.make_image(image_factory=SvgPathImage)
    buffer = BytesIO()
    qr_image.save(buffer)
    return buffer.getvalue()


def upload_qr_bytes(object_name: str, payload: bytes, content_type: str) -> str:
    """Upload QR image bytes to MinIO and return its public URL."""
    client = get_minio_client()
    bucket_name = get_minio_bucket()
    ensure_bucket_exists(client, bucket_name)

    buffer = BytesIO(payload)
    client.put_object(
        bucket_name=bucket_name,
        object_name=object_name,
        data=buffer,
        length=len(payload),
        content_type=content_type,
    )

    public_base_url = get_minio_public_base_url()
    return f"{public_base_url}/{bucket_name}/{object_name}"


def fetch_qr_bytes(object_name: str) -> bytes:
    """Retrieve QR image bytes from MinIO by object key."""
    client = get_minio_client()
    bucket_name = get_minio_bucket()
    response = client.get_object(bucket_name, object_name)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def generate_qr_and_upload(
    url: str,
    name: str | None = None,
    file_format: str = "png",
) -> str:
    """Generate a QR code for url and upload it to MinIO."""
    fmt = file_format.lower()
    if fmt == "png":
        payload = generate_qr_png_bytes(url)
        content_type = "image/png"
    elif fmt == "svg":
        payload = generate_qr_svg_bytes(url)
        content_type = "image/svg+xml"
    else:
        raise ValueError("QR format must be 'png' or 'svg'")

    object_name = f"qr-codes/{name or uuid.uuid4()}.{fmt}"
    return upload_qr_bytes(object_name, payload, content_type)


def generate_and_store_link_qrs(short_url: str, short_code: str) -> dict[str, str]:
    """Generate both PNG and SVG QR codes for a short URL and store them in MinIO."""
    png_key = f"qr-codes/{short_code}.png"
    svg_key = f"qr-codes/{short_code}.svg"

    png_bytes = generate_qr_png_bytes(short_url)
    svg_bytes = generate_qr_svg_bytes(short_url)

    png_url = upload_qr_bytes(png_key, png_bytes, "image/png")
    upload_qr_bytes(svg_key, svg_bytes, "image/svg+xml")

    return {
        "qr_code_url": png_url,
        "qr_object_key": png_key,
        "qr_svg_object_key": svg_key,
    }
