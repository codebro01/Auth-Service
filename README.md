# Auth Service API

A production-ready authentication microservice built with **FastAPI**, **PostgreSQL**, and **Redis**.

## Features

- **JWT Authentication** — short-lived access tokens (15 min) + long-lived refresh tokens (7 days)
- **Refresh Token Rotation** — each refresh issues a new token pair; old tokens are invalidated
- **Email Verification** — token-based email confirmation on registration
- **Password Reset** — secure time-limited reset links via email
- **Two-Factor Authentication (2FA)** — TOTP-based (Google Authenticator compatible)
- **Google OAuth2** — sign in with Google
- **Role-Based Access Control** — `user`, `moderator`, `admin` roles
- **Token Blacklisting** — Redis-backed logout and token revocation
- **Admin Panel Endpoints** — list users, update roles, deactivate accounts

## Tech Stack

- **FastAPI** — web framework
- **PostgreSQL** + **SQLAlchemy** — persistent storage
- **Redis** — token store, blacklist, temp session storage
- **python-jose** — JWT encoding/decoding
- **passlib + bcrypt** — password hashing
- **pyotp** — TOTP 2FA
- **httpx** — async HTTP for OAuth calls
- **Alembic** — database migrations

## Project Structure

```
app/
├── api/v1/endpoints/
│   ├── auth.py          # register, login, refresh, logout, 2FA, OAuth
│   └── users.py         # profile, admin user management
├── core/
│   ├── config.py        # settings from .env
│   ├── security.py      # JWT utils, get_current_user, require_roles
│   ├── email.py         # email sending (verification + reset)
│   └── redis.py         # redis client + helpers
├── db/session.py        # db engine + get_db
├── models/user.py       # User model
├── schemas/user.py      # Pydantic schemas
├── services/
│   ├── auth_service.py  # core auth logic
│   └── oauth_service.py # Google OAuth2 flow
└── main.py
```

## Getting Started

```bash
git clone <repo-url>
cd authservice
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# fill in DATABASE_URL, REDIS_URL, SECRET_KEY, SMTP_*, GOOGLE_*

alembic upgrade head
uvicorn app.main:app --reload
```

Swagger docs: `http://localhost:8000/docs`

## API Reference

### Auth
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register` | Register new user |
| GET | `/api/v1/auth/verify-email?token=` | Verify email |
| POST | `/api/v1/auth/login` | Login, returns tokens or 2FA prompt |
| POST | `/api/v1/auth/login/2fa` | Complete login with TOTP code |
| POST | `/api/v1/auth/refresh` | Refresh access token |
| POST | `/api/v1/auth/logout` | Revoke refresh token |
| POST | `/api/v1/auth/forgot-password` | Send password reset email |
| POST | `/api/v1/auth/reset-password` | Reset password with token |
| POST | `/api/v1/auth/change-password` | Change password (authenticated) |
| POST | `/api/v1/auth/2fa/enable` | Get TOTP QR code |
| POST | `/api/v1/auth/2fa/confirm` | Activate 2FA after scanning |
| POST | `/api/v1/auth/2fa/disable` | Disable 2FA |
| GET | `/api/v1/auth/oauth/google` | Redirect to Google login |
| GET | `/api/v1/auth/oauth/google/callback` | Handle Google OAuth callback |

### Users
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/api/v1/users/me` | Any | Get own profile |
| PATCH | `/api/v1/users/me` | Any | Update own profile |
| GET | `/api/v1/users/` | Admin | List all users |
| GET | `/api/v1/users/{id}` | Admin | Get user by ID |
| PATCH | `/api/v1/users/{id}/role` | Admin | Update user role |
| PATCH | `/api/v1/users/{id}/deactivate` | Admin | Deactivate user |

## Token Flow

```
Register → verify email → login → { access_token, refresh_token }
          ↓
    access expires (15min) → POST /refresh → new token pair
          ↓
    logout → refresh token deleted from Redis
```

## 2FA Flow

```
POST /2fa/enable   → returns secret + QR URI
Scan with Google Authenticator
POST /2fa/confirm  → activates 2FA with first code

Next login:
POST /login → { requires_2fa: true, temp_token }
POST /login/2fa?temp_token=... { code } → { access_token, refresh_token }
```
