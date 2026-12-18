# Production Deployment Guide — Baripada Car Spa (Render Free + Neon Free)

Approved zero-cost production architecture:
- **Source Control**: Private GitHub repository (`Biswajit-paikira/Baripada_Car-_Spa`, branch `main`)
- **Application Hosting**: **Render Free** Web Service (Python runtime, free `*.onrender.com` HTTPS subdomain)
- **Database**: **Neon Free** external serverless PostgreSQL (`DATABASE_URL` with TLS `sslmode=require`)

---

## 1. Entry Point & Runtime Commands

- **FastAPI ASGI Application**: `app.main:app` in [app/main.py](app/main.py)
- **Local Development Start Command** (uses local SQLite in `data/baripada_car_spa.db`):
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

## 2. Database Architecture & Neon PostgreSQL Setup

- **Local Development**: SQLite (`sqlite:///./data/baripada_car_spa.db`) with `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `BEGIN IMMEDIATE` locking.
- **Production (Neon Free PostgreSQL)**:
  1. Create a free project and database (e.g., `neondb`) in **Neon Console**.
  2. Copy the **pooled** or **direct** PostgreSQL connection string (`postgresql://...` with `sslmode=require`).
  3. `app/config.py` normalizes `postgres://` and `postgresql://` to `postgresql+psycopg://` for SQLAlchemy 2.x + `psycopg[binary]`.
  4. `app/database.py` configures `pool_pre_ping=True`, `pool_recycle=240`, `pool_size=5`, `max_overflow=5` to handle Neon's idle auto-suspend cleanly.
  5. `app/services/booking_service.py` uses `SELECT ... FOR UPDATE` row locking on PostgreSQL to prevent concurrent double-booking.
  6. On first boot (`lifespan` in `app/main.py`), `ensure_schema_ready(engine)` creates all tables (`Base.metadata.create_all`) and applies non-destructive additive `ALTER TABLE` checks, and `seed_database(db)` seeds initial business settings (`PIN 757002`, `9040071761`, `08:00–21:00`), vehicle categories, services, and the initial administrator account (only when tables/rows are missing).

> **Important**: Never run local development against your Neon production `DATABASE_URL` unless intentionally performing maintenance or recovery. Keep `.env` pointing to local SQLite (or unset) on your laptop.

---

## 3. Environment Variables (Render Dashboard)

Set these securely in **Render Dashboard → Environment** (never commit real secrets to Git):

| Variable | Required | Value / Instructions |
|---|---|---|
| `PYTHON_VERSION` | Yes | `3.12.3` (set in `render.yaml`) |
| `APP_NAME` | Yes | `Baripada Car Spa` |
| `APP_ENV` | Yes | `production` (forces `DEBUG=false`, disables `/api/docs` & `/openapi.json`, sets `Secure` session cookies) |
| `DEBUG` | Yes | `false` |
| `DATABASE_URL` | Yes | Neon PostgreSQL connection string (`postgresql://...?sslmode=require`) |
| `SECRET_KEY` | Yes | Strong 64-char random hex secret (`generateValue: true` in `render.yaml`) |
| `SESSION_COOKIE_NAME` | Recommended | `bcs_admin_session` |
| `SESSION_MAX_AGE_SECONDS` | Recommended | `43200` (12 hours) |
| `ADMIN_INITIAL_NAME` | First boot | `Baripada Car Spa Owner` |
| `ADMIN_INITIAL_EMAIL` | First boot | Your owner login email for `/admin/login` |
| `ADMIN_INITIAL_PASSWORD` | First boot | Strong unique password (min 12 chars; startup refuses boot in production if omitted or left as the example placeholder when no admin exists) |
| `SITE_BASE_URL` | Yes | Your Render HTTPS URL (e.g., `https://baripada-car-spa.onrender.com`) |

---

## 4. Persistent Storage for Uploaded Service Images (Render Free)

Render Free web services use an **ephemeral container filesystem** (local files written at runtime are lost on restarts/deploys) and do not support Render Persistent Disks.

To make admin-uploaded service photos persistent at zero cost:
- `POST /api/admin/services/upload-image` converts uploaded images to compressed WebP (`max width 960px`) and stores them in the **`stored_images`** table inside your persistent **Neon PostgreSQL** database (`LargeBinary`), returning `/api/media/<filename>`.
- `GET /api/media/<filename>` serves these images with immutable caching headers.
- Pre-bundled branding and default service assets under `app/static/assets/` remain tracked in Git.
- Admins can also paste any external `https://...` image URL directly into a service's Image URL field.

---

## 5. Health Check & Render Free Behavior

- **Endpoint**: `GET /api/health` (`healthCheckPath: /api/health` in `render.yaml`)
- Executes `SELECT 1` against Neon PostgreSQL and returns `200 OK` when healthy or `503` if unreachable.
- **Render Free cold starts**: Render Free spins down web services after ~15 minutes of inactivity; the first request after sleep takes ~20–50 seconds while Render wakes the service and Neon wakes compute.

---

## 6. Database Backup & Restore Procedure (Neon PostgreSQL + Local SQLite)

### A. Neon PostgreSQL Backups (Requires PostgreSQL client tools `pg_dump` / `pg_restore`)
1. **Create a compressed backup** (paste your Neon connection string only in your terminal session, never commit it):
   ```bash
   pg_dump "postgresql://USER:PASSWORD@HOST/neondb?sslmode=require" \
     --format=custom --no-owner --no-acl \
     -f "bcs_neon_backup_$(date +%Y%m%d_%H%M%S).dump"
   ```
   Or plain SQL format:
   ```bash
   pg_dump "postgresql://USER:PASSWORD@HOST/neondb?sslmode=require" \
     --no-owner --no-acl \
     -f "bcs_neon_backup_$(date +%Y%m%d_%H%M%S).sql"
   ```
2. **Restore from a `.dump` backup** into a clean/target Neon database:
   ```bash
   pg_restore --clean --if-exists --no-owner --no-acl \
     -d "postgresql://USER:PASSWORD@TARGET_HOST/neondb?sslmode=require" \
     bcs_neon_backup_YYYYMMDD_HHMMSS.dump
   ```
   Or from `.sql`:
   ```bash
   psql "postgresql://USER:PASSWORD@TARGET_HOST/neondb?sslmode=require" -f bcs_neon_backup_YYYYMMDD_HHMMSS.sql
   ```
3. **Neon Console Restore**: Neon Free also provides instant point-in-time history/branching within the free tier retention window inside the Neon Console.
4. **Best practice**: Take a `pg_dump` backup locally before major updates, schema changes, or manual recovery.

### B. Local SQLite Backup
```bash
sqlite3 data/baripada_car_spa.db ".backup 'data_backup_$(date +%Y%m%d_%H%M%S).db'"
```

---

## 7. Admin Password Recovery Without Render Shell (Render Free Plan)

Render Free web services do **not** provide interactive Shell access (`Render Shell` requires a paid plan). Because Neon PostgreSQL is an external TLS-accessible database, you can run the free owner CLI recovery safely from your **local trusted terminal** against Neon:

1. Ensure `.env` on your laptop does not leak or store production credentials.
2. Run the recovery CLI by passing the Neon `DATABASE_URL` in a **single temporary command** (prefixing with a leading space in bash avoids shell history if `HISTCONTROL=ignorespace` is enabled, or run `history -d $(history 1)` afterward):
   ```bash
    DATABASE_URL="<NEON_POSTGRES_CONNECTION_STRING>" .venv/bin/python -m app.recover_admin
   ```
3. **Verify the printed target before entering anything**:
   - Confirm `Database` shows `postgresql+psycopg (<your-neon-host>/neondb)` (credentials are masked automatically and never printed).
   - Confirm `Matched admin` shows your expected `id` and `email`.
4. Enter and confirm the new password (hidden input, minimum 12 non-whitespace characters) and type `RESET` to confirm.
5. This updates only `password_hash` and increments `session_version` (invalidating all prior admin sessions) without modifying bookings, customers, services, settings, or admin email.

*(For local SQLite recovery, run `.venv/bin/python -m app.recover_admin` without setting `DATABASE_URL`.)*

---

## 8. Production Security Checklist

- `APP_ENV=production` disables `debug`, `/api/docs`, and `/openapi.json`.
- `SECRET_KEY` and strong `ADMIN_INITIAL_PASSWORD` are required in production.
- Passwords hashed with PBKDF2-HMAC-SHA256 (`260,000` iterations + random 16-byte salt).
- Admin sessions use signed `HttpOnly`, `SameSite=Lax`, `Secure` (HTTPS) cookies with `session_version` invalidation on password change/recovery.
- Mutating admin API routes enforce `X-CSRF-Token` validation.
- Admin login enforces per-IP rate limiting (10 failures / 5 minutes).
- Security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, and `Cache-Control: no-store` on `/admin*`) attached to responses.
