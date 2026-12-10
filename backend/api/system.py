"""Application and database health check."""

import psycopg
from psycopg_pool import PoolTimeout
from flask import Blueprint

from .common import conn, err

bp = Blueprint("system", __name__)


@bp.get("/api/v1/health")
def health():
    try:
        with conn() as connection:
            # Ask the database a tiny question to check that it works.
            connection.execute("SELECT 1")
        return {"status": "ok", "database": "ok"}
    # If the database does not answer, reply with error 503 (service unavailable).
    except (psycopg.Error, PoolTimeout):
        return err("Database unavailable.", "server_error", 503)
