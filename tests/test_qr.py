from app.services.qr_service import generate_qr_and_upload

url = "https://www.google.com"

try:
    image_url = generate_qr_and_upload(url)
    print("QR uploaded successfully!")
    print("QR Image URL:", image_url)

except Exception as e:
    print("Error:", e)