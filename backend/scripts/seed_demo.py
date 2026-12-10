"""Fill the database with realistic demo data for presenting Activ-Ate.

Run from the repository root after applying schema.sql and importing sports:
    python backend/scripts/import_sports.py
    python backend/scripts/seed_demo.py

All dates are relative to today, so the dashboard, streaks and community
leaderboard always look "live". Demo accounts use the @demo.activate email
domain; running the script again deletes and recreates only those accounts.

Accounts (see backend/README.md):
    admin / admin123     study administrator
    test  / 12345678     empty participant (onboarding done, no network)
    emma, james, olivia, michael, sophie, daniel, ryan / demo1234
                         participants with 8 weeks of data, all see each other
    grace / demo1234     control group: no network, Community off
"""

import random
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).parents[1]))
from config import DATABASE_URL

PASSWORD = "demo1234"
ADMIN_PASSWORD = "admin123"
TEST_PASSWORD = "12345678"
DOMAIN = "demo.activate"
DAYS = 56  # eight weeks of history
INTENSITY = {"light": 0.8, "medium": 1.0, "high": 1.2}

random.seed(42)
TODAY = date.today()

# username, first, last, gender, birth, height, start kg, goal kg, goals,
# activity goals [(sport_id, minutes, sessions/week)], consistency 0-1, water target
USERS = [
    ("emma", "Emma", "Johnson", "female", date(2001, 4, 12), 168, 66.0, 61.0,
     ["lose_weight", "improve_stamina"], [("running", 40, 3), ("yoga", 45, 2)], 0.85, 2.0),
    ("james", "James", "Smith", "male", date(1999, 9, 3), 181, 74.0, 79.0,
     ["gain_muscle"], [("strength-training", 60, 4), ("cycling", 45, 1)], 0.9, 2.5),
    ("olivia", "Olivia", "Brown", "female", date(2000, 1, 22), 163, 58.0, 58.0,
     ["improve_stamina"], [("swimming", 45, 3), ("pilates", 50, 1)], 0.75, 2.0),
    ("michael", "Michael", "Davis", "male", date(1998, 6, 30), 176, 88.0, 80.0,
     ["lose_weight"], [("walking", 50, 4), ("hiit", 25, 2)], 0.6, 2.5),
    ("sophie", "Sophie", "Wilson", "female", date(2002, 11, 8), 171, 63.0, 65.0,
     ["gain_muscle", "improve_stamina"], [("crossfit", 50, 3), ("running", 30, 1)], 0.8, 2.2),
    ("daniel", "Daniel", "Taylor", "male", date(1997, 3, 17), 185, 81.0, 81.0,
     ["improve_stamina"], [("cycling", 75, 3), ("running", 35, 1)], 0.7, 2.5),
    ("grace", "Grace", "Miller", "female", date(2003, 8, 5), 160, 55.0, 55.0,
     ["dont_know"], [("dancing", 60, 2), ("walking", 30, 2)], 0.5, 1.8),
    ("ryan", "Ryan", "Anderson", "male", date(2000, 12, 1), 179, 77.0, 75.0,
     ["lose_weight", "gain_muscle"], [("boxing", 60, 2), ("weightlifting", 55, 2)], 0.65, 2.5),
]

TITLES = {
    "running": ["Morning run", "Easy 5K", "Tempo run", "Long run"],
    "yoga": ["Vinyasa flow", "Evening yoga", "Stretch & breathe"],
    "strength-training": ["Push day", "Pull day", "Leg day", "Full body"],
    "weightlifting": ["Heavy squats", "Bench session", "Deadlift day"],
    "cycling": ["Hill ride", "Recovery spin", "Riverside loop"],
    "swimming": ["Pool laps", "Technique drills", "Endurance swim"],
    "pilates": ["Core pilates", "Reformer class"],
    "walking": ["Park walk", "Walk to campus", "Evening walk"],
    "hiit": ["Tabata", "20-min HIIT"],
    "crossfit": ["WOD", "Metcon"],
    "dancing": ["Salsa class", "Dance practice"],
    "boxing": ["Bag work", "Sparring"],
}
DISTANCE_KMH = {"running": 10, "cycling": 24, "swimming": 2.4, "walking": 5}

MEALS = {
    "breakfast": [("Greek yogurt with granola and berries", 380, 22, 48, 10),
                  ("Oatmeal with banana and peanut butter", 450, 14, 66, 14),
                  ("Coffee and a wholegrain croissant", 330, 9, 42, 13),
                  ("Scrambled eggs on toast", 410, 24, 30, 21)],
    "lunch": [("Pasta al pomodoro with parmesan", 620, 21, 98, 15),
              ("Chicken salad with quinoa", 540, 42, 45, 19),
              ("Tuna poke bowl", 610, 36, 72, 17),
              ("Margherita pizza (half)", 560, 23, 70, 20),
              ("Lentil soup with bread", 480, 24, 70, 9)],
    "snack": [("Apple and almonds", 210, 5, 22, 12),
              ("Protein shake", 180, 30, 8, 3),
              ("Rice cakes with hummus", 170, 6, 24, 6)],
    "dinner": [("Grilled salmon with potatoes and greens", 650, 40, 45, 30),
               ("Risotto with mushrooms", 590, 15, 88, 18),
               ("Turkey stir-fry with rice", 610, 44, 70, 14),
               ("Minestrone and grilled chicken", 520, 41, 46, 15)],
}

COACH_CHAT = [
    ("user", "Hi! How can I get better at running longer distances?"),
    ("assistant", "Great goal! Build up gradually: add about 10% to your longest weekly "
     "run each week, keep most runs at an easy, conversational pace, and include one "
     "rest day after your long run. Your current 3x40 min plan is a solid base."),
    ("user", "Should I eat something before my morning run?"),
    ("assistant", "For runs under an hour, a small snack 30–60 minutes before works well: "
     "a banana or a slice of toast with honey. Drink a glass of water too, and have a "
     "protein-rich breakfast afterwards to support recovery."),
]


def ts(day, hour):
    return datetime.combine(day, time(hour, random.randint(0, 59)), tzinfo=timezone.utc)


def seed_user(cx, sports, info, number):
    (username, first, last, gender, dob, height, start_kg, goal_kg,
     goals, plan, consistency, water_target) = info
    joined = TODAY - timedelta(days=DAYS + 2)
    uid = cx.execute(
        "INSERT INTO users(username,email,password_hash,first_name,last_name,gender,"
        "date_of_birth,height_cm,onboarding_step,participant_no,created_at) "
        "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'done',%s,%s) RETURNING id",
        (username, f"{username}@{DOMAIN}", HASH, first, last, gender, dob, height,
         number, ts(joined, 10)),
    ).fetchone()[0]

    # Goals, sports and targets.
    for goal in goals:
        cx.execute("INSERT INTO user_goals VALUES(%s,%s)", (uid, goal))
    for sport_id, minutes, sessions in plan:
        name = sports[sport_id][0]
        cx.execute("INSERT INTO user_sports VALUES(%s,%s,%s)", (uid, sport_id, name))
        cx.execute(
            "INSERT INTO activity_goals(user_id,sport_id,sport_name,minutes_per_session,"
            "sessions_per_week) VALUES(%s,%s,%s,%s,%s)", (uid, sport_id, name, minutes, sessions))
    if gender == "male":
        sex_adjustment = 5
    else:
        sex_adjustment = -161
    if "gain_muscle" in goals:
        kcal_change = 250
        protein_per_kg = 1.8
    elif "lose_weight" in goals:
        kcal_change = -400
        protein_per_kg = 1.4
    else:
        kcal_change = 0
        protein_per_kg = 1.4
    kcal = round((10 * start_kg + 6.25 * height - 5 * 24 + sex_adjustment) * 1.55 + kcal_change, -1)
    protein = round(start_kg * protein_per_kg)
    nutrition = {"calories": kcal, "protein": protein, "carbs": round(kcal * 0.5 / 4),
                 "fat": round(kcal * 0.28 / 9), "water": water_target}
    for nutrient, amount in nutrition.items():
        cx.execute("INSERT INTO nutrition_goals VALUES(%s,%s,%s)", (uid, nutrient, amount))
    if goal_kg != start_kg:
        target_date = TODAY + timedelta(days=90)
    else:
        target_date = None
    cx.execute("INSERT INTO weight_goals VALUES(%s,%s,%s,%s)",
               (uid, start_kg, goal_kg, target_date))
    cx.execute(
        "INSERT INTO target_history VALUES(%s,'activity',%s,%s),(%s,'nutrition',%s,%s)",
        (uid, joined, Jsonb([{"sport_id": s, "sport_name": sports[s][0],
                              "minutes_per_session": m, "sessions_per_week": n}
                             for s, m, n in sorted(plan, key=lambda p: sports[p[0]][0])]),
         uid, joined, Jsonb([{"nutrient": k, "amount": v} for k, v in sorted(nutrition.items())])),
    )

    # Body weight: weekly weigh-ins drifting toward the goal.
    weeks = DAYS // 7
    for w in range(weeks + 1):
        day = TODAY - timedelta(days=DAYS - 7 * w)
        kg = start_kg + (goal_kg - start_kg) * 0.45 * w / weeks + random.uniform(-0.4, 0.4)
        cx.execute("INSERT INTO body_weights(user_id,weight_kg,measured_on,created_at) "
                   "VALUES(%s,%s,%s,%s)", (uid, round(kg, 1), day, ts(day, 8)))

    # Workouts: follow the weekly plan with some skipped sessions.
    weekdays = {0: [], 1: [], 2: [], 3: [], 4: [], 5: [], 6: []}
    slots = [0, 2, 4, 5, 1, 3, 6]
    i = 0
    for sport_id, minutes, sessions in plan:
        for _ in range(sessions):
            weekdays[slots[i % 7]].append((sport_id, minutes))
            i += 1
    weight = start_kg
    for offset in range(DAYS, -8, -1):
        day = TODAY - timedelta(days=offset)
        for sport_id, minutes in weekdays[day.weekday()]:
            planned = day > TODAY
            if not planned and random.random() > consistency:
                continue
            dur = max(10, minutes + random.choice([-10, -5, 0, 0, 5, 10, 15]))
            intensity = random.choices(list(INTENSITY), [2, 5, 3])[0]
            name, met = sports[sport_id]
            if planned:
                kcal_w = 0
                status = "planned"
            else:
                kcal_w = round(float(met) * weight * dur / 60 * INTENSITY[intensity])
                status = "done"
            if sport_id in DISTANCE_KMH:
                dist = round(DISTANCE_KMH[sport_id] * dur / 60 * random.uniform(0.9, 1.1), 2)
            else:
                dist = None
            cx.execute(
                "INSERT INTO workouts(user_id,sport_id,sport_name,title,performed_on,duration_min,"
                "distance_km,intensity,notes,kcal,status,created_at) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (uid, sport_id, name, random.choice(TITLES.get(sport_id, [name])), day, dur,
                 dist, intensity, random.choice([None, None, None, "Felt great!", "Tough but good",
                                                 "Legs a bit tired"]),
                 kcal_w, status, ts(min(day, TODAY), 18)))

    # Meals and water for every past day (some days left incomplete).
    for offset in range(DAYS, -1, -1):
        day = TODAY - timedelta(days=offset)
        if random.random() > consistency + 0.1:
            continue
        for meal_type, options in MEALS.items():
            if meal_type == "snack" and random.random() < 0.4:
                continue
            if offset == 0 and meal_type == "dinner":
                continue  # today: dinner not eaten yet
            desc, k, p, c, f = random.choice(options)
            scale = random.uniform(0.85, 1.15)
            cx.execute(
                "INSERT INTO meals(user_id,eaten_on,meal_type,description,source,kcal,protein_g,"
                "carbs_g,fat_g,created_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (uid, day, meal_type, desc, random.choice(["manual", "ai"]), round(k * scale, 1),
                 round(p * scale, 1), round(c * scale, 1), round(f * scale, 1),
                 ts(day, {"breakfast": 8, "lunch": 13, "snack": 16, "dinner": 20}[meal_type])))
        # Today the day is not over yet, so only 60% of the water has been drunk.
        if offset == 0:
            today_factor = 0.6
        else:
            today_factor = 1
        water = round(water_target * random.uniform(0.7, 1.2) * today_factor, 1)
        cx.execute("INSERT INTO daily_logs VALUES(%s,%s,%s)", (uid, day, water))
    return uid


def main():
    global HASH
    HASH = generate_password_hash(PASSWORD)
    with psycopg.connect(DATABASE_URL) as cx:
        sports = {r[0]: (r[1], r[2]) for r in cx.execute("SELECT id,name,met FROM sports")}
        needed = {s for u in USERS for s, _, _ in u[9]}
        if missing := needed - sports.keys():
            sys.exit(f"Missing sports {missing}: run scripts/import_sports.py first.")

        cx.execute("DELETE FROM users WHERE email LIKE %s", (f"%@{DOMAIN}",))
        taken = cx.execute("SELECT username FROM users WHERE username = ANY(%s)",
                           ([u[0] for u in USERS] + ["admin", "test"],)).fetchall()
        if taken:
            sys.exit(f"Usernames already used by real accounts: {[r[0] for r in taken]}")
        start_no = cx.execute("SELECT COALESCE(MAX(participant_no),0) FROM users").fetchone()[0]

        cx.execute(
            "INSERT INTO users(username,email,password_hash,first_name,last_name,gender,"
            "date_of_birth,height_cm,onboarding_step,role) "
            "VALUES('admin',%s,%s,'Study','Admin','other','1990-01-01',175,'done','admin')",
            (f"admin@{DOMAIN}", generate_password_hash(ADMIN_PASSWORD)))
        ids = [seed_user(cx, sports, info, start_no + n + 1) for n, info in enumerate(USERS)]

        # An empty participant for trying the app from scratch.
        test_id = cx.execute(
            "INSERT INTO users(username,email,password_hash,first_name,last_name,gender,"
            "date_of_birth,height_cm,onboarding_step,participant_no) "
            "VALUES('test',%s,%s,'Test','User','other','2000-01-01',175,'done',%s) RETURNING id",
            (f"test@{DOMAIN}", generate_password_hash(TEST_PASSWORD), start_no + len(USERS) + 1),
        ).fetchone()[0]
        cx.execute("INSERT INTO body_weights(user_id,weight_kg,measured_on) "
                   "VALUES(%s,70,%s)", (test_id, TODAY))

        # Community: everyone sees everyone except Grace (control group, no network).
        community = [uid for uid, info in zip(ids, USERS) if info[0] != "grace"]
        for a in community:
            for b in community:
                if a != b:
                    cx.execute("INSERT INTO networks(viewer_id,target_id) VALUES(%s,%s)", (a, b))
        cx.execute("UPDATE users SET community_enabled=false WHERE id=%s", (ids[USERS.index(
            next(u for u in USERS if u[0] == "grace"))],))

        # Cheers for this week and last week.
        monday = TODAY - timedelta(days=TODAY.weekday())
        for week in (monday - timedelta(days=7), monday):
            for _ in range(12):
                a, b = random.sample(community, 2)
                cx.execute("INSERT INTO cheers(from_user,to_user,habit,week_start) "
                           "VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                           (a, b, random.choice(["exercise", "exercise", "water"]), week))

        # A sample AI Coach conversation for the main demo user.
        conv = cx.execute("INSERT INTO chat_conversations(user_id,created_at) VALUES(%s,%s) "
                          "RETURNING id", (ids[0], ts(TODAY - timedelta(days=3), 9))).fetchone()[0]
        for n, (role, content) in enumerate(COACH_CHAT):
            cx.execute("INSERT INTO chat_messages(conversation_id,role,content,created_at) "
                       "VALUES(%s,%s,%s,%s)", (conv, role, content,
                                               ts(TODAY - timedelta(days=3), 9) + timedelta(minutes=n)))

    print(f"Seeded {len(USERS)} demo users (password {PASSWORD}), "
          f"admin / {ADMIN_PASSWORD} and test / {TEST_PASSWORD}.")


if __name__ == "__main__":
    main()
