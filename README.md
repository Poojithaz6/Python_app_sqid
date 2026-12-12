# Snip – Backend

A multi-tenant team link-shortening platform built with **FastAPI** and **PostgreSQL**. Snip provides authentication, role-based user management, email verification, invitations, and Google OAuth 2.0 login.

## Tech Stack

- **Backend:** Python, FastAPI
- **Database:** PostgreSQL
- **ORM:** SQLAlchemy
- **Database Migrations:** Alembic
- **Authentication:** JWT
- **Password Hashing:** Argon2
- **Email Service:** SMTP
- **OAuth:** Google OpenID Connect (OIDC)
- **Validation:** Pydantic

## Project Structure

```text
Python_app_sqid/
│
├── app/
│   ├── main.py             # API endpoints and application entry point
│   ├── database.py         # Database connection and session management
│   ├── model.py            # SQLAlchemy database models
│   ├── schema.py           # Pydantic request and response schemas
│   ├── security.py         # Password hashing, JWT and token utilities
│   ├── email_service.py    # SMTP email functionality
│   ├── oauth.py            # Google OAuth 2.0 / OIDC logic
│   └── config.py           # Environment configuration
│
├── migrations/
│   ├── env.py
│   └── versions/
│
├── tests/
│   ├── test_auth.py
│   └── test_email.py
│
├── .env.example
├── .gitignore
├── alembic.ini
├── requirements.txt
└── README.md
```

## Features

### Authentication
- Admin registration with email verification.
- Six-digit OTP verification.
- Email and password login.
- Passwordless OTP login.
- JWT-based authentication.
- Logout and session revocation.
- Password change and password reset using a magic link.

### User Management
- Multi-tenant user management.
- Four user roles:
  - Admin
  - Coordinator
  - Member
  - Viewer
- Role-based user creation permissions.
- Company email-domain validation.
- Active and disabled user status handling.

### Invitations
- Email-based employee invitations.
- Role assignment during invitation creation.
- Single-use invitation tokens.
- Configurable invitation expiry.
- Invitation acceptance through a magic link.
- Invitation revocation.

### Google Authentication
- Google OAuth 2.0 / OpenID Connect.
- State and nonce validation.
- PKCE implementation.
- Google ID token verification.
- Existing-user account linking.

## Prerequisites

Make sure you have the following installed:

- Python 3.10+
- PostgreSQL
- Git
- SMTP credentials for sending emails
- Google OAuth credentials for Google login

## Installation and Setup

### 1. Clone the repository

```bash
git clone <your-repository-url>
cd Python_app_sqid
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**macOS / Linux**
```bash
source .venv/bin/activate
```

**Windows**
```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

Use `.env.example` as a reference.

```env
DATABASE_URL=postgresql://username:password@localhost:5432/snip_db

SMTP_HOST=
SMTP_PORT=465
SMTP_EMAIL=
SMTP_PASSWORD=

FRONTEND_URL=http://localhost:3000

JWT_SECRET_KEY=
JWT_ALGORITHM=HS256

FERNET_KEY=

GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=
```

**Important:** Never commit your `.env` file or expose your database credentials, SMTP password, JWT secret, or Google client secret.

### 5. Create the PostgreSQL database

Open PostgreSQL:

```bash
psql -U postgres
```

Create the database:

```sql
CREATE DATABASE snip_db;
```

Exit PostgreSQL:

```sql
\q
```

Make sure your `DATABASE_URL` matches your PostgreSQL username, password, host, port, and database name.

### 6. Run database migrations

Apply all migrations:

```bash
alembic upgrade head
```

Check the current migration:

```bash
alembic current
```

View available migration history:

```bash
alembic history
```

### 7. Start the FastAPI server

```bash
uvicorn app.main:app --reload
```

The backend will be available at:

```text
http://127.0.0.1:8000
```

## API Documentation

FastAPI automatically generates interactive API documentation.

- **Swagger UI:** http://127.0.0.1:8000/docs
- **ReDoc:** http://127.0.0.1:8000/redoc

Use Swagger UI to explore endpoints, provide request bodies, execute API requests, and inspect responses.

## Database Migrations

Snip uses Alembic to manage database schema changes.

To generate a migration after modifying SQLAlchemy models:

```bash
alembic revision --autogenerate -m "describe your changes"
```

Review the generated migration before applying it.

Apply the migration:

```bash
alembic upgrade head
```

## Running Tests

Run the test suite using:

```bash
pytest
```

## Security Practices

- Passwords are stored as secure hashes, not plaintext.
- OTPs and invitation tokens are stored as hashes.
- JWT secrets and OAuth credentials are kept in environment variables.
- Authentication checks validate user and tenant status.
- Role-based permissions restrict user creation.
- Google ID tokens are validated before account linking.

## Development Notes

- Keep secrets in `.env`, not in source code.
- Update `requirements.txt` when adding dependencies.
- Create Alembic migrations whenever database models change.
- Review autogenerated migrations before applying them.
- Do not commit virtual environments, cache files, or local credentials.

---

**Snip Backend**
Built with Python, FastAPI, and PostgreSQL.
