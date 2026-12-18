# Production & Render Deployment Guide — Baripada Car Spa

This document explains how to prepare the repository for GitHub, configure a managed PostgreSQL database, and deploy **Baripada Car Spa** safely on Render.

---

## 1. Entry Point & Runtime Commands

- **FastAPI ASGI Application**: `app.main:app` in [app/main.py](app/main.py)
- **Local Development Start Command**:
  ```bash
  .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
  ```
- **Render Build Command**:
  ```bash
  pip install -r requirements.txt
  ```
- **Render Start Command**:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"
  ```

---

## 2. Database Architecture & Persistence

- **Development**: SQLite (`sqlite:///./data/baripada_car_spa.db`) with `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `BEGIN IMMEDIATE` slot locking.
- **Production (Recommended / Configured in `render.yaml`)**: **PostgreSQL** (`psycopg[binary]`).
  - Render's ephemeral local filesystem resets across deploys/restarts; SQLite on ephemeral disk **will lose bookings and settings on redeploy**.
  - Render Managed PostgreSQL (`DATABASE_URL`) preserves all bookings, pickup requests, customers, services, prices, enquiries, and business settings across restarts and redeployments.
  - `app/config.py` automatically normalizes Render's `postgres://` and `postgresql://` URLs to `postgresql+psycopg://` for SQLAlchemy 2.x.
  - `app/services/booking_service.py` uses `SELECT ... FOR UPDATE` row locking on PostgreSQL to prevent concurrent double-booking.
  - `app/database.py` runs `ensure_schema_ready(engine)` on startup (`Base.metadata.create_all` + non-destructive additive `ALTER TABLE` column checks) and `app/seed.py` seeds defaults idempotently only when missing.

---

## 3. Environment Variables

Configure these in the Render Dashboard (never commit real values to Git):

| Variable | Required in Prod | Description |
|---|---|---|
| `APP_ENV` | Yes | Set to `production` (forces `DEBUG=false`, disables `/api/docs` & `/openapi.json`, enforces `Secure` session cookies). |
| `DEBUG` | Yes | Set to `false`. |
| `DATABASE_URL` | Yes | PostgreSQL connection string (auto-injected from `baripada-car-spa-db` in `render.yaml`). |
| `SECRET_KEY` | Yes | Strong 64-char hex signing secret (auto-generated in `render.yaml`). |
| `SESSION_COOKIE_NAME` | Recommended | Default `bcs_admin_session`. |
| `SESSION_MAX_AGE_SECONDS` | Recommended | Default `43200` (12 hours). |
| `ADMIN_INITIAL_NAME` | First boot | Initial owner display name. |
| `ADMIN_INITIAL_EMAIL` | First boot | Owner login email for `/admin/login`. |
| `ADMIN_INITIAL_PASSWORD` | First boot | Strong unique owner password (startup raises an error in production if omitted or left as the example placeholder when no admin exists). |
| `SITE_BASE_URL` | Yes | Public `https://...` URL (e.g., `https://baripada-car-spa.onrender.com`) for canonical tags, Open Graph metadata, and `sitemap.xml`. |

---

## 4. Health Check

- **Endpoint**: `GET /api/health`
- Verifies active database connectivity (`SELECT 1`). Returns `200 OK` when healthy and `503 Service Unavailable` if the database is unreachable. Configured as `healthCheckPath: /api/health` in `render.yaml`.

---

## 5. GitHub Preparation Steps

1. Confirm `.gitignore` excludes `.env`, `data/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `Images/`, and `app/static/assets/services/uploads/`.
2. Initialize Git and verify no secrets or local DB files are staged:
   ```bash
   git init
   git status
   ```
3. Commit code, `requirements.txt`, `.env.example`, `render.yaml`, and bundled `app/static/assets/`, then push to a private or public GitHub repository.
4. Connect the GitHub repository in Render via **New → Blueprint** (`render.yaml`).

---

## 6. Production Security Checklist

- `APP_ENV=production` forces `debug=False` and disables Swagger/OpenAPI endpoints (`/api/docs`, `/openapi.json`).
- `SECRET_KEY` is required from environment in production (no static fallback).
- Initial admin creation refuses startup in production if `ADMIN_INITIAL_PASSWORD` is missing or left as the example placeholder.
- Passwords hashed with PBKDF2-HMAC-SHA256 (`260,000` iterations + random salt).
- Admin sessions stored in `HttpOnly`, `SameSite=Lax`, `Secure` (in production HTTPS) signed cookies.
- All mutating admin endpoints (`/api/admin/*`) enforce `X-CSRF-Token` validation.
- Admin login includes per-IP rate limiting (10 failed attempts / 5 minutes).
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, and `Cache-Control: no-store` on `/admin*`) attached to responses.

---

## 7. Free Owner-Controlled Password Recovery (CLI)

If the owner forgets the administrator password, no paid SMS/OTP provider or public reset endpoint is needed. Run the built-in recovery CLI from a trusted server shell:

- **Local Development**:
  ```bash
  .venv/bin/python -m app.recover_admin
  ```
- **Production Server (e.g., Render Web Service Shell)**:
  ```bash
  python -m app.recover_admin
  ```

### Verification & Safety Steps
1. Ensure you run the command **in the target environment** (running it locally updates only your local SQLite file, never Render's PostgreSQL database).
2. Before prompting for confirmation, the CLI prints the `Environment` (`APP_ENV`) and a **credential-free** `Database` summary (host/port/database name or SQLite file path) plus the matched administrator `id` and `email`. Verify these match your intended target.
3. Enter the new password (hidden terminal input, minimum 12 non-whitespace characters) and confirm it.
4. Type `RESET` when prompted to apply the change. The CLI updates only `password_hash` and increments `session_version` (invalidating all prior admin sessions), without modifying any bookings, customers, services, settings, or admin email.
