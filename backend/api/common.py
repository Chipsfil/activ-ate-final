"""Shared helpers for the Activ-Ate API."""

import atexit
import hashlib
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import wraps

import jwt
import psycopg
from psycopg_pool import ConnectionPool
from flask import g, jsonify, make_response, request
from config import (
    ACCESS_TOKEN_TTL_MINUTES,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    DATABASE_URL,
    JWT_SECRET,
)


pool = ConnectionPool(
    DATABASE_URL,
    kwargs={"row_factory": psycopg.rows.dict_row},
    min_size=1,
    max_size=10,
    open=True,
)
atexit.register(pool.close)


def conn():
    """Take a database connection and give it back when done."""
    return pool.connection()


def err(message, code="validation_error", status=422, field=None):
    # Use the same JSON error format for every endpoint.
    # Add the field name if the error is about one field.
    response = {"error": code, "message": message}
    if field:
        response["field"] = field
    return jsonify(response), status


def body():
    # Read the JSON sent by the client; if missing or broken, use an empty dict.
    return request.get_json(silent=True) or {}


def iso(value):
    # Convert dates to text such as "2026-10-23"; leave other values unchanged.
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def token_hash(value):
    # Scramble (hash) the token and return it as text.
    return hashlib.sha256(value.encode()).hexdigest()


def access_token(user_id):
    # The token holds the user ID (sub) and an expiry time.
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc)
        + timedelta(minutes=ACCESS_TOKEN_TTL_MINUTES),
    }
    # Sign the token with our secret key so nobody can fake it.
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def user_json(connection, user_id):
    # The profile is assembled from the user, goals, sports, and weight tables.
    user = connection.execute("SELECT * FROM users WHERE id=%s", (user_id,)).fetchone()
    # Return goals in a consistent order.
    goal_rows = connection.execute(
        "SELECT goal FROM user_goals WHERE user_id=%s ORDER BY goal",
        (user_id,),
    )
    goals = [row["goal"] for row in goal_rows]

    # Return both the display name and catalogue ID for each selected sport.
    sport_rows = connection.execute(
        "SELECT name,sport_id FROM user_sports WHERE user_id=%s ORDER BY name",
        (user_id,),
    )
    sports = [{"name": row["name"], "sport_id": row["sport_id"]} for row in sport_rows]

    # Use the weight entry with the most recent measurement date.
    weight = connection.execute(
        "SELECT weight_kg FROM body_weights "
        "WHERE user_id=%s ORDER BY measured_on DESC, created_at DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    user = dict(user)
    role = user["role"]
    if role == "admin":
        app_state = {"paused": False, "community_enabled": True}
        network_id = None
    else:
        settings = connection.execute(
            "SELECT experiment_paused FROM app_settings WHERE id=true"
        ).fetchone()
        has_network = connection.execute(
            "SELECT 1 FROM networks WHERE viewer_id=%s LIMIT 1", (user_id,)
        ).fetchone()
        if settings:
            paused = bool(settings["experiment_paused"])
        else:
            paused = False
        app_state = {
            "paused": paused,
            "community_enabled": bool(user["community_enabled"] and has_network),
        }
        if has_network:
            network_id = "my-network"
        else:
            network_id = None

    if weight:
        current_weight_kg = float(weight["weight_kg"])
    else:
        current_weight_kg = None
    # Turn IDs, dates and decimal numbers into plain values for JSON.
    return {
        "id": str(user["id"]),
        "username": user["username"],
        "email": user["email"],
        "first_name": user["first_name"],
        "last_name": user["last_name"],
        "initials": (user["first_name"][0] + user["last_name"][0]).upper(),
        "gender": user["gender"],
        "date_of_birth": iso(user["date_of_birth"]),
        "height_cm": float(user["height_cm"]),
        "onboarding_step": user["onboarding_step"],
        "role": role,
        "goals": goals,
        "sports": sports,
        "network_id": network_id,
        "app": app_state,
        "current_weight_kg": current_weight_kg,
        "created_at": user["created_at"].isoformat(),
    }


def auth_required(view_function):
    """Check that the user is logged in and save their ID for the route."""

    # Keep the original function name, which Flask needs.
    @wraps(view_function)
    def wrapped(*args, **kwargs):
        # Protected requests must send an Authorization: Bearer <token> header.
        raw = request.headers.get("Authorization", "")
        if not raw.startswith("Bearer "):
            return err("Authentication is required.", "unauthorized", 401)

        # Remove "Bearer ", check the token is real and not expired, then read the user ID.
        try:
            user_id = jwt.decode(raw[7:], JWT_SECRET, algorithms=["HS256"])["sub"]
        except (jwt.InvalidTokenError, KeyError):
            return err("Your session has expired.", "unauthorized", 401)

        # The token may be valid but the account may have been deleted.
        with conn() as connection:
            user_exists = connection.execute(
                "SELECT role FROM users WHERE id=%s", (user_id,)
            ).fetchone()
            if not user_exists:
                return err("User not found.", "unauthorized", 401)
            g.role = user_exists["role"]
            if g.role != "admin":
                settings = connection.execute(
                    "SELECT experiment_paused FROM app_settings WHERE id=true"
                ).fetchone()
                path = request.path.removeprefix("/api/v1")
                open_paths = (
                    path == "/me"
                    or path.startswith("/me/")
                    or path == "/sports"
                    or path == "/goals/check"
                    or path.startswith("/auth/")
                )
                if settings and settings["experiment_paused"] and not open_paths:
                    return err(
                        "Activ-Ate has not started yet. Please wait for the start of the study.",
                        "experiment_paused",
                        423,
                    )
                if path.startswith("/community/") or path == "/feed":
                    has_network = connection.execute(
                        "SELECT 1 FROM networks WHERE viewer_id=%s LIMIT 1",
                        (user_id,),
                    ).fetchone()
                    enabled = connection.execute(
                        "SELECT community_enabled FROM users WHERE id=%s",
                        (user_id,),
                    ).fetchone()
                    if not has_network or not enabled["community_enabled"]:
                        return err(
                            "The Community is not available.",
                            "community_disabled",
                            403,
                        )

        # g keeps data for this request, so the route can read the user ID.
        g.user_id = user_id
        return view_function(*args, **kwargs)

    return wrapped


def refresh_response(connection, user_id):
    # The database keeps only the hash; the browser gets the real token.
    raw = secrets.token_urlsafe(48)
    connection.execute(
        "INSERT INTO refresh_sessions(user_id,token_hash,expires_at) "
        "VALUES(%s,%s,%s)",
        (
            user_id,
            token_hash(raw),
            datetime.now(timezone.utc) + timedelta(days=30),
        ),
    )

    # Return the access token and profile in the JSON response.
    response = make_response(
        jsonify(
            {
                "access_token": access_token(user_id),
                "user": user_json(connection, user_id),
            }
        )
    )
    # HttpOnly: JavaScript in the browser cannot read this cookie.
    # The cookie is sent only to auth endpoints and lasts for 30 days.
    response.set_cookie(
        "refresh_token",
        raw,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/api/v1/auth",
        max_age=2592000,
    )
    return response


def parse_date(value, default=None):
    """Read a date; use the default if missing, None if not valid."""
    try:
        if value:
            return date.fromisoformat(value)
        return default
    except (TypeError, ValueError):
        return None


def current_weight(connection, user_id):
    row = connection.execute(
        "SELECT weight_kg FROM body_weights "
        "WHERE user_id=%s ORDER BY measured_on DESC, created_at DESC LIMIT 1",
        (user_id,),
    ).fetchone()
    if row:
        return float(row["weight_kg"])
    # If no weight is saved yet, use a default so calories can still be estimated.
    return 70.0


def estimate_workout_calories(met, weight_kg, duration_min, intensity="medium"):
    """Estimate the calories burned in a workout.

    Formula: kcal = MET * weight_kg * hours.
    MET says how tiring a sport is. The values in our list are for medium
    effort, so we raise or lower the result for high or low intensity.
    """
    intensity_factor = {"light": 0.8, "medium": 1.0, "high": 1.2}.get(
        intensity, 1.0
    )
    return round(float(met) * float(weight_kg) * float(duration_min) / 60 * intensity_factor)


def week_start(day=None):
    """Return the Monday of the given day, or of today when no day is given."""
    day = day or date.today()
    # weekday() is 0 for Monday, 1 for Tuesday, and so on.
    return day - timedelta(days=day.weekday())


def weekly_target(connection, user_id):
    """Total weekly minutes of all activity goals (150 if there are none)."""
    # For each goal: minutes per session x sessions per week, then add them up.
    row = connection.execute(
        "SELECT COALESCE(SUM(minutes_per_session*sessions_per_week),0) target "
        "FROM activity_goals WHERE user_id=%s",
        (user_id,),
    ).fetchone()
    return int(row["target"]) or 150
