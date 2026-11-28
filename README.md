# Folio — Online Resume Builder & Portfolio System

A Flask web application for building placement-ready resumes with live preview and pure-Python PDF export, publishing personal developer portfolios, and managing users via an admin dashboard.

## Features

- **Authentication & Security:** User registration, login/logout, password hashing, CSRF protection (`Flask-WTF`), HTTP-only `Lax` session cookies, and strict ownership checks across all user resources.
- **Resume Builder (`/resumes`):**
  - Dynamic form sections for education, experience/internships, projects, skills, certifications, and achievements.
  - **Three handbook-compliant templates:** `Classic` (navy serif), `Modern` (teal sans-serif), and `Compact` (charcoal/steel-blue dense layout) — single-column, one-page fit, newest-first date ordering, case-insensitive skill deduplication, and readable profile link labels (`GitHub: handle`, `LinkedIn: handle`, etc.).
  - **Live Preview:** Debounced form preview rendered from the same shared document model (`app/layout.py`) used for PDF generation.
  - **Quality Gate:** Optional target role and job description analysis (`app/quality.py`) providing a 100-point score, critical pass/fail checks (including address/PIN privacy checks), and keyword suggestions.
  - **Pure-Python PDF Export:** Generated via `ReportLab` with bundled `DejaVu` fonts (`app/fonts/`) — no OS-level native libraries required on Windows, macOS, Linux, or Docker.
- **Portfolio Builder (`/portfolio`):**
  - Public portfolio pages at `/portfolio/<username>` with draft/published status toggle.
  - Two distinct themes (`modern` and `minimal`), profile photo upload (PNG/JPG/WebP, 2 MB limit, magic-byte validation), and dynamic sections for skills, projects, experience, education, and certifications.
- **Admin Dashboard (`/admin`):**
  - Role-protected admin panel with user, resume, and portfolio statistics, recent registrations, user search, activate/deactivate controls, and cascading user deletion with confirmation.
  - CLI command (`flask --app wsgi create-admin`) to create or promote an admin account via environment variables.

## Tech Stack

- **Backend:** Python 3.12+, Flask 3.0.3, Flask-SQLAlchemy 3.1.1, Flask-WTF 1.2.1, Gunicorn 23.0.0
- **PDF Generation:** ReportLab 5.1.0, pypdf 5.0.1
- **Database:** SQLite (local development & in-memory testing) / MySQL 8.0 via PyMySQL 1.1.1 (Docker & production)
- **Testing & CI:** pytest 8.3.3 (187 tests), GitHub Actions (`.github/workflows/ci.yml`)

## Project Structure

```text
resume-portfolio/
├── .github/workflows/ci.yml   # GitHub Actions CI (pytest on Python 3.12)
├── app/
│   ├── fonts/                 # Bundled DejaVu Sans & Serif fonts
│   ├── static/                # CSS and editor/clipboard JS
│   ├── templates/             # Jinja templates (main, auth, admin, resume, portfolio)
│   ├── __init__.py            # App factory & blueprint registration
│   ├── admin.py               # Admin dashboard routes
│   ├── auth.py                # Authentication & session handling
│   ├── cli.py                 # Flask CLI commands (create-admin)
│   ├── layout.py              # Shared resume document model & formatting
│   ├── links.py               # Safe URL parsing & label formatting
│   ├── main.py                # Landing & user dashboard routes
│   ├── models.py              # SQLAlchemy ORM models
│   ├── pdf.py                 # ReportLab PDF renderer
│   ├── portfolio.py           # Portfolio CRUD, preview & media routes
│   ├── quality.py             # Resume quality scoring & privacy checks
│   ├── resumes.py             # Resume CRUD, preview & PDF download routes
│   ├── schema.py              # Automatic additive schema upgrades on startup
│   └── sections.py            # Shared dynamic form-row parsing
├── tests/                     # 187 pytest tests across 7 test modules
├── .env.example               # Example environment variables
├── config.py                  # App & TestConfig configuration
├── docker-compose.yml         # Web (Gunicorn) + MySQL 8.0 services
├── Dockerfile                 # Python 3.12-slim container image
├── requirements.txt           # Pinned Python dependencies
└── wsgi.py                    # WSGI entry point
```

## Quick Start (Local Development)

1. **Create and activate a virtual environment:**
   ```bash
   # Linux / macOS
   python3 -m venv venv && source venv/bin/activate

   # Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set a secret key and run the app:**
   ```bash
   # Linux / macOS
   export SECRET_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")
   flask --app wsgi run

   # Windows (PowerShell)
   $env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
   flask --app wsgi run
   ```
   By default, the app uses a local SQLite database (`instance/dev.db`) unless `DATABASE_URL` is set.

## Configuration

Copy `.env.example` to `.env` for local overrides (never commit `.env`):

| Variable | Description | Default |
|---|---|---|
| `SECRET_KEY` | Flask session & CSRF signing key | Random 32-byte hex (per process if unset) |
| `DATABASE_URL` | SQLAlchemy DB URI (e.g. `mysql+pymysql://user:pass@host:3306/db`) | `sqlite:///dev.db` |
| `UPLOAD_DIR` | Directory for uploaded portfolio/resume images | `./uploads` |
| `ADMIN_NAME` | Admin display name (used only by `create-admin`) | — |
| `ADMIN_EMAIL` | Admin email (used only by `create-admin`) | — |
| `ADMIN_PASSWORD` | Admin password, 12+ chars (used only by `create-admin`) | — |

## Creating an Admin User

Public registration never creates admin accounts. Create or promote an admin via CLI:

```bash
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='at-least-12-chars' flask --app wsgi create-admin
```

With Docker Compose:
```bash
docker compose exec web flask --app wsgi create-admin
```

## Running Tests

Tests run against an isolated in-memory SQLite database (`TestConfig`):

```bash
pytest -v
```

## Docker

Run the app with Gunicorn and MySQL 8.0:

```bash
docker compose up --build
```

The application will be available at `http://localhost:8000`. Persistent volumes are configured for MySQL data (`dbdata`) and uploaded files (`uploads`).

## Production Deployment

- **Start command:** `gunicorn -b 0.0.0.0:8000 wsgi:app`
- **Required environment variables:** `SECRET_KEY` and `DATABASE_URL` (pointing to an external MySQL database).
- **Schema initialization:** Tables are created automatically at startup (`db.create_all()`), and additive columns are handled by `app/schema.py`. Back up your database before upgrading.
