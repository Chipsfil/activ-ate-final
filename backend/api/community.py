"""Community rankings, comparisons between members, and weekly cheers."""

from datetime import date, timedelta

from flask import Blueprint, g, request

from .common import auth_required, body, conn, err, iso, week_start

bp = Blueprint("community", __name__)


def _habit():
    habit = (body().get("habit", "exercise") if request.method == "POST"
             else request.args.get("habit", "exercise"))
    if habit not in ("exercise", "water"):
        return None
    return habit


def _water(connection, user_id, start, end):
    row = connection.execute(
        "SELECT COALESCE(SUM(water_l), 0) total FROM daily_logs "
        "WHERE user_id=%s AND log_date BETWEEN %s AND %s",
        (user_id, start, end),
    ).fetchone()
    return float(row["total"])


def _minutes(connection, user_id, start, end):
    # Planned workouts do not contribute to community exercise minutes.
    row = connection.execute(
        "SELECT COALESCE(SUM(duration_min), 0) minutes FROM workouts "
        "WHERE user_id=%s AND status='done' AND performed_on BETWEEN %s AND %s",
        (user_id, start, end),
    ).fetchone()
    return int(row["minutes"])


def _cheer_status(connection, from_user, to_user, week_start, habit):
    # Check this viewer's cheer separately from the total cheers the member received.
    row = connection.execute(
        "SELECT 1 FROM cheers WHERE from_user=%s AND to_user=%s "
        "AND habit=%s AND week_start=%s",
        (from_user, to_user, habit, week_start),
    ).fetchone()
    count = connection.execute(
        "SELECT COUNT(*) count FROM cheers WHERE to_user=%s "
        "AND habit=%s AND week_start=%s",
        (to_user, habit, week_start),
    ).fetchone()["count"]
    return bool(row), int(count)


def _streak(today, started_today, counts):
    """Count how many days in a row, going back from today (or yesterday), the goal was met."""
    if started_today:
        current = today
    else:
        current = today - timedelta(days=1)
    streak = 0
    while counts(current):
        streak += 1
        current -= timedelta(days=1)
    return streak


def _leaderboard(connection, current_user_id, habit="exercise"):
    """Build the ranking of the members the user can see.

    Each query loads the data of all members together, so the number of
    queries stays the same however many members there are.
    """
    start = week_start()
    today = date.today()
    elapsed = (today - start).days + 1
    previous_start = start - timedelta(days=7)
    previous_end = previous_start + timedelta(days=elapsed - 1)
    visible = connection.execute(
        "SELECT target_id FROM networks WHERE viewer_id=%s", (current_user_id,)
    ).fetchall()
    ids = [str(current_user_id), *[str(row["target_id"]) for row in visible]]
    users = connection.execute(
        "SELECT id,username,first_name,last_name FROM users WHERE id = ANY(%s::uuid[]) "
        "ORDER BY username,id", (ids,)
    ).fetchall()

    if habit == "exercise":
        # Minutes of exercise per day, used for totals and streaks.
        daily = connection.execute(
            "SELECT user_id, performed_on AS day, SUM(duration_min) AS amount FROM workouts "
            "WHERE user_id = ANY(%s::uuid[]) AND status='done' AND performed_on<=%s "
            "GROUP BY user_id, performed_on", (ids, today),
        ).fetchall()
        targets = {
            str(row["user_id"]): int(row["target"])
            for row in connection.execute(
                "SELECT user_id, SUM(minutes_per_session*sessions_per_week) target "
                "FROM activity_goals WHERE user_id = ANY(%s::uuid[]) GROUP BY user_id",
                (ids,),
            )
        }
    else:
        daily = connection.execute(
            "SELECT user_id, log_date AS day, water_l AS amount FROM daily_logs "
            "WHERE user_id = ANY(%s::uuid[]) AND water_l IS NOT NULL AND log_date<=%s",
            (ids, today),
        ).fetchall()
        targets = {
            str(row["user_id"]): float(row["amount"])
            for row in connection.execute(
                "SELECT user_id, amount FROM nutrition_goals "
                "WHERE user_id = ANY(%s::uuid[]) AND nutrient='water'", (ids,),
            )
        }
    by_user = {}
    for row in daily:
        by_user.setdefault(str(row["user_id"]), {})[row["day"]] = float(row["amount"])

    cheers = {
        str(row["to_user"]): row
        for row in connection.execute(
            "SELECT to_user, COUNT(*) cheer_count, BOOL_OR(from_user=%s) cheered "
            "FROM cheers WHERE to_user = ANY(%s::uuid[]) AND habit=%s AND week_start=%s "
            "GROUP BY to_user", (current_user_id, ids, habit, start),
        )
    }

    rows = []
    for user in users:
        user_id = str(user["id"])
        days = by_user.get(user_id, {})
        total = lambda a, b: sum(v for d, v in days.items() if a <= d <= b)
        value, previous = total(start, today), total(previous_start, previous_end)
        if habit == "exercise":
            value, previous = int(value), int(previous)
            target = targets.get(user_id) or 150
            daily_target = round(target / 7)
            streak = _streak(today, today in days, lambda d: d in days)
        else:
            value, previous = round(value, 2), round(previous, 2)
            daily_target = targets.get(user_id, 2.0)
            target = round(daily_target * elapsed, 2)
            streak = _streak(today, today in days,
                             lambda d: days.get(d, -1) >= daily_target)
        cheer = cheers.get(user_id)
        is_me = user_id == str(current_user_id)
        if is_me:
            member_id = "me"
            display_name = "You"
            cheered_by_me = False
        else:
            member_id = user_id
            display_name = f"{user['first_name']} {user['last_name'][0]}."
            cheered_by_me = bool(cheer and cheer["cheered"])
        if previous:
            change_pct = round((value - previous) * 100 / previous)
        else:
            change_pct = 0
        if cheer:
            cheer_count = int(cheer["cheer_count"])
        else:
            cheer_count = 0
        rows.append({
            "member_id": member_id,
            "display_name": display_name,
            "initials": (user["first_name"][0] + user["last_name"][0]).upper(),
            "is_me": is_me,
            "value": value,
            "target": target,
            "daily_target": daily_target,
            "streak": streak,
            "change_pct": change_pct,
            "active_today": today in days,
            "goal_reached": value >= target,
            "cheered_by_me": cheered_by_me,
            "cheer_count": cheer_count,
        })
    # Sort by total; if two are equal, sort by name.
    rows.sort(key=lambda row: (-row["value"], row["display_name"]))
    me = next(row for row in rows if row["is_me"])
    # Add the position, the gap from the user, and whether a cheer can be sent.
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
        if row["is_me"]:
            row["vs_me"] = None
        else:
            row["vs_me"] = round(row["value"] - me["value"], 2)
        row["can_cheer"] = (
            not row["is_me"] and row["goal_reached"] and not row["cheered_by_me"]
        )
    return start, rows


def dashboard_leaderboard(connection, current_user_id):
    """Load only the ranking data shown on the dashboard."""
    start = week_start()
    today = date.today()
    users = connection.execute(
        """WITH visible AS (
               SELECT id FROM users WHERE id=%s OR id IN (
                   SELECT target_id FROM networks WHERE viewer_id=%s
               )
           )
           SELECT u.id, u.first_name, u.last_name,
                  COALESCE(w.minutes, 0) minutes,
                  COALESCE(NULLIF(g.target, 0), 150) target,
                  COALESCE(c.cheer_count, 0) cheer_count,
                  COALESCE(c.cheered, false) cheered
           FROM users u
           LEFT JOIN (
               SELECT user_id, SUM(duration_min) minutes FROM workouts
               WHERE user_id IN (SELECT id FROM visible)
                 AND status='done' AND performed_on BETWEEN %s AND %s
               GROUP BY user_id
           ) w ON w.user_id=u.id
           LEFT JOIN (
               SELECT user_id, SUM(minutes_per_session*sessions_per_week) target
               FROM activity_goals WHERE user_id IN (SELECT id FROM visible)
               GROUP BY user_id
           ) g ON g.user_id=u.id
           LEFT JOIN (
               SELECT to_user, COUNT(*) cheer_count, BOOL_OR(from_user=%s) cheered
               FROM cheers WHERE to_user IN (SELECT id FROM visible)
                 AND habit='exercise' AND week_start=%s GROUP BY to_user
           ) c ON c.to_user=u.id
           WHERE u.id IN (SELECT id FROM visible) ORDER BY u.username,u.id""",
        (current_user_id, current_user_id, start, today, current_user_id, start),
    ).fetchall()
    rows = []
    for user in users:
        is_me = str(user["id"]) == str(current_user_id)
        reached = user["minutes"] >= user["target"]
        if is_me:
            member_id = "me"
            display_name = "You"
            cheered = False
        else:
            member_id = str(user["id"])
            display_name = f"{user['first_name']} {user['last_name'][0]}."
            cheered = bool(user["cheered"])
        rows.append({
            "member_id": member_id,
            "display_name": display_name,
            "initials": (user["first_name"][0] + user["last_name"][0]).upper(),
            "is_me": is_me,
            "value": int(user["minutes"]),
            "goal_reached": reached,
            "cheered_by_me": cheered,
            "cheer_count": int(user["cheer_count"]),
            "can_cheer": not is_me and reached and not cheered,
        })
    rows.sort(key=lambda row: (-row["value"], row["display_name"]))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
    return rows


@bp.get("/api/v1/community/network")
@auth_required
def network():
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    with conn() as connection:
        member_count = connection.execute(
            "SELECT COUNT(*) count FROM networks WHERE viewer_id=%s", (g.user_id,)
        ).fetchone()["count"]
    return {
        "id": "my-network",
        "member_count": int(member_count) + 1,
        "criteria": [],
        "explanation": "You see a selection of other participants assigned by the study administrator.",
        "shared_data": ["Exercise minutes", "Workout type and duration", "Streaks", "Water intake"],
    }


@bp.get("/api/v1/community/leaderboard")
@auth_required
def leaderboard():
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    with conn() as connection:
        _, rows = _leaderboard(connection, g.user_id, habit)
    first = rows[0]
    # If two streaks are equal, the one with more minutes this week wins.
    top_streak = max(rows, key=lambda row: (row["streak"], row["value"]))
    me = next(row for row in rows if row["is_me"])
    if habit == "exercise":
        unit = "min"
        target_label = "Weekly target"
    else:
        unit = "L"
        target_label = "Daily target"
    return {
        "habit": habit,
        "unit": unit,
        "period": "week",
        "target_label": target_label,
        "rows": rows,
        "summary": {
            "my_rank": me["rank"],
            "member_count": len(rows),
            "top_streak": {
                "days": top_streak["streak"],
                "display_name": top_streak["display_name"],
            },
            "gap_to_first": max(0, round(first["value"] - me["value"], 2)),
            "gap_unit": unit,
        },
    }


@bp.get("/api/v1/community/members/<member_id>")
@auth_required
def member(member_id):
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    period = request.args.get("period", "week")
    if period not in ("week", "month", "all"):
        return err(
            "Period must be week, month, or all.", "validation_error", 422, "period"
        )
    with conn() as connection:
        row = connection.execute(
            "SELECT id,username,first_name,last_name,created_at FROM users WHERE id=%s",
            (member_id,),
        ).fetchone()
        if not row:
            return err("Member not found.", "not_found", 404)
        start, rows = _leaderboard(connection, g.user_id, habit)
        stats = next(
            (item for item in rows if item["member_id"] == str(member_id)), None
        )
        if not stats or stats["is_me"]:
            return err("Member not found.", "not_found", 404)
        # "month" means the last 30 days; "all" includes every date through today.
        if period == "week":
            range_start = start
        elif period == "month":
            range_start = date.today() - timedelta(days=29)
        else:
            range_start = date.min
        if habit == "exercise":
            measure = _minutes
        else:
            measure = _water
        total_member = measure(connection, member_id, range_start, date.today())
        total_me = measure(connection, g.user_id, range_start, date.today())
        # Show up to eight recent entries in the selected comparison period.
        if habit == "exercise":
            logs = connection.execute(
                "SELECT performed_on,sport_name,duration_min FROM workouts "
                "WHERE user_id=%s AND status='done' AND performed_on BETWEEN %s AND %s "
                "ORDER BY performed_on DESC, created_at DESC LIMIT 8",
                (member_id, range_start, date.today()),
            ).fetchall()
        else:
            logs = connection.execute(
                "SELECT log_date,water_l FROM daily_logs WHERE user_id=%s "
                "AND log_date BETWEEN %s AND %s AND water_l IS NOT NULL "
                "ORDER BY log_date DESC LIMIT 8",
                (member_id, range_start, date.today()),
            ).fetchall()
        sports = connection.execute(
            "SELECT name FROM user_sports WHERE user_id=%s ORDER BY name",
            (member_id,),
        ).fetchall()
        mine = next(item for item in rows if item["is_me"])
    # Prepare the texts and the list of entries, which differ for exercise and water.
    if habit == "exercise":
        unit = "min"
        member_target = f"{stats['target']} min / week"
        my_target = f"{mine['target']} min / week"
    else:
        unit = "L"
        member_target = f"{stats['daily_target']} L / day"
        my_target = f"{mine['daily_target']} L / day"
    log_items = []
    for log in logs:
        if habit == "exercise":
            log_items.append({
                "date": iso(log["performed_on"]),
                "label": log["sport_name"],
                "value": int(log["duration_min"]),
                "unit": "min",
                "met": None,
            })
        else:
            log_items.append({
                "date": iso(log["log_date"]),
                "label": None,
                "value": float(log["water_l"]),
                "unit": "L",
                "met": float(log["water_l"]) >= stats["daily_target"],
            })
    return {
        "member": {
            "id": str(row["id"]),
            "display_name": f"{row['first_name']} {row['last_name']}",
            "initials": (row["first_name"][0] + row["last_name"][0]).upper(),
            "joined": iso(row["created_at"].date()),
            "sports": [sport["name"] for sport in sports],
            "rank": stats["rank"],
            "streak": stats["streak"],
        },
        "habit": habit,
        "period": period,
        "unit": unit,
        "targets": {"member": member_target, "me": my_target},
        "totals": {"member": total_member, "me": total_me},
        "log": log_items,
        "goal_reached": stats["goal_reached"],
        "cheered_by_me": stats["cheered_by_me"],
        "cheer_count": stats["cheer_count"],
        "can_cheer": stats["can_cheer"],
    }


@bp.post("/api/v1/community/members/<member_id>/cheers")
@auth_required
def cheer(member_id):
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    with conn() as connection:
        _, rows = _leaderboard(connection, g.user_id, habit)
        row = next((item for item in rows if item["member_id"] == str(member_id)), None)
        if not row or row["is_me"]:
            return err("This member is not in your network.", "not_found", 404)
        # A cheer is allowed only if the member reached the weekly goal, and only once a week.
        if not row["goal_reached"]:
            return err(
                "You can cheer once this member has reached their goal.",
                "goal_not_reached",
                409,
            )
        if row["cheered_by_me"]:
            return err(
                "You already cheered for this goal this week.", "already_cheered", 409
            )
        connection.execute(
            "INSERT INTO cheers(from_user,to_user,habit,week_start) VALUES(%s,%s,%s,%s)",
            (g.user_id, member_id, habit, week_start()),
        )
        connection.commit()
        _, count = _cheer_status(connection, g.user_id, member_id, week_start(), habit)
    return {"cheered": True, "cheer_count": count}, 201


@bp.get("/api/v1/community/insights")
@auth_required
def insights():
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    with conn() as connection:
        _, rows = _leaderboard(connection, g.user_id, habit)
    me = next(row for row in rows if row["is_me"])
    first = rows[0]
    if habit == "exercise":
        unit = "min"
        goal_name = "exercise minutes"
    else:
        unit = "L"
        goal_name = "water"
    items = []
    # Start with a ranking message, then suggest members who can receive a cheer.
    if first["is_me"]:
        items.append(
            {
                "text": "You lead your network this week – keep the rhythm!",
                "action": None,
            }
        )
    else:
        items.append(
            {
                "text": f"{first['display_name']} is ahead by {round(first['value'] - me['value'], 2)} {unit} this week.",
                "action": None,
            }
        )
    for row in rows:
        if row["can_cheer"]:
            items.append(
                {
                    "text": f"{row['display_name']} reached the {goal_name} goal. Send a cheer to keep the motivation up.",
                    "action": "cheer",
                    "member_id": row["member_id"],
                }
            )
    return {"habit": habit, "items": items[:5]}


@bp.get("/api/v1/feed")
@auth_required
def feed():
    habit = _habit()
    if not habit:
        return err("Habit must be exercise or water.", "unsupported_habit", 422, "habit")
    try:
        limit = min(max(int(request.args.get("limit", 10)), 1), 30)
    except (TypeError, ValueError):
        return err("Limit must be a number.", "validation_error", 422, "limit")
    with conn() as connection:
        boards = {h: _leaderboard(connection, g.user_id, h)[1] for h in ("exercise", "water")}
    texts = {
        "exercise": "reached the weekly exercise goal",
        "water": "reached the water target so far this week",
    }
    items = [
        {
            "id": f"{row['member_id']}-{h}",
            "member_id": row["member_id"],
            "display_name": row["display_name"],
            "initials": row["initials"],
            "habit": h,
            "text": texts[h],
            "cheered_by_me": row["cheered_by_me"],
            "cheer_count": row["cheer_count"],
            "can_cheer": row["can_cheer"],
        }
        for h, rows in boards.items() for row in rows
        if not row["is_me"] and row["goal_reached"]
    ]
    return {"items": items[:limit]}
