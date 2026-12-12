import secrets
import hashlib

from pwdlib import PasswordHash


# Create the password hashing utility
password_hash = PasswordHash.recommended()


# Hash a password before storing it in PostgreSQL
def hash_password(password: str) -> str:
    return password_hash.hash(password)


# Verify an entered password against its stored hash
def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


# Generate a secure random session token
def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


# Hash the session token before storing it in PostgreSQL
def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
# generate a random otp
def generate_otp():
    return f"{secrets.randbelow(1000000):06d}"
def hash_otp(otp:str):
    return hashlib.sha256(otp.encode()).hexdigest()