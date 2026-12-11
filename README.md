# FORGE — Personal Behavioral Development System

FORGE is a full-stack Personal Behavioral Development Web Application built with **Python, Flask, PostgreSQL, SQLAlchemy, Flask-Migrate, Flask-Login, Bootstrap 5, Chart.js, and FullCalendar**.

Instead of reducing personal growth to streaks or generic scores, FORGE combines **Atomic Habits**, **Self-Efficacy Theory**, **Self-Determination Theory**, **Implementation Intentions**, and **Self-Regulation** to help users evaluate whether daily actions move them toward the person they want to become.

## Core Modules

1. **Identity Management & Onboarding**: Define and evolve aspirational identities, connect supporting habits, and log concrete identity evidence.
2. **Habit Management (Atomic Habits)**: Support Completion, Duration, Quantity, Frequency, and Abstinence habits with cues, locations, minimum 2-minute versions, habit stacking chains, schedules, and non-destructive revision history.
3. **Daily Execution Dashboard & Tasks**: Timezone-aware `/today` workspace distinguishing open vs. completed vs. minimum vs. skipped vs. missed items without premature failure, plus priority-ranked daily tasks.
4. **Personal Commitments & Self-Trust**: Bounded promises, transparent fulfillment analytics excluding cancellations and legitimate exceptions, and a non-punitive 5-step Recovery Protocol.
5. **Psychological Development Engine (`/growth/`)**: Identity evidence stream, Self-Efficacy comparisons, Implementation Intentions ("When X -> Do Y"), optional Discomfort Challenges, Daily Reflection prompts, and intrinsic Motivation Support.
6. **Behavioral Analytics & Calendar (`/analytics/`)**: Transparent Chart.js dashboards and FullCalendar day breakdowns across separate indicators (Habit Consistency, Task Completion, Commitment Fulfillment, Focus Time) plus pattern insights.
7. **Live Focus Timer & Knowledge Library (`/focus`, `/knowledge/`)**: Refresh-resilient Pomodoro/custom timer with interruption tracking (excluding breaks from work focus metrics) connected to a lightweight Learning Record repository.
8. **Long-Term Goals & Evidence-Based Skills (`/goals/`)**: Short-, medium-, and long-term goals with ordered milestones, 5-way connections (Habits, Tasks, Skills, Focus Sessions, Learning Records), and manual evidence-backed skill assessments (never auto-inferred from activity volume).
9. **AI Weekly Review & Reflective Coach (`/reviews/`)**: Authorization-gated 7-section weekly reviews and Q&A grounded in PII-free snapshots, separating verified observations from tentative hypotheses and enforcing non-diagnostic safety boundaries.

## Architecture

```text
forge/
  app/
    __init__.py          # Modular application factory, CSP/HSTS/ProxyFix headers, context globals
    domain/constants.py  # Curated domain choices, enums, and labels
    models/              # SQLAlchemy 2.x models (26 tables across 10 Alembic revisions)
    services/            # Business logic, ownership checks, analytics, coach engine
    forms/               # Flask-WTF validation schemas
    routes/              # Server-rendered HTML blueprints
    api/                 # CSRF-protected JSON APIs (/api/v1/today, /analytics, /focus)
    utils/               # Shared text, date, integer, and UTC utilities
    templates/           # Bootstrap 5 Jinja templates with strict CSP (zero inline scripts)
    static/              # Calm craftsmanship CSS and modular vanilla JS
  migrations/            # Alembic schema revisions
  tests/                 # Automated pytest suite
  config.py              # Environment-driven Development, Testing, and Production configs
  render.yaml            # Render Blueprint (PostgreSQL + Gunicorn web service)
  docs/DEPLOYMENT.md     # Production operations & deployment runbook
```

## Local Setup (Windows PowerShell)

1. **Create and activate a virtual environment & install dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
   ```

2. **Configure environment variables:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Update `.env` with PostgreSQL credentials and a strong `SECRET_KEY`.

3. **Create PostgreSQL databases:**
   ```sql
   CREATE USER forge_user WITH PASSWORD 'forge_pass';
   CREATE DATABASE forge_dev OWNER forge_user;
   CREATE DATABASE forge_test OWNER forge_user;
   ```

4. **Apply database migrations:**
   ```powershell
   $env:FLASK_APP = "run.py"
   .\.venv\Scripts\flask.exe db upgrade
   ```

5. **Run the development server:**
   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

To run tests directly against PostgreSQL:
```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://forge_user:forge_pass@localhost:5432/forge_test"
.\.venv\Scripts\pytest.exe -v
```

## Production Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [render.yaml](render.yaml) for Render deployment instructions, required environment variables, migration commands, and operational notes.
