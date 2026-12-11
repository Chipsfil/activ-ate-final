# Demo deployment on two Google Cloud VMs

```text
Browser → Frontend VM (port 8080) → Backend VM (Flask API, port 8000) → PostgreSQL (Cloud SQL or Supabase)
```

This setup is for a **disposable demo only**: it uses plain HTTP and the Flask development server. Do not use it
with real participants or personal data.

You need two Ubuntu VMs and a PostgreSQL database. Replace the UPPERCASE placeholders with your values.

## 1. Firewall

Add these ingress rules in the VPC network (limit the source range to your own IPs if possible):

| VM | Port |
| --- | --- |
| Frontend | TCP `8080` |
| Backend | TCP `8000` |

Never open port `5432`. The database must accept connections from the backend VM (see
[Database troubleshooting](#database-troubleshooting)). Note both external IPs: `FRONTEND_IP` and `BACKEND_IP`.

## 2. Install and clone (on both VMs)

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip tmux
git clone https://github.com/Chipsfil/activ-ate-final.git ~/activ-ate
```

## 3. Backend VM

Install the dependencies and create the settings file:

```bash
cd ~/activ-ate/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
```

Set these values in `.env` (save with `Ctrl+O`, `Enter`, exit with `Ctrl+X`):

```dotenv
DATABASE_URL=postgresql://DB_USER:DB_PASSWORD@DB_HOST:5432/DB_NAME?sslmode=require
JWT_SECRET=A_LONG_RANDOM_TEXT
FRONTEND_ORIGIN=http://FRONTEND_IP:8080
ACCESS_TOKEN_TTL_MINUTES=1440

AI_PROVIDER=openrouter
OPENROUTER_API_KEY=YOUR_KEY
```

- Special characters in the database user or password must be URL-encoded (e.g. `@` → `%40`).
- `AI_PROVIDER` can also be `openai` or `deepseek` with the matching key (see `.env.example`). Without a key the app
  works, but the AI Coach, recommendations and meal estimates do not.
- `ACCESS_TOKEN_TTL_MINUTES=1440` keeps users signed in for 24 hours (see [Limitations](#limitations)).

Create the tables, load the sports and, optionally, the demo data (only on an **empty** database):

```bash
python3 -c "import pathlib, psycopg; from config import DATABASE_URL; psycopg.connect(DATABASE_URL, autocommit=True).execute(pathlib.Path('schema.sql').read_text())"
python3 scripts/import_sports.py
python3 scripts/seed_demo.py     # optional
```

The demo data creates the accounts listed in the [README](../README.md#demo-accounts).

> **Warning:** these accounts, including the administrator, have publicly documented passwords. Load the demo data
> only if the [firewall](#1-firewall) limits access to your own IPs.

Start the API in `tmux`, so it keeps running after you disconnect:

```bash
tmux new -s backend
cd ~/activ-ate/backend && source .venv/bin/activate && python3 app.py
```

Detach with `Ctrl+B`, then `D`; return with `tmux attach -t backend`; stop with `Ctrl+C`.

Check it: `curl http://127.0.0.1:8000/api/v1/health` → `{"database":"ok","status":"ok"}`.

**Another administrator** (without demo data): register the account in the app, then on the backend VM with the
virtual environment active (instead of the SQL in the [README](../README.md#another-administrator)):

```bash
python3 -c "import psycopg; from config import DATABASE_URL; psycopg.connect(DATABASE_URL, autocommit=True).execute(\"UPDATE users SET role='admin' WHERE username='USERNAME'\")"
```

The user has to sign out and in again.

## 4. Frontend VM

Point the frontend to the backend: in `~/activ-ate/frontend/assets/js/config.js` change `API_BASE_URL` to

```js
API_BASE_URL: storedApiBaseUrl || 'http://BACKEND_IP:8000/api/v1',
```

Then start the static server:

```bash
tmux new -s frontend
cd ~/activ-ate/frontend && python3 -m http.server 8080 --bind 0.0.0.0
```

Open `http://FRONTEND_IP:8080`.

## Changing an IP

- New frontend IP → update `FRONTEND_ORIGIN` in the backend `.env` and restart the backend.
- New backend IP → update `API_BASE_URL` in `config.js`. If the browser still uses an old address, run
  `localStorage.removeItem('activate.apiBaseUrl')` in the developer console and reload.

Reserve static external IPs for both VMs to avoid this.

## Database troubleshooting

- **`connection timed out`**: the backend VM cannot reach the database. For Cloud SQL with a public IP, add the
  backend VM's external IP as `/32` under *Authorized networks* (never `0.0.0.0/0`).
- **`no encryption`**: add `?sslmode=require` to `DATABASE_URL`.
- **`password authentication failed`**: check user, password and database name in `DATABASE_URL`.
- **`tenant/user ... not found`** (Supabase): the project is paused; restore it in the Supabase dashboard.

## Limitations

- HTTP sends passwords and tokens unencrypted.
- Frontend and backend run on different IPs, so the browser does not send the refresh cookie to the backend.
  Users stay signed in only as long as the access token is valid (24 h with the setting above) and only in the
  tab where they signed in; a new tab or an expired token needs a new sign-in.
