# FORGE Production Deployment Guide (Render)

This document describes how to deploy, configure, migrate, monitor, and maintain **FORGE** in production on **Render** (or any WSGI-compatible Linux container platform backed by PostgreSQL).

---

## 1. Deployment Architecture

- **Application Server**: Gunicorn WSGI serving `run:app` (`--workers 2 --threads 4 --timeout 60`).
- **Reverse Proxy Trust**: Render terminates TLS at its edge proxy and sets `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`, and `X-Forwarded-Prefix`. When `APP_CONFIG=production` (or `TRUST_PROXY_HEADERS=true`), `app/__init__.py` wraps `app.wsgi_app` with `werkzeug.middleware.proxy_fix.ProxyFix`.
- **Database**: Managed PostgreSQL configured via `DATABASE_URL`. Both `postgres://` and `postgresql://` schemes are automatically normalized to `postgresql+psycopg://` in `config.py`, with SQLAlchemy engine options `pool_pre_ping=True` and `pool_recycle=300`.
- **Health Check**: `GET /health` executes `SELECT 1` against PostgreSQL and returns `200 {"status": "ok", "database": "connected"}` (or `503` if unavailable).

---

## 2. Quickstart with Render Blueprint (`render.yaml`)

1. Push this repository to GitHub or GitLab.
2. In the Render Dashboard, choose **New + -> Blueprint** and select your repository.
3. Render reads [`render.yaml`](../render.yaml) and provisions:
   - **`forge-db`**: PostgreSQL database (`forge_prod`).
   - **`forge-web`**: Python web service with:
     - **Build Command**: `pip install -r requirements.txt`
     - **Pre-Deploy Command**: `flask --app run.py db upgrade`
     - **Start Command**: `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 run:app`
     - **Health Check Path**: `/health`
4. Verify deployment once live by opening `/health` and creating a test account at `/register`.

---

## 3. Manual Render Setup Checklist

If configuring services manually in Render instead of via Blueprint:

1. Create a **PostgreSQL** database and copy its **Internal Database URL**.
2. Create a **Web Service** (Runtime: Python 3):
   - **Build Command**: `pip install -r requirements.txt`
   - **Pre-Deploy Command**: `flask --app run.py db upgrade`
   - **Start Command**: `gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 run:app`
   - **Health Check Path**: `/health`
3. Set every required environment variable listed below before launching.

---

## 4. Environment Variables

| Variable | Required | Production Value / Example | Purpose |
|---|---|---|---|
| `FLASK_APP` | Yes | `run.py` | Flask CLI entrypoint for `db upgrade` |
| `APP_CONFIG` | Yes | `production` | Activates `ProductionConfig` (`DEBUG=False`, secure cookies, HSTS, ProxyFix) |
| `SECRET_KEY` | Yes | Random >=32-byte hex string | Signs sessions and CSRF tokens (`ProductionConfig.validate()` fails fast if unset or insecure) |
| `DATABASE_URL` | Yes | `postgresql://...` | PostgreSQL connection string (`ProductionConfig.validate()` fails fast if unset) |
| `TRUST_PROXY_HEADERS` | Recommended | `true` | Enables `ProxyFix` behind TLS-terminating reverse proxy |
| `LOG_LEVEL` | Optional | `INFO` | Application log threshold |
| `LOG_TO_FILE` | Optional | `false` | Keeps logs on stdout/stderr in ephemeral Render containers |
| `AUTH_RATE_LIMIT_ENABLED` | Optional | `true` | Enables per-IP + email sliding-window brute-force protection on `/login` |
| `AUTH_RATE_LIMIT_MAX_ATTEMPTS` | Optional | `10` | Max failed login attempts before `429` |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | Optional | `300` | Sliding window duration in seconds (5 minutes) |
| `FORGE_AI_API_URL` | Optional | `https://api.openai.com/v1/chat/completions` | External LLM endpoint for Weekly Review & Coach (omit to use built-in grounded local synthesis) |
| `FORGE_AI_API_KEY` | Optional | `sk-...` | Bearer key sent to `FORGE_AI_API_URL` (never logged or returned to templates) |
| `FORGE_AI_MODEL` | Optional | `gpt-4o-mini` | Model name for optional external LLM synthesis |

---

## 5. Database Migrations & Rollback

Always manage schema changes exclusively through Alembic/Flask-Migrate:

```bash
# Check current revision
flask --app run.py db current

# Upgrade to latest revision (automated via render.yaml preDeployCommand)
flask --app run.py db upgrade

# Roll back a single revision if an incident occurs
flask --app run.py db downgrade -1
```

Back up PostgreSQL before running destructive or irreversible schema changes. Never edit production tables manually.

---

## 6. Security Controls Built In

- **Startup Guardrails**: `ProductionConfig.validate()` raises `RuntimeError` at boot if `SECRET_KEY` is missing/default or `DATABASE_URL` is absent.
- **Session & Cookie Protection**: `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE="Lax"`, `SESSION_COOKIE_SECURE=True`, `REMEMBER_COOKIE_SECURE=True`, Flask-Login `session_protection="strong"`, and explicit `session.clear()` on login/registration/logout to mitigate session fixation.
- **CSRF & Request Limits**: Global Flask-WTF `CSRFProtect` across HTML forms and JSON APIs (`X-CSRFToken`), plus `MAX_CONTENT_LENGTH = 1 MB` (`413` JSON/HTML error handling).
- **Rate Limiting**: Database-backed sliding-window login limiter (`auth_rate_limit_attempts`, returning `429`) keyed by client IP and normalized email, shared across all Gunicorn workers and app instances.
- **Response Headers**: Strict `Content-Security-Policy` (`script-src 'self' https://cdn.jsdelivr.net`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Strict-Transport-Security` when `SESSION_COOKIE_SECURE` is active.
- **Data Isolation**: Every service and query filters explicitly by `current_user.id` and verifies ownership of optional foreign keys (`identity_id`, `habit_id`, `goal_id`, `task_id`, `focus_session_id`, `learning_record_id`), returning `404` on cross-user access.
- **AI Privacy Boundary**: Weekly Reviews and AI Coach require explicit per-request authorization checkboxes and consent, construct PII-free snapshots excluding `email`/`display_name` and unchecked private reflections, and enforce non-diagnostic safety boundaries.

---

## 7. Known Operational Limitations

- **PostgreSQL Runtime Verification**: PostgreSQL DDL compilation across all 27 tables is verified automatically (`test_all_tables_compile_for_postgresql_dialect`), while live integration tests run on SQLite unless `TEST_DATABASE_URL` points to PostgreSQL. Verify migrations and queries against your live PostgreSQL instance in staging/Render on initial deploy.
- **External AI Provider Credentials**: External HTTP integration, PII/scope redaction, and `grounded_local` fallback are verified against a local HTTP test server, and production `FORGE_AI_API_URL` requests time out at 15 seconds cleanly; live third-party provider quotas and billing depend on your configured API key.
