# Activ-Ate – REST API contract (v1)

This is the contract between the frontend (`assets/js/api.js`) and the Flask backend in `backend/api/`.
It describes what the backend currently does. The optional in-browser mock (`assets/js/mock/`) is an older
prototype of the same endpoints; when the two differ, the backend is right.

---

## Health check

### `GET /health` — public
`200 { "status": "ok", "database": "ok" }`

`503 { "error": "server_error", "message": "Database unavailable." }` if the database cannot be reached.

---

## 1. Conventions

| Topic | Rule |
| --- | --- |
| Base URL | `/api/v1` on the backend URL configured in `assets/js/config.js`; local/demo deployments serve the frontend with `python3 -m http.server 8080`. |
| Format | JSON request and response bodies, `Content-Type: application/json`. |
| Dates | ISO date strings `YYYY-MM-DD`; "today" is the server's date. Timestamps ISO 8601 with time zone. |
| Units | Metric only: kg, cm, minutes, km, kcal, grams, liters, hours. |
| IDs | Opaque strings (UUIDs recommended). The frontend never parses them. |
| Auth | `Authorization: Bearer <access_token>` on every endpoint except those marked **public**. |
| Week | Monday–Sunday. |
| Empty success | `204 No Content` for logout and `DELETE /workouts/{id}`. Everything else returns JSON. |

### Error format (all non-2xx responses)

```json
{ "error": "validation_error", "message": "Duration must be between 1 and 600 minutes.", "field": "duration_min" }
```

- `message` is shown to the user as-is, so write it in plain English.
- `field` (optional) is the name of the form field; the frontend puts the message right under that input.

| Status | `error` | When | Frontend behaviour |
| --- | --- | --- | --- |
| 401 | `unauthorized` / `invalid_credentials` | Missing/expired access token, wrong login | silent `POST /auth/refresh` + retry once, else redirect to sign-in |
| 403 | `forbidden` / `community_disabled` | Admin route for a participant / no Community | toast / back to dashboard |
| 404 | `not_found` | Unknown id, member not in your network | message / toast |
| 409 | `conflict`, `already_cheered`, `goal_not_reached` | Business rule violated | message under field or toast |
| 422 | `validation_error`, `unsupported_habit` | Invalid input | message under `field` |
| 423 | `experiment_paused` | The admin paused the study | redirect to `waiting.html` |
| 429 | `rate_limit` | Daily meal-estimate limit reached | toast |
| 503 | `ai_unavailable`, `server_error` | AI provider or database failed | "try again or enter manually" |
| 504 | `timeout` | Meal estimate timed out | "try again or enter manually" |

---

## 2. Authentication

- **Access token**: JWT, valid ~15 min, returned in the JSON body. The frontend keeps it in `sessionStorage`.
- **Access token lifetime**: `ACCESS_TOKEN_TTL_MINUTES` (default 15).
- **Refresh token**: random string, valid 30 days, set by the backend as cookie
  `Set-Cookie: refresh_token=…; HttpOnly; SameSite=<COOKIE_SAMESITE>; Path=/api/v1/auth` (`Secure` when
  `COOKIE_SECURE=true`). Only its hash is stored.
- On page load the frontend calls `GET /me` with the stored access token and falls back to `POST /auth/refresh`.
  Each refresh rotates the token; the replaced token stays valid for 30 seconds so parallel tabs do not sign each other out.

### `GET /auth/username-available?username=lena.meier` — public
`200 { "available": true }` · `{ "available": false, "reason": "too_short" | "invalid" }` (shorter than 3 characters / contains `@`).

### `POST /auth/register` — public
```json
{ "first_name": "Lena", "last_name": "Meier", "username": "lena.meier", "email": "lena@example.com",
  "password": "secret123", "gender": "female", "date_of_birth": "1999-04-12", "weight_kg": 64, "height_cm": 170 }
```
All fields are required. `first_name`, `last_name`, `username`, `email`, `password` and `gender` must be non-empty
text (422 with `field`); username and email are stored in lower case. The username cannot contain `@`; username
and email must be unique (409, field `username` / `email`); password ≥ 8; `date_of_birth` a valid date; weight 30–300 and
height 100–250 (422). Creates the user with `onboarding_step = "2"`, the next `participant_no` and a first `body_weights` row.
Sets the refresh cookie.
`201 { "access_token": "…", "user": User }`

### `POST /auth/login` — public
`{ "username": "lena.meier", "password": "…" }` — `username` may also be the email (text with `@` is looked up as
an email first, otherwise as a username). `200 { "access_token": "…", "user": User }` · `401 invalid_credentials`
with the **same message** for unknown user and wrong password. There is no login rate limit.

### `POST /auth/refresh` — public (uses cookie)
`200 { "access_token": "…", "user": User }` · `401` if no/invalid cookie.

### `POST /auth/logout`
Revokes the session, clears the cookie. `204`.

### `User` object
```json
{ "id": "u-1", "username": "lena.meier", "email": "lena@example.com", "first_name": "Lena", "last_name": "Meier",
  "initials": "LM", "gender": "female", "date_of_birth": "1999-04-12", "height_cm": 170,
  "onboarding_step": "done", "goals": ["gain_muscle", "improve_stamina"],
  "sports": [{ "name": "Weightlifting", "sport_id": "weightlifting" }, { "name": "Underwater rugby", "sport_id": null }],
  "role": "user", "network_id": "my-network", "app": { "paused": false, "community_enabled": true },
  "current_weight_kg": 64, "created_at": "2026-08-18T09:00:00Z" }
```
`onboarding_step` is `"2"`, `"3"`, `"4"` (text) while onboarding runs and `"done"` afterwards. The frontend sends users
with an unfinished onboarding back to `signup.html`. `network_id` is `null` when the participant sees nobody.

---

## 3. Profile, goals & onboarding

Main goals: `lose_weight | gain_muscle | improve_stamina | dont_know` (multiple allowed; `dont_know` alone).
Nutrients: `calories (kcal) | protein (g) | carbs (g) | fat (g) | water (L)`.

### `GET /me` → `User`

### `PUT /me/goals` (onboarding step 2)
```json
{ "goals": ["gain_muscle", "improve_stamina"],
  "sports": [{ "name": "Padel", "sport_id": "padel" }, { "name": "Underwater rugby", "sport_id": null }] }
```
Sports come from the autocomplete; `sport_id: null` = free text not in the sports list (keep it – see ARCHITECTURE.md › Sports list).
At least one goal and one sport (422). Sets `onboarding_step` 2 → 3. `200 { goals, sports }`.

### `GET /me/targets` → `Targets`
```json
{ "goals": ["gain_muscle"], "sports": [ … ],
  "activity_goals": [{ "id": "ag1", "sport": "Weightlifting", "sport_id": "weightlifting", "minutes_per_session": 60, "sessions_per_week": 4 }],
  "nutrition_goals": [{ "nutrient": "protein", "amount": 140, "unit": "g" }],
  "weight_goal": { "start_kg": 62.5, "target_kg": 67, "target_date": "2027-02-01", "current_kg": 64 },
  "current_weight_kg": 64,
  "computed_defaults": { "kcal": 2350, "protein_g": 115 } }
```
`computed_defaults` = recommended values from profile (formula in ARCHITECTURE.md › Suggested targets); the onboarding pre-fills them.

### `PUT /me/targets` (onboarding step 3 and Goals page)
All keys optional; only sent keys are replaced.
```json
{ "goals": ["gain_muscle"], "sports": [ … ],
  "activity_goals": [{ "sport": "Running", "sport_id": "running", "minutes_per_session": 20, "sessions_per_week": 7 }],
  "nutrition_goals": [{ "nutrient": "protein", "amount": 200 }],
  "current_weight_kg": 64.5,
  "weight_goal": { "target_kg": 67, "target_date": "2027-02-01" } }
```
`goals` and `sports` are replaced only when both are sent. `weight_goal: null` removes it. A changed
`current_weight_kg` inserts a new `body_weights` row (history is kept). Activity and nutrition changes are stored in
`target_history` and apply from today.
Validation: nutrition goals unique per nutrient, amount > 0; weight and target weight 30–300; target date in the future
(an unchanged existing date is allowed). Minutes (5–300) and sessions (1–7) are limited by the frontend only.
Sets step → `"4"` unless onboarding is done. `200 Targets`.

### `POST /me/onboarding/complete`
Sets `onboarding_step = "done"` (no default goals are added). There is **no matching**:
a new participant sees nobody until the admin connects them (see "Admin & study control"). No sharing settings
exist: community data is shared automatically with the participants who see this person.
```json
{ "network": { "id": "my-network", "member_count": 1, "criteria": [] } }
```

### `POST /goals/check`
Body = unsaved form values (`goals`, `activity_goals`, `nutrition_goals`, `current_weight_kg`, `weight_goal`). Rule-based, no AI.
`200 { "checks": [{ "status": "ok" | "warning", "text": "300 exercise minutes per week planned – meets the WHO recommendation of 150 min." }] }`

---

## 4. Sports (autocomplete)

### `GET /sports?q=pad&limit=8` — public
`200 { "items": [{ "id": "padel", "name": "Padel", "met": 6.0 }] }`
Results are ordered by name, including when `q` is empty.
Search should also match aliases (e.g. "gym" → Weightlifting, "unihockey" → Floorball). Seed list: `assets/data/sports.json`.

---

## 5. Dashboard & daily check-in

### `GET /dashboard?date=2026-10-17`
```json
{ "date": "2026-10-17",
  "week": { "minutes": 127, "target_minutes": 300, "sessions_done": 3, "sessions_planned": 7 },
  "days": [{ "date": "2026-10-12", "minutes": 0 }, …, { "date": "2026-10-18", "minutes": null }],
  "checkin": { "water_l": 0.5 },
  "today": { "kcal": 1520, "kcal_target": 2600, "protein_g": 100, "protein_target_g": 140,
             "minutes": 45, "sessions": 1 },
  "streak": { "current": 14, "best": 14 },
  "goal_progress": [{ "kind": "activity", "label": "Weightlifting · 60 min · 4×/week", "done": 1, "target": 4, "unit": "sessions" },
],
  "recent_workouts": [Workout, …5],
  "network_top": [{ "member_id": "net-…-3", "display_name": "David L.", "initials": "DL", "is_me": false, "value": 322, "rank": 1 }, …4],
  "network_note": "You are 195 min behind David L.",
  "feed": [FeedItem, …2] }
```
`days[].minutes` is `null` for future days. Targets are `null` when no goal is set. `goal_progress` lists the activity
goals (sessions done this week per sport). `network_top` (top 5 of the exercise leaderboard), `network_note` and
`feed` (exercise goals reached) are empty when the participant has no Community.

### `PUT /daily-logs` (water check-in)
Saves a water check-in: `{ "date": "2026-10-17", "water_l": 1.5 }`. The date defaults to today; `water_l` must be between 0 and 10 liters, or `null` to clear it. Returns the saved date and water amount.

---

## 6. Workouts

### `Workout`
```json
{ "id": "w-1", "sport": "Running", "sport_id": "running", "title": "Greifensee loop", "performed_on": "2026-10-17",
  "duration_min": 38, "distance_km": 6.2, "intensity": "medium", "notes": "", "kcal": 397,
  "status": "done", "created_at": "2026-10-17T17:02:11Z" }
```
`intensity` ∈ `light | medium | high`; `status` ∈ `done | planned` (planned sessions do not count until done).

### `GET /workouts?limit=15&cursor=…&sport=Running&status=planned`
Newest first. `200 { "items": [Workout], "next_cursor": "15" | null }`.

### `GET /workouts/stats?weeks=8` (1–26; the Workouts page asks for 9)
```json
{ "weeks": [{ "week_start": "2026-08-24", "minutes": 255 }, …],
  "target_minutes": 300,
  "week": { "minutes": 127, "target_minutes": 300, "sessions_done": 3, "sessions_planned": 7 },
  "by_sport": [{ "sport": "Running", "minutes": 63 }],
  "goal_progress": [ …activity items as in /dashboard… ],
  "personal_bests": [{ "label": "Longest session", "value": "70 min", "detail": "Weightlifting, 2026-09-12" }] }
```

### `POST /workouts`
```json
{ "sport": "Running", "sport_id": "running", "title": null, "performed_on": "2026-10-17", "duration_min": 38,
  "distance_km": 6.2, "intensity": "medium", "notes": "", "status": "done" }
```
Validation: sport and duration required, duration ≥ 1 (the database allows up to 600), valid date (default today).
Free-text sports are saved with `sport_id: null`. `intensity`, `status` and `distance_km` are not validated by the
backend; the form only allows today or earlier and distance 0–500.
Backend computes `kcal` (ARCHITECTURE.md › Calories burned). `201 { "workout": Workout, "week": WeekSummary }`.

### `PATCH /workouts/{id}` — only `{ "status": "done" | "planned" }` → `200 { workout, week }` (`week` = current week)
### `DELETE /workouts/{id}` → `204` · 404 if unknown or not yours.

---

## 7. Nutrition

### `Meal`
```json
{ "id": "m-1", "eaten_on": "2026-10-17", "meal_type": "dinner", "description": "Toast / bread, Cheese, Tomato …",
  "source": "ai" | "manual", "kcal": 807, "protein_g": 65, "carbs_g": 54, "fat_g": 33, "created_at": "…" }
```
`meal_type` ∈ `breakfast | lunch | dinner | snack`.

### `GET /nutrition/summary?date=2026-10-17`
`200 { "date": "…", "totals": { "kcal": 1520, "protein_g": 100, "carbs_g": 188, "fat_g": 38 }, "targets": { "kcal": 2600, "protein_g": 140, "carbs_g": 314, "fat_g": 87 } }`

Targets are `null` for nutrients without a saved goal.

### `GET /meals?date=2026-10-17` → `200 { "items": [Meal] }` (breakfast → lunch → snack → dinner)

### `POST /meals/estimate` — **AI**, step 1 of 2 (does NOT create a meal)
`{ "text": "100 g toast, 50 g cheese, 1 tomato, 150 g chicken, 10 g butter", "meal_type": "dinner" }`
```json
{ "estimate_id": "e-7c1e",
  "items": [{ "name": "Toast / bread", "amount_g": 100, "kcal": 265, "protein_g": 9, "carbs_g": 49, "fat_g": 3.2, "assumed": false },
            { "name": "Tomato", "amount_g": 120, "kcal": 22, "protein_g": 1.1, "carbs_g": 4.7, "fat_g": 0.2, "assumed": true }],
  "totals": { "kcal": 807, "protein_g": 69.2, "carbs_g": 54.4, "fat_g": 33.4 } }
```
`assumed: true` = the AI guessed the amount. Text 3–500 chars; max 30 estimates/user/day (429). Timeout 15 s → 504.

### `POST /meals` — step 2 (confirm) or manual entry
```json
{ "estimate_id": "e-7c1e", "meal_type": "dinner", "eaten_on": "2026-10-17", "description": "Toast / bread, Cheese, Tomato …",
  "kcal": 807, "protein_g": 65, "carbs_g": 54, "fat_g": 33 }
```
Manual entry: same without `estimate_id`. With `estimate_id`: must belong to user and be `pending` (409 otherwise);
mark it `confirmed`. Values ≥ 0, kcal ≤ 5000.
`201 { "meal": Meal, "totals": DayTotals }`

### `DELETE /meals/{id}` → `200 { "totals": DayTotals }`

---

## 8. AI recommendations (not cached – one AI request per call)

| Endpoint | Response |
| --- | --- |
| `GET /recommendations/daily` | `{ "workout": "…", "nutrition": "…", "suggested_session": null, "generated_at": "…" }` |
| `GET /recommendations/workout` | `{ "text": "…", "tips": ["…", "…"], "generated_at": "…" }` |
| `GET /recommendations/nutrition` | `{ "text": "…", "more_of": ["Protein · avg 115 / 140 g"], "watch": ["…"], "generated_at": "…" }` |

The AI receives goals, sports and weekly target only. `suggested_session` is currently always `null`; the dashboard's
"Add to my plan" button (→ `POST /workouts` with `status: "planned"`) is shown only if it is set. 503 `ai_unavailable` on failure.

---

## 9. Community (admin-assigned network – no friends, no messages)

The **admin decides** whom each participant sees (ARCHITECTURE.md › Visibility network; endpoints under
"Admin & study control"). A participant's Community contains only themselves plus those people.
There is no friend request, no search for other users and no messaging. The only social action is a **cheer**
for a member who reached their goal. Habits: `exercise | water`.

### `GET /community/network`
```json
{ "id": "my-network", "member_count": 5,
  "criteria": [],
  "explanation": "For this study you see a selection of other participants. You only see the people shown here.",
  "shared_data": ["Exercise minutes", "Workout type and duration", "Streaks", "Water intake"] }
```

### `GET /community/leaderboard?habit=exercise&period=week`
```json
{ "habit": "exercise", "unit": "min", "period": "week", "target_label": "Weekly target",
  "rows": [{ "member_id": "net-…-3", "display_name": "David L.", "initials": "DL", "is_me": false, "rank": 1,
             "value": 322, "target": 300, "daily_target": 43, "streak": 4, "change_pct": 12, "active_today": true,
             "goal_reached": true, "vs_me": 195, "cheered_by_me": false, "cheer_count": 3, "can_cheer": true },
           { "member_id": "me", "display_name": "You", "is_me": true, … }],
  "summary": { "my_rank": 5, "member_count": 8, "top_streak": { "days": 9, "display_name": "Sam R." },
               "gap_to_first": 195, "gap_unit": "min" } }
```
- `value`: exercise = minutes this week; water = liters this week.
- `target`: exercise = weekly target; water = daily target × days elapsed this week.
- Ranking: exercise and water by `value`.
- `vs_me`: difference to the current user. `null` on the user's own row.
- `can_cheer = !is_me && goal_reached && !cheered_by_me`.
- The current user's row has `member_id: "me"`. Display names are `First L.` only.

### `GET /community/members/{member_id}?habit=water&period=week|month|all`
404 if the member is not in the user's network.
```json
{ "member": { "id": "net-…-3", "display_name": "David Lehmann", "initials": "DL", "joined": "2025-01-01",
              "sports": ["Running", "Cycling"], "rank": 1, "streak": 30 },
  "habit": "water", "period": "week", "unit": "L",
  "targets": { "member": "2 L / day", "me": "2 L / day" },
  "totals": { "member": 12.7, "me": 11.2 },
  "log": [{ "date": "2026-10-17", "label": null, "value": 2.2, "unit": "L", "met": true },
          { "date": "2026-10-16", "label": null, "value": 1.8, "unit": "L", "met": false }],
  "goal_reached": true, "cheered_by_me": false, "cheer_count": 2, "can_cheer": true }
```
`log`: last 8 entries – exercise: sport + minutes (only workouts, no notes); water: value + `met`.

### `POST /community/members/{member_id}/cheers`
`{ "habit": "exercise" }` → `201 { "cheered": true, "cheer_count": 4 }`
409 `goal_not_reached` if the member has not reached the goal; 409 `already_cheered` (one cheer per member, habit and week).

### `GET /community/insights?habit=exercise` — rule-based (no AI), max. 5 items
`{ "habit": "exercise", "items": [{ "text": "David L. is ahead by 195 min…", "action": null },
                                    { "text": "Sarah K. reached the exercise goal…", "action": "cheer", "member_id": "net-…-1" }] }`
`action` is `"cheer"` or `null` – nothing else (no messages, no invites).

### `GET /feed?limit=10`
`{ "items": [{ "id": "…-water", "member_id": "…", "display_name": "David L.", "initials": "DL", "habit": "water",
               "text": "reached the water target so far this week", "cheered_by_me": false, "cheer_count": 2, "can_cheer": true }] }`
One item per network member and habit (exercise and water) whose goal is reached this week.

---

## 10. AI Coach

### `GET /coach/context`
`{ "items": [{ "label": "Name", "value": "Lena Meier" }, { "label": "Height", … }, { "label": "Weight", … },
             { "label": "Sports", … }, { "label": "Weekly activity target", "value": "300 minutes" }] }`

### `GET /coach/conversations/latest`
`{ "conversation_id": "c-1", "messages": [{ "role": "assistant" | "user", "content": "…", "created_at": "…" }] }`
Most recent conversation; `{ "conversation_id": null, "messages": [] }` if none exists.

### `POST /coach/conversations` → `201 { conversation_id, messages: [] }`

### `POST /coach/messages`
`{ "conversation_id": "c-1" | null, "text": "What should I eat before my run?", "topic": "general" | "nutrition" }`
```json
{ "conversation_id": "c-1",
  "message": { "role": "assistant", "content": "1–2 h before training: …", "created_at": "…" },
  "proposed_sessions": [{ "sport": "Running", "minutes": 20, "day": "Mon" }] }
```
Without `conversation_id` a new conversation is created. `topic` is ignored. The coach only answers questions about
fitness, nutrition, goals and the app. `proposed_sessions` is currently always `[]`; when set, the frontend shows
"Add to my plan" and, on click only, creates planned workouts via `POST /workouts`. Text 1–1000 chars; no daily limit.

---

## 11. Admin & study control

`GET /me` (and the `user` object in login/refresh responses) contains:

```json
{ "role": "user", "app": { "paused": false, "community_enabled": true } }
```

`role` is `"admin"` for the admin account. The frontend routes with it:
admin → `admin.html`, onboarding unfinished → `signup.html`,
`app.paused` → `waiting.html`, otherwise `dashboard.html`.
`app.community_enabled` is true only if the participant sees at least one
other participant and the admin switch for them is on.

While the study is paused every participant route except `/auth/*`, `/me`,
`/me/*`, `/sports` and `/goals/check` answers
`423 { "error": "experiment_paused" }`. Without Community, `/community/*` and
`/feed` answer `403 { "error": "community_disabled" }`. The Community
endpoints only return the caller plus the participants the admin lets them see.

All admin routes require the admin account (403 otherwise). Participants are
identified in the UI and in CSV files by `participant_no` (shown as `ID 7`).

| Method | Path | Body | Response |
| --- | --- | --- | --- |
| GET | `/admin/overview` | – | `{ settings, connections, users:[{ id, participant_no, …profile, sees:[2,3], seen_by:[3], community_enabled, community_active }] }` |
| PUT | `/admin/settings` | `{ experiment_paused?: bool, community_default?: bool }` | `{ settings }` |
| PUT | `/admin/users/{id}/visibility` | `{ sees: [2, 5] }` (replaces whom this participant sees) | overview |
| PUT | `/admin/users/{id}/community` | `{ enabled: bool }` | `{ user_id, community_enabled }` |
| POST | `/admin/community` | `{ enabled: bool, user_ids?: [...] }` (no ids = everyone) | overview + `message` |
| GET | `/admin/export/participants` | – | `{ filename, csv, rows }` (`;`-separated; columns `participant_id;username;first_name;last_name;email;gender;date_of_birth;height_cm;weight_kg;community`) |
| POST | `/admin/import/participants` | `{ csv, dry_run }` | `{ changes:[{participant_no, name, fields:{field:{from,to}}}], unchanged: 0, not_in_file: [], errors, applied }`; `422` with `errors` (nothing applied) |
| GET | `/admin/export/network` | – | `{ filename, csv, rows }` – columns `viewer_id;sees_id` |
| POST | `/admin/import/network` | `{ csv, dry_run }` | `{ pairs, added:[…], removed:[…], unchanged, mutual, sees_nobody:[IDs], warnings, errors, applied }`; `422` with `errors` (nothing applied) |

**Participant CSV import:** rows matched by `id` (`ID 7` or `7`) or `username`.
Only `first_name, last_name, email, gender, date_of_birth, height_cm,
weight_kg, community` are used; empty cells keep the current value (dates as
`1998-03-05` or `05.03.1998`; `weight_kg` adds a weight entry for today only if it differs from the latest weight).

**Network CSV import:** each row is `viewer ; seen` (`ID 1;ID 2` = ID 1 sees
ID 2). IDs as `ID 1` or `1`, header row optional, `;` `,` or tab. The file
replaces the whole network: participants who never appear in the first column
see nobody afterwards. Self pairs and unknown IDs are errors; duplicates are
counted once.
