# Project status

_Phase: resume builder, portfolio builder and admin dashboard complete. Deployment not started._

## Done
- App factory, Blueprints (auth, main, resumes), env-based config, CSRF (Flask-WTF), password hashing, ownership checks.
- Models (FKs + cascade): users, resumes, education, experience, skills, projects, certifications, achievements, portfolios.
- Auth: register / login / logout, duplicate-email check, protected routes.
- Resume builder: create / edit / delete; dynamic rows for education, experience, projects, certifications, achievements; skills as comma list.
- Three templates (classic single-column serif; modern two-column with sidebar; compact dense label-column), one shared set of macros in `app/templates/resume/_macros.html`.
- Live preview: editor POSTs the whole form (debounced, also on add/remove row) to `/resumes/preview`, which renders the same `resume/document.html` used for PDF, shown in an iframe.
- PDF: `GET /resumes/<id>/pdf` built by `app/pdf.py` with ReportLab 5.1.0 (pure Python, replaced WeasyPrint after it failed on Windows: missing `gobject-2.0-0`). A4, 11-14 mm margins, bundled DejaVu fonts in `app/fonts/`, filename `<Full-Name>-Resume.pdf`. The HTML templates are now used for the live preview only, so a layout change must be made in both places.
- Dockerfile needs no system packages; docker-compose.yml (MySQL 8 + volume); CI workflow runs pytest.

## Tests, resume phase (12 passed, SQLite in-memory; `pytest`)
Auth/ownership (5), all three templates render distinct output with every section, preview with dynamic rows and empty optional fields, preview requires login, save/retrieve of all sections incl. deleting certs/achievements, PDF for each template (1 page, filename), 40-entry resume -> 3+ pages, PDF ownership/login.

## Verified manually
Rendered PDFs to PNG and inspected all three templates and a 3-page modern resume (fixed sidebar tiling and compact label wrapping).

## Not verified / known issues
- Live-preview JavaScript has not been run in a real browser (only syntax-checked); the server endpoint it calls is tested.
- Docker build/compose, MySQL, and GitHub Actions run are still unverified (not available here).
- Modern template: a very long sidebar (many skills/certs) is a float and could overflow a page.
- Existing databases need `db.create_all()` (runs at startup) to add the new `achievements` table; no migrations yet.
- Pytest emits `datetime.utcnow` deprecation warnings (harmless).

## Portfolio module (done)
- Dashboard panel: status badge (Not created / Draft / Published), create/edit, preview, publish/unpublish, copy-link button, delete.
- Editor `/portfolio/edit`: username, template, photo upload/remove, name, title, intro, about, contact, GitHub, LinkedIn, other links, and dynamic rows for skills, projects (description, technologies, repo link, live link), experience, education, certifications.
- Live preview: iframe fed by `POST /portfolio/preview` (debounced, unsaved form data); `GET /portfolio/preview` shows the saved version. Same `portfolio/document.html` as the public page. New photo appears after saving (the file is not sent on each keystroke).
- Templates: `modern` (hero + photo, card grid, two-column experience/education) and `minimal` (sticky left rail, serif, ruled project list); different markup and CSS, not recolours.
- Public URL `/portfolio/<username>`: published only, 404 otherwise (including for the owner; use Preview). Username 3-30 chars `[a-z0-9-]`, unique, reserved names blocked.
- Uploads: PNG/JPG/WebP only, extension plus magic-byte check, 2 MB image limit (3 MB request limit, 413 page), stored as `<uuid>.<ext>` in `UPLOAD_DIR` (default `./uploads`, `/srv/uploads` volume in docker-compose), served from `/portfolio/media/<file>`. Old file deleted on replace/remove/delete.
- Safety: CSRF, login + ownership (a user only ever touches their own row), Jinja autoescape, link fields accept http(s) only (`javascript:` etc. dropped), field lengths clipped to column sizes.

## Database changes
- `portfolios`: added name, intro, email, phone, location, github, linkedin, links.
- Child tables (`education`, `experience`, `skills`, `projects`, `certifications`, `achievements`) now have nullable `resume_id` and nullable `portfolio_id` (FK, ON DELETE CASCADE) so portfolios reuse them. `achievements.portfolio_id` is unused.
- `projects`: added tech, repo_url.
- No migrations: `create_all()` does not alter existing tables. Existing dev databases must be recreated (`resume_id` was NOT NULL before).

## Files
- New: `app/portfolio.py`, `app/sections.py`, `app/templates/_rows.html`, `app/templates/portfolio_form.html`, `app/templates/portfolio/*` (document, modern/minimal html+css, base.css, _macros), `app/static/js/copy.js`, `tests/test_portfolio.py`.
- Modified: `app/models.py`, `app/resumes.py` (now uses shared `sections.py`), `app/main.py`, `app/__init__.py`, `app/templates/dashboard.html`, `app/templates/resume_form.html`, `app/static/css/app.css`, `config.py`, `docker-compose.yml`.
- Renamed: `static/js/resume.js` -> `editor.js` (shared by both editors; scaling only when `data-fit="a4"`).

## Tests: 24 passed (`pytest`, SQLite in-memory, ~7 s)
12 resume/auth tests (unchanged, still passing after the refactor) plus 12 portfolio tests: create + dashboard, edit + dynamic rows (replace/remove, no orphan rows), template switch changes markup, publish/unpublish/unpublished 404, username validation, duplicate username + cross-user isolation, login required on all editor routes, live preview does not save, upload valid/replace/remove, upload rejections (bad type, spoofed content, >2 MB, >3 MB), XSS and `javascript:` links, delete cascade.

## Verified manually
Both templates rendered to images through WeasyPrint and inspected for structure.

## Known issues / unverified
- No real browser available: the editor JavaScript (live preview, add/remove rows, copy link) is syntax-level only; mobile/tablet breakpoints are written but not seen. The WeasyPrint check ignores flex `gap` and did not load the photo, so link spacing and photo display are confirmed only by tests/markup.
- Docker, MySQL, GitHub Actions still unverified (not available here).
- Resume editor still has its own row markup (could use `_rows.html`).
- Username changes do not redirect the old URL.
- Uploaded files are served without cleanup of orphans if a DB commit fails after the file is written.

## Remaining tasks
1. Landing page sections (features, template previews, how it works, footer).
2. README, Render deployment docs, production config (secure cookies, `SECRET_KEY` required).
3. Run `docker compose up --build` against real MySQL; push and confirm CI.
4. Migrations (Flask-Migrate) if required by the course.

## Admin accounts and dashboard (done)
- `users.is_admin` and `users.is_active` (both new columns; no migrations, see README for the ALTER).
- `flask --app wsgi create-admin` reads ADMIN_EMAIL / ADMIN_PASSWORD (12+ chars) / ADMIN_NAME; creates or promotes. Nothing seeded automatically. Registration ignores `is_admin`/`role` fields.
- `/admin` (`app/admin.py`, `app/templates/admin/*`): stats (users, resumes, portfolios, published), 5 most recent registrations, `/admin/users` list with search (name/email, case-insensitive, wildcards escaped, max 100 rows), user detail, activate/deactivate (POST), delete with confirmation page (GET shows, POST deletes; removes resumes, portfolio and photo).
- Authorization: every route uses `admin_required` (anonymous -> login redirect, non-admin -> 403). CSRF on all POSTs. Admin cannot deactivate/delete self; the last active admin cannot be deactivated or deleted.
- Deactivated users get 403 at login and are signed out on their next request (`load_user` in `auth.py`). Password hashes are never rendered.
- Tests: `tests/test_admin_dashboard.py` (11) and `tests/test_admin.py` (5, CLI).
- Files: new `app/admin.py`, `app/cli.py`, `app/templates/admin/*`, `tests/test_admin_dashboard.py`, `tests/test_admin.py`, `README.md`; modified `app/models.py`, `app/auth.py`, `app/__init__.py`, `app/templates/base.html`, `app/static/css/app.css`, `docker-compose.yml`, `.env.example`.

## Tests: 43 passed (`pytest -v`, SQLite in-memory)
Auth/resume/PDF (15), portfolio (12), admin CLI (5), admin dashboard (11). The 3 new PDF tests check extracted PDF text per template, empty fields, special characters, and that no native library is needed.

## PDF fix (Windows)
User report: 37 passed / 3 failed on Windows 11 + Python 3.14.4 (WeasyPrint could not load `gobject-2.0-0`). Fixed by replacing WeasyPrint with ReportLab. Verified here: suite passes with WeasyPrint uninstalled and in a clean venv from `requirements.txt`; all requirements have prebuilt `win_amd64` wheels for Python 3.14. Not run on Windows itself.
- PDF limitations: preview (HTML) and PDF (ReportLab) are separate renderers and can differ slightly; a very long modern-template sidebar could overflow; no Indic/CJK glyphs.

## Known limitations (admin)
- The "last active admin" guard cannot be reached through the UI today (the self-protection rule fires first), so it is tested by calling `is_last_active_admin` directly plus the surrounding delete/deactivate flows; it is defence in depth.
- No pagination (first 100 matches), no way to promote/demote admins from the UI (use the CLI), no password reset or email change.
- Admin pages were checked by tests only, not seen in a browser; responsive layout relies on the shared CSS (tables scroll horizontally on small screens).
- Docker, MySQL and the GitHub Actions run are still unverified.


## Visual polish pass (done; no backend, route, model or permission changes)
- Design system in `app/static/css/app.css`: warm off-white background, navy ink, indigo/cobalt accent with a restrained violet, subtle shadows, consistent radius/spacing tokens, button/input/focus states, small hover transitions (all disabled under `prefers-reduced-motion`).
- Landing page now has hero with CSS mock-ups, feature cards, the three resume layouts, how-it-works, call-to-action band and footer (static content, links only to existing routes). Login/register are centred cards with a switch link.
- Dashboard: summary tiles, resume cards with layout thumbnails, portfolio panel. Resume/portfolio editors: grouped section cards, visual template picker (radio cards, same field names/values), sticky save bar, sticky preview, two-column field pairs. Admin pages restyled with the same system.
- Resume templates: modern and compact HTML templates and `app/pdf.py` use the new navy/indigo palette (kept in sync). Public portfolio themes recoloured (modern: indigo hero gradient, card hover; minimal: indigo links), modern divider fix.
- Bug fixes found while testing in a real browser: (1) `editor.js` threw on fieldsets without an Add button, so the **portfolio editor's live preview and add/remove rows did not work** (introduced in the portfolio phase; fixed by selecting `fieldset[data-group]`); (2) the resume editor now uses the shared `_rows.html` macros, so multi-line descriptions are kept (they were flattened by single-line inputs); (3) the sticky save bar no longer blocks clicks on fields beneath it; (4) modern PDF no longer wraps long project URLs mid-word.
- Verified with headless Chromium (npm `@sparticuz/chromium`, not part of the project): screenshots at 1366, 820 and 390 px of landing, auth, dashboard, both editors, public portfolios (modern and minimal), admin pages and the three PDFs; scripted check that every add/remove group works in both editors, preview updates on typing and template switch, both forms save, no JavaScript errors, no server tracebacks.
- Not verified: Google Fonts (Instrument Sans, Source Serif 4) could not load in the sandbox, so screenshots used fallback fonts; layouts may shift slightly with the real fonts. Firefox/Safari not tested. Docker, MySQL and the GitHub Actions run are still unverified.
- Tests: 43 passed (unchanged; there is still no automated JavaScript test).

## Resume photo and PDF hyperlinks (done)
- Resume photo: optional upload in the resume editor (PNG/JPG/WebP, 2 MB, magic-byte check plus Pillow decode, random filename). Stored in `UPLOAD_DIR/resumes/` (not reachable through the public `/portfolio/media` route) and served only to the owner at `/resumes/<id>/photo`. Replace/remove supported; file deleted when the resume or the user is deleted. Shown in the live preview (including a just-chosen file before saving) and in all three layouts and PDFs (classic: top right; modern: circular in the sidebar; compact: in the header band). No photo means unchanged markup/PDF.
- PDF links (`app/links.py`, `app/pdf.py`): mailto:, tel:, http(s) for links lines, project URLs, new certification "credential link" field and URLs typed in free text. Only http(s), mailto and tel are ever linked (javascript:, file:, data:, ftp: stay plain text). Link text and design are unchanged. The HTML preview links the same items.
- Schema: `resumes.photo` and `certifications.url` are added automatically on startup to existing databases (`app/schema.py`).
- Also fixed: new resume/portfolio forms pre-filled the word "None" in the summary/links/about text areas.
- Tests: 84 passed. `tests/test_resume_photo_links.py` (41 tests incl. parametrised) covers upload/replace/remove, invalid and oversized files, ownership, photo in all PDFs, links, unsafe URLs, multipage, long URLs, schema upgrade. Checked in headless Chromium: choose/replace/remove photo, preview, rejection messages.
- Limitations: portfolio uploads still use the lighter magic-byte check only; a very long modern sidebar can still overflow; PDF viewers decide how links look (no underline is drawn).

## Handbook-compliant resumes and quality gate (done)
- New `app/layout.py` (shared document model, handbook section order per template, date ordering, URL display, skill grouping, template recommendation), `app/quality.py` (100-point evidence-based gate), rewritten `app/pdf.py` (single-column x3, no images, one-page fit, aligned dates, full-URL links with scheme-free visible text), rewritten resume HTML/CSS templates, new editor fields (target role, job description, CGPA/%, project tech and links), spellcheck attributes, quality/overflow panel in the editor.
- Schema (additive, automatic): `resumes.target_role`, `resumes.job_description`, `education.score`, `skills.grp`.
- Deliberate behaviour changes to follow the handbook: no photo in preview/PDF, no sidebar/label-column layouts, visible links without `https://`. Tests that encoded the old behaviour were rewritten, not weakened.
- Tests: 121 passed. Verified in headless Chromium: editor, per-template preview, quality panel, placeholder detection, spellcheck attributes, no console errors.
- Not verified / limits: compliance is checked against the handbook's stated rules, not by a university reviewer; ATS behaviour varies (text extraction checked with pypdf only); job-description matching uses a built-in technology vocabulary; month parsing handles month names, not numeric formats like 06/2023; Docker/MySQL/CI still unverified.

## Placement-resume corrections (address privacy, formatting, visual identity)
- Address privacy: `layout.safe_location` shows only "City" or "City, State" (no digits/street words, at most two parts); anything else is left off the resume (never parsed or guessed) and the quality gate raises a critical failure. Address/PIN-like text elsewhere is also critical. Stored data and the portfolio's own location are untouched.
- `fmt_dates` (ASCII hyphen, single spaces: `2022 - 2026`, `Jun 2025 - Aug 2025`), `fmt_score` (bare `8.6` -> `CGPA: 8.6 / 10`, bare `88` -> `88%`, labelled values kept as typed), empty education rows skipped.
- Header profile links use readable labels with the handle (`GitHub: name`, `LinkedIn: name`, LeetCode, HackerRank and others); the PDF annotation keeps the full URL; unknown sites show a short scheme-free URL; unsafe lines stay plain text.
- Identities: Classic navy `#1b365d` serif; Modern teal `#0d6e6e` sans with a two-tone heading rule; Compact charcoal `#23272e` and steel blue `#4a6fa5`, tighter rows with qualification, institution and score on one line.
- Reproduction notes: date/heading collisions and lost date separators could NOT be reproduced in the current renderer (dates sit in their own entry row; the bundled fonts contain the en/em dash glyphs; wrapped contact lines push content down). What was reproduced: unspaced en/em-dash dates, bare scores, raw long URLs in the header, printed street address and PIN. Regression tests now check cross-line text overlap (also after shrink-to-fit), reading order, and date-to-entry association.
- Tests: `tests/test_resume_privacy_layout.py` (new). Five older assertions that expected raw URLs in the header were updated to the label format.
