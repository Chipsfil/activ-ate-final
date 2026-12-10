"""Start the Activ-Ate Flask API."""

import psycopg
from psycopg_pool import PoolTimeout
from flask import Flask
from flask_cors import CORS

from api import (
    auth,
    profile,
    activity,
    nutrition,
    community,
    recommendations,
    coach,
    system,
    admin,
)
from config import FRONTEND_ORIGIN, HOST, PORT
from api.common import err

app = Flask(__name__)
# Only our frontend is allowed to call the API with cookies.
CORS(app, origins=[FRONTEND_ORIGIN], supports_credentials=True)
# Add the routes of each part of the app (auth, profile, ...) to Flask.
for module in (
    auth,
    profile,
    activity,
    nutrition,
    community,
    recommendations,
    coach,
    system,
    admin,
):
    app.register_blueprint(module.bp)


@app.errorhandler(404)
def not_found(_):
    return err("Endpoint not found.", "not_found", 404)


@app.errorhandler(Exception)
def unhandled(error):
    # If the database fails, send our usual error message; other errors go on as normal.
    if isinstance(error, (psycopg.Error, PoolTimeout)):
        return err("Database error.", "server_error", 503)
    raise error


if __name__ == "__main__":
    # Start the server on this computer.
    app.run(host=HOST, port=PORT, debug=False)
