import os
import smtplib
from dotenv import load_dotenv

load_dotenv()

try:
    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        timeout=20
    ) as server:

        server.login(
            os.getenv("SMTP_EMAIL"),
            os.getenv("SMTP_PASSWORD")
        )

        print("Gmail authentication successful!")

except Exception as e:
    print(type(e).__name__, e)