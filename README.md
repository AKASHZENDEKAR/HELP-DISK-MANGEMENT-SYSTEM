# HELPDESK AI — AI-Powered Help Desk Ticket Management System

**Smart Support. Faster Resolutions.**

An enterprise-ready, full-stack Django SaaS Help Desk Ticket Management System built with PostgreSQL, Django ORM, Django REST Framework, Bootstrap 5, Chart.js, WhiteNoise, Cloudinary, and OpenAI (`gpt-4o-mini`) with deterministic rule-based fallback.

---

## Project Overview

HELPDESK AI streamlines IT and customer support across three strictly separated roles:

- **Users (Employees / Customers):** Troubleshoot problems with **AI Smart Recommendations** and the **HelpDesk AI Assistant** chatbot before opening tickets, create tickets with validated attachments, track real-time ticket history, reopen eligible resolved tickets, and submit satisfaction ratings.
- **Support Agents:** Work inside an isolated **Support Workspace**, manage assigned queues, toggle availability, post public updates or internal diagnostic notes, refresh AI ticket summaries, and generate **AI-drafted responses** (requiring explicit human approval before sending).
- **Administrators:** Manage users, provision Support Agent accounts, assign tickets, configure categories, monitor AI sentiment & engine insights, export date-filtered Chart.js reports, and audit **Security Logs**.

---

## Key Features

- **Public SaaS Landing Page:** Hero section with interactive workspace preview, platform features, AI capabilities, workflow steps, and portal links.
- **Three Dedicated Login Portals:**
  - User Login: `/user-login/` (plus `/register/` for public user registration)
  - Support Agent Login: `/agent-login/` (Admin-provisioned only)
  - Admin Login: `/admin-login/` (Created via CLI management command)
  - Includes show/hide password toggles, server-side role verification, and token-based password reset (`/password-reset/`).
- **Complete Ticket Management:** Unique `HD-YYYY-NNNN` IDs, 9 default categories, priorities (`Low`, `Medium`, `High`, `Critical`), statuses (`Open`, `Assigned`, `In Progress`, `Waiting for User`, `Resolved`, `Closed`), search/filter/sort/pagination, comments, internal notes, immutable history trail, and customer feedback.
- **AI Smart Recommendations & OpenAI Integration (`gpt-4o-mini`):**
  - Pre-ticket troubleshooting engine for Network, Hardware, Software, Login/Auth, Email, Printer, Database, Application Errors, and General requests.
  - Automatic ticket classification, department suggestion, priority suggestion, summarization, sentiment analysis (`Positive`, `Neutral`, `Negative`), and agent reply drafting.
  - Built-in prompt-injection filtering, secret redaction, unsafe-advice blocking, and automatic Python rule-based fallback whenever `OPENAI_API_KEY` is unset or unreachable.
- **Floating & Full-Page AI Chatbot:** User-scoped conversation history, suggested quick questions, clear history, and API rate limiting.
- **Database-Backed Notifications:** Real-time unread count and dropdown notifications on ticket creation, assignment, comments, priority changes, resolution, and reopening.
- **Security Hardening:**
  - `django-axes` brute-force lockout protection (5 failed attempts / 15-minute cooloff)
  - `django-csp` Content Security Policy headers (strict `script-src` with zero inline scripts or `'unsafe-eval'`)
  - Database-backed API rate limiting (`RateLimitBucket` shared safely across Gunicorn workers)
  - 1-hour sliding inactivity session timeout (`SESSION_COOKIE_AGE = 3600`, `SESSION_SAVE_EVERY_REQUEST = True`)
  - Strict attachment validation (extension allowlist, 5 MB limit, magic-byte & Pillow image verification, UUID filenames)
  - Persistent **Cloudinary** media object storage in production (`AutoResourceCloudinaryStorage`)
  - Separate `development.py` and `production.py` settings enforcing `DEBUG=False`, HTTPS redirect, HSTS, secure `HttpOnly` cookies, and PostgreSQL in production.

---

## Technologies Used

- **Backend:** Python 3.13, Django 6.1.4, Django REST Framework 3.18.3, Gunicorn 23.0.0
- **Database:** PostgreSQL (`psycopg[binary]` v3 + `dj-database-url`), Django ORM
- **Frontend:** HTML5, CSS3, Bootstrap 5.3, Bootstrap Icons, Chart.js 4.4, Vanilla JavaScript, React 18 (interactive AI Smart Recommendations & HelpDesk AI Assistant widgets via [react_widgets.js](static/js/react_widgets.js))
- **AI:** OpenAI Python SDK (`gpt-4o-mini` configurable via `OPENAI_MODEL`) + Rule-Based Engine
- **Static & Media:** WhiteNoise (`CompressedManifestStaticFilesStorage`) + Cloudinary (`django-cloudinary-storage`)
- **Security:** Django Auth & RBAC, CSRF, `django-axes`, `django-csp`, custom DB-backed rate limiting

> **Dependency Compatibility Note:**
> `django-cloudinary-storage==0.3.0` uses Django's legacy `MediaCloudinaryStorage` with `resource_type='image'` by default. To support both Django 5+/6+ `STORAGES` configuration and non-image ticket attachments (`.pdf`, `.txt`, `.log`, `.csv`), this project wraps `MediaCloudinaryStorage` in `config/storage.py` (`AutoResourceCloudinaryStorage`), matching raw document extensions (`RAW_EXTENSIONS`) so extensionless image `public_id`s saved by Cloudinary still resolve `.url` cleanly as `image` while delaying credential evaluation until storage operations run.

---

## Architecture & Folder Structure

```text
help disk ticket mangement system/
├── manage.py
├── requirements.txt
├── build.sh
├── render.yaml
├── .env.example
├── .gitignore
├── README.md
├── DEVELOPMENT_PROGRESS.md
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── development.py
│   │   └── production.py
│   ├── storage.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── accounts/                  # Custom User model, 3 login portals, RBAC decorators, create_admin command
├── tickets/                   # Ticket lifecycle, validators, DRF APIs, ai_service.py
├── chatbot/                   # HelpDesk AI Assistant (ai_chatbot.py, user-scoped ChatMessage)
├── dashboard/                 # Landing page, health check, Admin/User/Agent dashboards
├── notifications/             # Database-backed notifications & unread dropdown context processor
├── reports/                   # Admin date-filtered analytics, Chart.js datasets, CSV export
├── security/                  # SecurityLog, RateLimitBucket, rate limiter, Axes signal audit hooks
├── templates/                 # Reusable SaaS Bootstrap 5 templates
└── static/                    # CSS design system, dashboard Chart.js & React 18 AI widgets JS
```

---

## Frontend–Backend & API Architecture

- **Server-Rendered Pages & Forms:** Django views render Bootstrap 5 templates (`templates/`) and validate `POST` forms (`forms.py`) with CSRF protection.
- **Chart.js Dashboards:** Real PostgreSQL/ORM aggregates are serialized safely via `json_script` and rendered by [static/js/dashboard.js](static/js/dashboard.js).
- **React 18 Interactive Widgets:** [static/js/react_widgets.js](static/js/react_widgets.js) powers **AI Smart Recommendations** and **HelpDesk AI Assistant** (floating drawer + `/chatbot/`), calling same-origin DRF JSON endpoints with `SessionAuthentication` and `X-CSRFToken`:
  - `POST /tickets/api/smart-recommend/` — Pre-ticket issue classification & troubleshooting steps
  - `GET /tickets/api/list/` — Role-scoped ticket JSON list
  - `POST /tickets/api/<ticket_number>/ai-suggest-reply/` — Agent/Admin AI reply draft (requires approval before sending)
  - `POST /tickets/api/<ticket_number>/ai-summarize/` — Agent/Admin thread summary refresh
  - `POST /chatbot/api/ask/` | `GET /chatbot/api/history/` | `POST /chatbot/api/clear/` — User-scoped AI Assistant APIs
  - `GET /notifications/api/unread/` — Unread notifications feed
  - `GET /health/` — Application & database connectivity probe

---

## Local Installation & Setup

### 1. Create and Activate Virtual Environment

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` (never commit `.env` to Git):

```bash
cp .env.example .env
```

Edit `.env` with your local values:

```env
DJANGO_SETTINGS_MODULE=config.settings.development
SECRET_KEY=generate-a-strong-random-50-char-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# Optional for local dev (SQLite used if blank; PostgreSQL required in production)
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/helpdesk_db

# OpenAI (optional — falls back cleanly to rule-based engine when blank)
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini

# Cloudinary (required in production; optional in local development)
CLOUDINARY_URL=
```

### 4. Local PostgreSQL Setup

Create a local PostgreSQL database and user (via `psql` or pgAdmin):

```sql
CREATE DATABASE helpdesk_db;
CREATE USER helpdesk_user WITH PASSWORD 'your_strong_password';
ALTER ROLE helpdesk_user SET client_encoding TO 'utf8';
ALTER ROLE helpdesk_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE helpdesk_user SET timezone TO 'UTC';
GRANT ALL PRIVILEGES ON DATABASE helpdesk_db TO helpdesk_user;
```

### 5. Run Migrations & Seed Categories

```bash
python manage.py migrate
```

Default ticket categories are automatically seeded via migration `tickets.0002_seed_categories`.

### 6. Create an Administrator Account

```bash
python manage.py create_admin --seed-categories
```

Or non-interactively via flags/environment variables:

```bash
python manage.py create_admin --username admin --email admin@company.com --password "YourStrongAdminPassword!" --seed-categories
```

### 7. Run Locally

```bash
python manage.py runserver
```

Visit:
- Landing Page: `http://127.0.0.1:8000/`
- User Login: `http://127.0.0.1:8000/user-login/`
- Agent Login: `http://127.0.0.1:8000/agent-login/`
- Admin Login: `http://127.0.0.1:8000/admin-login/`

---

## OpenAI API Setup

1. Create an API key at [platform.openai.com](https://platform.openai.com/).
2. Set `OPENAI_API_KEY` and `OPENAI_MODEL=gpt-4o-mini` in your environment variables (`.env` locally, Render Dashboard in production).
3. Never place API keys in frontend JavaScript or commit them to Git. All OpenAI calls run server-side inside `tickets/ai_service.py` and `chatbot/ai_chatbot.py`.
4. If `OPENAI_API_KEY` is omitted or the API encounters an outage/rate limit, the platform automatically falls back to the deterministic Python rule-based engine.

---

## Persistent Object Storage Setup (Cloudinary)

Render's web service filesystem is ephemeral across deploys and restarts. Media uploads are configured to use **Cloudinary** via `config/storage.py` (`AutoResourceCloudinaryStorage`) in `config/settings/production.py`.

1. Sign up for a Cloudinary account and copy your **API Environment variable** (`CLOUDINARY_URL=cloudinary://<api_key>:<api_secret>@<cloud_name>`).
2. Add `CLOUDINARY_URL` in Render Environment Variables.

---

## Running Tests & Pre-Deployment Checks

Run Django checks and the full **20-test** automated suite (covering authentication, 3 portals, Axes lockout, RBAC, ticket lifecycle, file upload security, AI fallback, chatbot isolation, rate limiting, CSRF/CSP, Cloudinary routing, 1-hour session timeout, and production settings):

```bash
python manage.py check
python manage.py test -v 2
```

Verify production settings (`DEBUG=False`, PostgreSQL `DATABASE_URL`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CLOUDINARY_URL`):

```bash
python manage.py check --deploy --settings=config.settings.production
```

---

## GitHub Setup

Before pushing to GitHub, verify `.env`, `db.sqlite3`, `staticfiles/`, `media/`, and `.venv/` are ignored by `.gitignore`. Never commit API keys, database passwords, secret keys, or private user data.

```bash
git init
git add .
git status   # Confirm .env and db.sqlite3 are NOT listed
git commit -m "Initial production-ready HelpDesk AI system"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

---

## Render Deployment Instructions

### Option A: Blueprint Deployment (`render.yaml`)

1. Push the repository to GitHub.
2. In the [Render Dashboard](https://dashboard.render.com/), click **New +** &rarr; **Blueprint**.
3. Connect your GitHub repository. Render reads `render.yaml` automatically to provision:
   - **Web Service (`helpdesk-ai-system`):** Build command `bash build.sh`, Start command `gunicorn config.wsgi:application`, Health check `/health/`
   - **PostgreSQL (`helpdesk-db`):** Same region (`oregon`) using Render's **Internal Database URL** automatically (`fromDatabase.property: connectionString`).
4. Enter your secret environment variables when prompted:
   - `OPENAI_API_KEY`
   - `CLOUDINARY_URL`
   - (`SECRET_KEY` is auto-generated by `render.yaml`, and `ALLOWED_HOSTS` defaults to `.onrender.com`)
5. Deploy and monitor the build logs until `/health/` passes.
6. Open the Render **Shell** tab (or run locally against the external DB URL once) to create your initial Admin account:
   ```bash
   python manage.py create_admin --seed-categories
   ```

### Option B: Manual Web Service + Render PostgreSQL

1. Create a **PostgreSQL** instance in Render (note the **Internal Database URL** if the web service is in the same region).
2. Create a **Web Service** pointing to your GitHub repo:
   - **Build Command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   - **Start Command:** `gunicorn config.wsgi:application`
3. Set Environment Variables:
   - `DJANGO_SETTINGS_MODULE=config.settings.production`
   - `DEBUG=False`
   - `SECRET_KEY=<random-50-char-secret>`
   - `DATABASE_URL=<Render Internal PostgreSQL URL>`
   - `ALLOWED_HOSTS=<your-app>.onrender.com`
   - `OPENAI_API_KEY=<your-openai-key>`
   - `OPENAI_MODEL=gpt-4o-mini`
   - `CLOUDINARY_URL=<your-cloudinary-url>`

### Hosting Limitations & Costs

- Render's free Web Service plan spins down after periods of inactivity (causing ~30–60s cold start on the next request) and does not guarantee permanent free hosting or automated daily backups.
- Render's free PostgreSQL tier has storage/expiry limits depending on current Render plan terms. For continuous production uptime, zero cold starts, and automated PostgreSQL backups, upgrade to Render's paid Starter/Standard Web Service and Managed PostgreSQL tiers.
- OpenAI API usage is billed per token according to your OpenAI account plan; set spending limits and alerts in your OpenAI dashboard.

---

## Live Application URL

- **Deployment Status:** Ready for GitHub push & Render cloud deployment (not yet live until deployed with user GitHub/Render credentials and verified over HTTPS).
- **Live URL:** *(Will be populated and verified once deployed to Render)*
