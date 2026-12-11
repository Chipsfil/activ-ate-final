# Activ-Ate – Architecture

How the app works: frontend, backend, data, rules, network, AI and security. For the endpoints see
[API.md](API.md); for setup and settings see the [README](../README.md); for the VM demo see
[DEPLOYMENT.md](DEPLOYMENT.md).

---

## 1. Overview

```
Browser (static HTML/CSS/JS, port 8080)
     │  fetch, JSON, Authorization: Bearer <access token>, refresh cookie
     ▼
Flask API (backend/app.py, port 8000)
     ├── PostgreSQL (Supabase, Cloud SQL or local) via a psycopg connection pool (max. 10)
     └── AI provider (OpenAI, DeepSeek or OpenRouter) – only called by the backend
```

Backend stack: Python 3.11+, Flask, flask-cors, psycopg 3 + psycopg_pool, PyJWT, werkzeug password hashes, the
`openai` SDK (also used for the OpenAI-compatible DeepSeek and OpenRouter APIs). SQL is written by hand with bound
parameters; there is no ORM and no migration tool (`schema.sql` creates a new database).

Frontend stack: plain HTML, CSS and JavaScript (ES modules), no build step.

---

## 2. Backend

```
backend/
  app.py                 # registers the blueprints, JSON 404, database errors → 503
  config.py              # settings from backend/.env
  schema.sql             # tables and indexes
  api/common.py          # connection pool, error format, auth_required, tokens, shared helpers
  api/auth.py            # register, login, refresh, logout, username check
  api/profile.py         # /me, goals, targets, onboarding, goal check
  api/activity.py        # sports search, dashboard, daily check-in, workouts and stats
  api/nutrition.py       # meals, daily totals, AI meal estimates
  api/community.py       # network, leaderboard, member profile, cheers, insights, feed
  api/recommendations.py, coach.py, ai.py   # AI recommendations, AI Coach, provider calls
  api/admin.py           # study control, participant network, CSV import/export
  api/target_history.py  # dated snapshots of activity and nutrition targets
  api/system.py          # health check
  scripts/import_sports.py   # loads frontend/assets/data/sports.json into sports
  scripts/seed_demo.py       # demo accounts and 8 weeks of data
```

Every route except auth, `/sports` and `/health` uses `@auth_required`: it verifies the JWT, checks that the user
still exists, blocks participants while the study is paused (423; `/me`, `/me/*` and `/goals/check` stay open) and
blocks `/community/*` and `/feed` without Community (403). Admin routes additionally require `role = 'admin'`.

---

## 3. Frontend

```
index.html, signin.html, signup.html, …   one HTML file per page (layout only)
assets/css/styles.css                      design system (colours, type, components, responsive)
assets/js/config.js                        API URL + mock switch
assets/js/api.js                           the ONLY place that talks to the backend (fetch, tokens, errors)
assets/js/ui.js                            sidebar, auth guard, toasts, formatting, escaping
assets/js/theme.js                         applies the stored light/dark choice before the first paint
assets/js/motion.js                        visual behaviour only (theme toggle, animations, loading bar) – no API calls
assets/js/components/                      sport autocomplete, workout form
assets/js/pages/*.js                       one script per page
assets/js/mock/                            optional in-browser mock backend (prototype)
assets/data/sports.json                    sports catalogue with MET values
assets/fonts/, assets/img/                 self-hosted fonts, logo and icons
```

Conventions: all text from users or the backend is escaped with `esc()` before it is put into HTML; every form shows
backend validation errors under the field named in the error response; buttons show a spinner while a request runs.

### 3.1 Pages

| Page | File | Main endpoints |
| --- | --- | --- |
| Entry (redirect) | `index.html` | `GET /me`, `POST /auth/refresh` |
| Sign in | `signin.html` | `POST /auth/login` |
| Sign up (3-step onboarding) | `signup.html` | `POST /auth/register`, `PUT /me/goals`, `PUT /me/targets`, `POST /me/onboarding/complete` |
| Waiting page (study paused) | `waiting.html` | `GET /me` (polled every 15 s) |
| Dashboard | `dashboard.html` | `GET /dashboard`, `GET /recommendations/daily`, `PUT /daily-logs`, `POST /workouts`, `POST …/cheers` |
| Workouts | `workouts.html` | `GET /workouts`, `GET /workouts/stats?weeks=9`, `GET /dashboard`, `POST/PATCH/DELETE /workouts`, `GET /recommendations/workout` |
| Nutrition | `nutrition.html` | `GET /nutrition/summary`, `GET /meals`, `POST /meals/estimate`, `POST/DELETE /meals`, `GET /recommendations/nutrition`, `POST /coach/messages` |
| Goals | `goals.html` | `GET/PUT /me/targets`, `POST /goals/check` |
| Community | `community.html` | `GET /community/network`, `GET /community/leaderboard`, `GET /community/insights`, `GET /feed`, `POST …/cheers` |
| Network member | `member.html?id=…` | `GET /community/members/{id}`, `POST …/cheers` |
| AI Coach | `coach.html` | `GET /coach/context`, `GET /coach/conversations/latest`, `POST /coach/conversations`, `POST /coach/messages` |
| Admin panel | `admin.html` | `/admin/*` (admin account only) |

### 3.2 Behaviour

- **Community = admin-assigned network** (see [section 6](#6-visibility-network)). There is no automatic matching,
  no "add friend" and no messaging. The only interaction is **cheering** a member who reached a goal. Participants
  who see nobody, or whose Community the admin switched off, have no Community tab and no network cards on the
  dashboard.
- **No "share your data" step** in onboarding. Exercise minutes, workouts, streaks and water are shared
  automatically with the participants who see you; meals and body weight stay private.
- **Sports are typed with autocomplete** (onboarding, goals, workout logging); users can keep their own text if a
  sport is not in the list.
- **Daily check-in** for water on the dashboard (needed for the water comparison).
- **Study pause:** while the admin pauses the study, participants are sent to `waiting.html`.
- Onboarding has 3 steps: About you → Goals & sports → Targets. Usernames need at least 3 characters and cannot
  contain `@`.

### 3.3 Configuration (`assets/js/config.js`)

- `API_BASE_URL` – backend URL (default `http://127.0.0.1:8000/api/v1`). Override per browser with
  `localStorage.setItem('activate.apiBaseUrl', 'http://…/api/v1')`.
- `USE_MOCK_API` – `false` by default. With `true` every call is answered by the in-browser mock in
  `assets/js/mock/` (data in `localStorage`, demo login `demo` / `demo1234`, admin `Admin` / `Admin`); switch per
  browser with `localStorage.setItem('activate.useMock', 'true')`. The mock is only a prototype and does not
  include every rule of the real backend.

### 3.4 Design ("Kinetic")

- **Logo:** two athletes (red and blue) forming the letter A. Files in `assets/img/`: `logo-mark.png`,
  `favicon-32.png`, `favicon-64.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`;
  `assets/site.webmanifest` links the app icons.
- **Colours:** electric blue (`--brand`) and laser red (`--mint`) from the logo, navy sidebar. All colours are
  defined in **OKLCH** at the top of `assets/css/styles.css`; blue and red have the same lightness, gradients are
  interpolated `in oklch`, borders are semi-transparent ink. Changing the tokens re-themes the whole app.
- **Light / dark:** without a stored choice the app follows the operating system; the toggle (sidebar, or top right
  on the sign-in pages) stores `activate.theme` in localStorage. Dark mode shows depth with lighter surfaces instead
  of shadows (one token block, `/* dark */` in the CSS).
- **Rules used everywhere:** nested corners are concentric (inner radius = outer radius − padding); icon stroke width
  follows the font weight next to it; horizontal scrollers fade out at their edges.
- **Motion (`assets/js/motion.js`):** pulse on the pressed button after a successful save (shake on errors),
  dialogs grow out of the button that opened them while the page steps back, a thin loading bar appears at once while
  data loads, icon swaps crossfade with a little blur, rubber band at the end of horizontal scrollers, an ASCII
  heartbeat on the waiting page. All motion is short, never blocks input and is off with "reduce motion". The file
  only watches the DOM: deleting it leaves the app fully working.
- **Mobile:** the navigation becomes a bottom tab bar (within thumb reach); the menu button opens account, theme
  and log-out.
- **Refinements:** floating sidebar panel, a navy greeting panel on the dashboard (same design as the sidebar), glass
  (blur) for floating parts (tab bar, toasts), stacked toasts that fan out on hover, dialogs as bottom sheets on
  phones, a gliding indicator for tabs and the sidebar hover, a pointer spotlight on card edges, KPI digits that
  rise one after another, content that crossfades in where a skeleton was, cards that reveal while scrolling, and
  a light running around AI cards while the AI is thinking. All of it is CSS or `motion.js` only.
- **Type:** Inter (UI) + Newsreader italic for a few accent words. Both are **self-hosted** in `assets/fonts/`
  (SIL Open Font License, licence files included) – no request to Google Fonts.

---

## 4. Data model (PostgreSQL, see `schema.sql`)

| Table | Content |
| --- | --- |
| `users` | profile, `password_hash`, `onboarding_step` ('2','3','4','done'), `role` (user/admin), `participant_no`, `community_enabled` |
| `app_settings` | single row: `experiment_paused`, `community_default` |
| `networks` | `viewer_id` sees `target_id` (one row per direction), set by the admin |
| `refresh_sessions` | hashed refresh tokens with expiry and revocation time |
| `body_weights` | weight history; the latest row is the current weight |
| `sports` | catalogue: id (slug), name, MET, aliases |
| `user_goals`, `user_sports` | main goals and selected sports (`sport_id` null for free text) |
| `activity_goals`, `nutrition_goals`, `weight_goals` | current targets |
| `target_history` | dated JSON snapshots of activity and nutrition targets, used for past days and weeks |
| `workouts` | sport, date, duration, distance, intensity, notes, kcal, status (done/planned) |
| `meals`, `meal_estimates` | logged meals; AI estimates (processing → pending → confirmed/failed) |
| `daily_logs` | water check-in per day |
| `cheers` | one per sender, member, habit and week (unique) |
| `chat_conversations`, `chat_messages` | AI Coach history |

`schema.sql` initializes a new database; it does not migrate existing tables. Target changes apply from the day they
are saved; several changes on the same day use the latest values. Earlier unrecorded target changes cannot be
recovered, so the existing targets are the historical baseline.

---

## 5. Rules

### 5.1 Suggested targets (`computed_defaults` in `GET /me/targets`)
- BMR (Mifflin-St Jeor): `10·kg + 6.25·cm − 5·age + s`, with s = +5 (male), −161 (female), −78 (other).
- kcal = BMR × 1.55, then −400 (lose_weight) or +250 (gain_muscle; it wins if both goals are selected), rounded to 50.
- Protein: 1.8 g/kg with gain_muscle, else 1.4 g/kg.
- Nothing is saved automatically; nutrition targets exist only if the user sets them.

### 5.2 Calories burned per workout
`kcal = MET × intensity_factor × body_weight_kg × duration_min / 60`
- MET from the `sports` row matched by `sport_id` or name (Compendium of Physical Activities); unknown free-text
  sport → MET 6 and `sport_id` stays null.
- intensity_factor: light 0.8, medium 1.0, high 1.2. Body weight = latest `body_weights` row (70 kg if none).
  Height is not used because the MET formula is body-weight-based.

### 5.3 Weekly numbers
- Week = Monday–Sunday; "today" is the server's local date.
- Weekly target = Σ(minutes_per_session × sessions_per_week) of the activity goals valid on that day
  (`target_history`), 150 if there are none.
- Activity goal progress = `done` workouts this week whose sport matches the goal (sport_id or name).

### 5.4 Streaks
- Dashboard streak: consecutive days with at least one `done` workout, counting back from today (or from
  yesterday if today has none yet). Best = longest such run in the whole history.
- Community streaks per habit: exercise as above; water = consecutive days with `water_l ≥ water goal`
  (starting today if water was logged today).

### 5.5 Goal check (`POST /goals/check`) – rule based, no AI
1. Weekly planned minutes ≥ 150 (WHO) → ok, else warning.
2. Weight change rate = |target − current| ÷ weeks until target date; ≤ 0.5 kg/week → ok.
3. Protein per kg: 1.6–2.4 g/kg with gain_muscle, otherwise 0.8–2.4 g/kg (only if a protein goal is set).

---

## 6. Visibility network

Set by the admin – no automatic matching. Every participant gets a fixed ID (`users.participant_no`, ID 1 … ID N in
order of registration). The admin decides in the admin panel, or with the network CSV, whom each participant sees.
One row in `networks(viewer_id, target_id)` means "viewer sees target". New participants see nobody until the admin
connects them. A participant has a Community only if they see at least one person **and** `community_enabled` is
true (new accounts get `app_settings.community_default`). Without Community the tab is hidden, `/community/*` and
`/feed` answer 403, and `/dashboard` returns no network data.

**Leaderboard** (`_leaderboard` in `community.py`): for the user and every participant they see it computes
`value`, `target`, `streak`, `change_pct` (vs. the same days of last week), `active_today` and `goal_reached`.
It loads the daily values of all visible members with a fixed number of queries (5), independent of the number of
members and the length of their streaks. The dashboard uses a lighter version, `dashboard_leaderboard` (exercise
only, one query). `goal_reached`: exercise → minutes this week ≥ weekly target; water →
liters this week ≥ daily target × days elapsed.

**Shared data:** exercise minutes, workout sport/duration/date, streaks, water, selected sports. **Never shared:**
meals, calories, body weight, notes, email. Display name = first name + last initial; the member profile shows
the full name.

**Cheers:** allowed only if the sender sees the member, `goal_reached` is true and the sender has not cheered that
member for that habit in the current week.

**Feed and insights** are computed on request from the leaderboard (members who reached a goal; the dashboard feed
uses `dashboard_leaderboard`); there is no stored event log.

---

## 7. Sports list

- The autocomplete calls `GET /sports?q=` while typing and allows free text.
- `scripts/import_sports.py` loads `frontend/assets/data/sports.json` (102 sports with MET and aliases); running it
  again updates existing rows.
- Search: case-insensitive match on name and aliases, ordered by name.

---

## 8. AI features

All provider calls go through `get_response()` in `api/ai.py`. Keys live only in `backend/.env`; the provider is
chosen with `AI_PROVIDER` (see the [README](../README.md#ai-provider)). Every call is limited to 700 output tokens.
API usage is billed by the provider.

| Feature | Endpoint | Sent to the AI | Limits |
| --- | --- | --- | --- |
| Meal estimate | `POST /meals/estimate` | meal text and meal type (as JSON data) | 30 per user and UTC day, timeout 15 s; result validated and summed in Python |
| Recommendations | `GET /recommendations/daily\|workout\|nutrition` | goals, sports, weekly target | none, no cache (one request per call), timeout 30 s |
| Coach chat | `POST /coach/messages` | system prompt, profile (goals, sports, weekly target, age, height, weight), recent activity, last 10 messages, question | none, timeout 30 s |

- **How the AI gets data:** the AI cannot query the database or call backend functions (no tool calling). For each
  request the backend reads the data, puts it into the prompt as JSON, and sends one request; the AI only returns text.
- **Recent activity (coach only, `recent_activity()` in `coach.py`):** workouts of the last 14 days and planned for the
  next 7 (date, sport, minutes, distance, intensity, status), daily meal totals of the last 7 days and today's meals
  (type, description, kcal, protein). Totals for the last 7 days and the current week are computed in Python, because
  models often add numbers up wrongly. Workout notes and titles are not sent.
- No names, emails or usernames are sent. Profile and messages are marked as data, not instructions.
- Coach conversations are saved in PostgreSQL. The coach only answers questions about fitness, nutrition, goals and
  the app.
- The AI never writes data on its own; meal estimates are saved for review and become meals only after the user
  confirms them.
- On failure the API answers 503 `ai_unavailable` (504 `timeout` for meal estimates).

---

## 9. Security

- Passwords hashed with werkzeug (`generate_password_hash`); access token = JWT HS256 signed with `JWT_SECRET`.
- Login accepts the username or the email: text with `@` is looked up as an email first, otherwise as a username.
  Usernames cannot contain `@`, so the two cannot collide.
- Refresh token: random, only its SHA-256 hash stored, `HttpOnly` cookie limited to `/api/v1/auth`, rotated on
  every refresh (a token replaced in the last 30 s is still accepted, so parallel tabs do not sign each other out),
  revoked on logout.
- Every query filters by the signed-in user; member endpoints check that the caller sees the member.
- All SQL uses bound parameters.
- CORS allows only `FRONTEND_ORIGIN`.
- Not implemented: login rate limit, HTTPS (use a proxy for real data), account export or deletion.
