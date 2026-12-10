# Activ-Ate backend

Flask REST API (`/api/v1`) backed by PostgreSQL. `app.py` registers the blueprints in `api/`; `schema.sql` defines the
database; `scripts/` loads the sports catalogue and the demo data.

```bash
python3 -m venv .venv && source .venv/bin/activate    # from this folder
pip install -r requirements.txt
cp .env.example .env                                  # set DATABASE_URL, JWT_SECRET, AI key
psql "$DATABASE_URL" -f schema.sql
python scripts/import_sports.py
python app.py                                         # http://127.0.0.1:8000/api/v1/health
```

- Setup, settings, demo data and accounts: [main README](../README.md)
- File structure, tables, rules, AI and security: [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)
- Endpoints: [docs/API.md](../docs/API.md)
- Deployment: [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md)
