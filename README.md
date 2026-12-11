# Activ-Ate

Health web app for a study: participants log workouts, meals and water, get AI advice, and compare their habits
with the other participants the study administrator lets them see. The administrator controls the study
(start/pause, who sees whom, Community on/off) from an admin panel.

```
Browser ──▶ frontend/ (static HTML/CSS/JS, port 8080) ──▶ backend/ (Flask API, port 8000) ──▶ PostgreSQL
                                                                     └──▶ AI provider (OpenAI, DeepSeek or OpenRouter)
```

## Documentation

| File | Content |
| --- | --- |
| [README.md](README.md) | this file: quick start, settings, demo data and accounts |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | how it works: backend and frontend structure, tables, rules, network, AI, security |
| [docs/API.md](docs/API.md) | every endpoint with request and response JSON, validation and errors |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | demo deployment on two Google Cloud VMs with Cloud SQL or Supabase |

## Quick start

Requires Python 3.11+ and a PostgreSQL database (local, Supabase or Cloud SQL).

```bash
# Backend: set DATABASE_URL, JWT_SECRET and an AI provider key in .env
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c "import pathlib, psycopg; from config import DATABASE_URL; psycopg.connect(DATABASE_URL, autocommit=True).execute(pathlib.Path('schema.sql').read_text())"   # create the tables
python scripts/import_sports.py
python scripts/seed_demo.py        # optional demo data
python app.py                      # http://127.0.0.1:8000/api/v1/health

# Frontend (second terminal)
cd frontend
python3 -m http.server 8080        # open http://localhost:8080
```

ES modules do not work from `file://`, so the frontend must be served by a web server. The API URL is set in
`frontend/assets/js/config.js` (see [ARCHITECTURE.md](docs/ARCHITECTURE.md#33-configuration-assetsjsconfigjs)).

## Settings (`backend/.env`)

Set `DATABASE_URL` and a private, random `JWT_SECRET`. Keep `?sslmode=require` at the end of `DATABASE_URL` for a
remote database (Supabase, Cloud SQL with public IP); remove it for a local PostgreSQL without SSL or when
connecting through the Cloud SQL Auth Proxy. Do not commit `.env`. Restart the backend after any change.

| Setting | Default | Meaning |
| --- | --- | --- |
| `FRONTEND_ORIGIN` | `http://localhost:8080` | the only origin allowed by CORS |
| `COOKIE_SECURE` | `false` | set `true` when the site runs on HTTPS |
| `COOKIE_SAMESITE` | `Lax` | SameSite flag of the refresh cookie |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | address of the API server |
| `ACCESS_TOKEN_TTL_MINUTES` | `15` | lifetime of the access token |

### AI provider

The AI Coach, recommendations and meal estimates need a provider and its key (the model has a default). Without a
key the rest of the app works.

| `AI_PROVIDER` | Key | Model setting (default) |
| --- | --- | --- |
| `openai` | `OPENAI_API_KEY` | `OPENAI_MODEL` (`gpt-4o-mini`) |
| `deepseek` | `DEEPSEEK_API_KEY` | `DEEPSEEK_MODEL` (`deepseek-flash`) |
| `openrouter` | `OPENROUTER_API_KEY` | `OPENROUTER_MODEL` (`deepseek/deepseek-chat`) |

Usage is billed by the provider. What is sent to it and the limits are listed in
[ARCHITECTURE.md](docs/ARCHITECTURE.md#8-ai-features).

## Database and demo data

`schema.sql` initializes a new database; it does not migrate existing tables. To start again from scratch, drop the
tables (or the database) and repeat the steps from `schema.sql`. On Supabase's free plan an unused project is paused
after some days and the API fails with `tenant/user ... not found`: restore the project in the dashboard.

`backend/scripts/seed_demo.py` (run `import_sports.py` first) creates eight weeks of realistic data: workouts,
meals, water, weights, cheers and one coach conversation. Dates are relative to today, so streaks and leaderboards
always look current. Running it again deletes and recreates only the `@demo.activate` accounts; it stops if a demo
username is already used by another account.

### Demo accounts

Only for demos, never with real participants or on a public deployment. Participants can sign in with the username
or with `<username>@demo.activate`.

| Username | Password | |
| --- | --- | --- |
| `admin` | `admin123` | admin panel |
| `test` | `12345678` | participant without data, goals or network, for trying the app from scratch |
| `emma` | `demo1234` | main demo participant (has a coach conversation) |
| `james`, `olivia`, `michael`, `sophie`, `daniel`, `ryan` | `demo1234` | participants with data; together with `emma` everyone sees everyone |
| `grace` | `demo1234` | control group: sees nobody, Community off |

### Another administrator

Register the account in the app, then promote it (the user has to sign out and in again):

```sql
UPDATE users SET role = 'admin' WHERE username = 'your-admin-username';
```

Only administrators can use the `/api/v1/admin/*` endpoints.
