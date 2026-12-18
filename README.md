# Baripada Car Spa — Website & Online Booking Platform

Production-ready customer website, 9-step online appointment booking engine, doorstep home pickup & drop-off workflow, and protected owner admin dashboard for **Baripada Car Spa**.

## Official Business Reference
- **Business Name**: Baripada Car Spa
- **Address**: Kusta Ashram Chak, Baripada, Odisha - 757002
- **Phone / WhatsApp**: 9040071761
- **Hours**: Open All Days | 8:00 AM – 9:00 PM (editable in Admin)
- **Google Maps Link**: https://maps.app.goo.gl/tSG5uEK2TqWcTmBv6
- **Verified Coordinates**: `21.9583181° N, 86.7488477° E`
- **Original Assets**: Stored untouched in `Images/` (web-optimized copies served from `app/static/assets/`).

## Technology Stack
- **Backend**: Python 3.12, FastAPI (`app.main:app`), Uvicorn, Pydantic v2
- **Database**: SQLAlchemy 2.0 + external **Neon PostgreSQL** (`psycopg[binary]`) for production on **Render Free**; SQLite (WAL mode + `PRAGMA foreign_keys=ON`) for local development
- **Media Persistence**: Bundled assets in `app/static/assets/` plus database-backed `/api/media/*` storage (`stored_images`) for admin uploads across ephemeral Render Free deploys
- **Frontend**: Server-rendered Jinja2 HTML5 templates, custom CSS design system (`app/static/css/styles.css`), modular ES6+ JavaScript (`app/static/js/`)
- **Security**: PBKDF2-HMAC-SHA256 password hashing, signed `HttpOnly` session cookies (`itsdangerous`) with `session_version` invalidation, CSRF token verification, login rate limiting, and security headers

## Local Development

1. **Create and activate virtual environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   ```bash
   cp .env.example .env
   ```

3. **Run the development server**:
   ```bash
   .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   Open: http://127.0.0.1:8000

4. **Run automated tests**:
   ```bash
   PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/pytest -v
   ```

## Admin Dashboard Access
- **Login URL**: `/admin/login`
- **Dashboard URL**: `/admin`
- In local development, if `ADMIN_INITIAL_PASSWORD` is left blank on first startup, a generated password is saved with `0600` permissions to `data/initial_admin_credentials.txt`. In production, `ADMIN_INITIAL_EMAIL` and `ADMIN_INITIAL_PASSWORD` must be explicitly configured.
- **Password Recovery (CLI)**: From the project root (`python -m app.recover_admin` on server shell, or `.venv/bin/python -m app.recover_admin` locally). See [DEPLOYMENT.md](DEPLOYMENT.md) for production verification steps.

## Production & Render + Neon Deployment
See [DEPLOYMENT.md](DEPLOYMENT.md) and [render.yaml](render.yaml) for the Render Free + Neon Free PostgreSQL Blueprint, environment variables, backup/restore commands, persistent media handling, and no-shell CLI password recovery instructions.
