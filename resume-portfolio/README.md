# Folio: Online Resume Builder and Portfolio System

Flask + Jinja + MySQL (SQLite for local dev and tests). Users register, build resumes in three templates (live preview, PDF download) and publish a portfolio at `/portfolio/<username>`. Admins get a small dashboard at `/admin`.

## Run locally
```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))")
flask --app wsgi run            # uses SQLite (dev.db) unless DATABASE_URL is set
```

### PDF export
Resume PDFs are generated with [ReportLab](https://pypi.org/project/reportlab/), which is pure Python: **no system libraries are needed** on Windows, macOS, Linux, Docker or Render, so `pip install -r requirements.txt` is enough. Fonts (DejaVu Sans/Serif, see `app/fonts/`) are bundled, so output does not depend on fonts installed on the machine. Latin, Greek and Cyrillic text is supported; scripts such as Devanagari or CJK are not covered by the bundled fonts.
The three layouts (classic, modern, compact) are drawn in `app/pdf.py`; the on-screen preview uses the HTML templates in `app/templates/resume/`. If you change a layout, update both.

## Configuration (environment variables, see `.env.example`)
`SECRET_KEY`, `DATABASE_URL` (e.g. `mysql+pymysql://user:pass@host:3306/db`), `UPLOAD_DIR` (profile photos; resume photos are kept private in `UPLOAD_DIR/resumes`), `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NAME` (only used by `create-admin`). Never commit `.env`.

## Tests
```bash
pytest -v        # isolated in-memory SQLite database
```

## Docker
```bash
docker compose up --build        # app on http://localhost:8000, MySQL 8 with a persistent volume
```
The image needs only `pip install -r requirements.txt` (no `apt` packages). Docker was not available in the development environment, so run it once before the demo.

## Admin
There is no default admin account. Create one from environment variables:
```bash
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='at-least-12-chars' flask --app wsgi create-admin
# Docker: set the same variables in .env, then
docker compose exec web flask --app wsgi create-admin
```
The command also promotes an existing user with that email (password unchanged). Remove the variables afterwards. Public registration can never create an admin.

`/admin` (admins only; other users get 403): totals for users, resumes, portfolios and published portfolios; recent registrations; user list with search by name or email; user details; activate/deactivate; delete with a confirmation page. You cannot deactivate or delete your own account, and the last active admin is always protected. Deactivated users cannot log in and are signed out on their next request.

## Database
Tables are created automatically at startup (`db.create_all()`). Columns added in later versions of the app (`resumes.photo`, `certifications.url`) are added to an existing database automatically on startup (`app/schema.py`), keeping your data; no manual step is needed for these.
There is no general migration tool. If you upgrade an existing database, add new columns by hand, for example:
`ALTER TABLE users ADD is_admin BOOLEAN NOT NULL DEFAULT 0, ADD is_active BOOLEAN NOT NULL DEFAULT 1;`

## Deployment
Production command: `gunicorn wsgi:app`. On Render, no extra system packages are needed for PDF export. Needs an external MySQL database and `SECRET_KEY`, `DATABASE_URL` set as environment variables. Deployment is not set up or tested yet; see `PROJECT_STATUS.md`.
