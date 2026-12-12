
import os
import smtplib
import ssl
from dotenv import load_dotenv

load_dotenv()

try:
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
        server.set_debuglevel(1)

        server.ehlo()
        server.starttls(context=ssl.create_default_context())
        server.ehlo()

        print("TLS connection established")

        server.login(
            os.getenv("SMTP_EMAIL"),
            os.getenv("SMTP_PASSWORD")
        )

        print("Gmail authentication successful!")

except Exception as e:
    print(type(e).__name__, str(e))
