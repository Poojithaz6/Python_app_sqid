'''from app.services.qr_service import generate_qr_and_upload

url = "https://www.google.com"

try:
    image_url = generate_qr_and_upload(url)
    print("QR uploaded successfully!")
    print("QR Image URL:", image_url)

except Exception as e:
    print("Error:", e)'''
import os
from dotenv import load_dotenv

from app.services.qr_service import generate_qr_and_upload

load_dotenv()

BASE_URL = os.getenv("SNIP_PUBLIC_BASE_URL")

if not BASE_URL:
    raise ValueError("SNIP_PUBLIC_BASE_URL is missing from .env")

# URLs for which we want QR codes
urls = {
    "SNIP Home Page": f"{BASE_URL}/",
    "SNIP Swagger UI": f"{BASE_URL}/docs",
}

for name, url in urls.items():
    try:
        image_url = generate_qr_and_upload(url)

        print(f"\n{name}")
        print(f"Original URL: {url}")
        print(f"QR Image URL: {image_url}")

    except Exception as e:
        print(f"Failed to generate QR for {name}: {e}")