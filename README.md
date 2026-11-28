# AI StudyMate – Intelligent Student Study & Revision Assistant

A complete **college B.Tech mini-project**: a student-friendly web application that uses
Freebuff AI to generate study notes, quizzes, doubt answers and exam revision plans, and
keeps everything organised with a study planner and a progress dashboard.

Built with **HTML5, CSS3, JavaScript, Bootstrap 5, Python Flask and SQLite** — deliberately
simple enough to explain in a viva, but fully functional.

---

## 1. Features

| # | Module | What it does |
|---|--------|--------------|
| 1 | **Student Login** | Register, login, logout, hashed passwords, Flask sessions |
| 2 | **Dashboard** | Total notes, quizzes, average score, completed tasks, study progress, quick actions |
| 3 | **AI Notes Generator** | Subject + topic + difficulty → introduction, easy explanation, concepts, examples, important points, revision summary. Copy / Save / Clear |
| 4 | **AI Quiz Generator** | 5–15 MCQs with four options, instant grading, correct answers, explanations, results saved in SQLite |
| 5 | **AI Doubt Solver** | Chat interface, suggested questions, clear chat, educational-only answers |
| 6 | **Exam Mode** | Exam date + topics + daily hours + level → priority topics, revision schedule, quick revision points, practice questions |
| 7 | **Study Planner** | Add, edit, delete, complete tasks; today's / pending / completed lists; overall progress |
| 8 | **Progress Page** | Quiz score chart, task completion doughnut, notes count, score history, study bars |

**Extra safeguards**

* All AI configuration lives in `.env` — no keys in source code.
* Generated quizzes are graded **on the server**, so answers are never sent to the browser.
* All database access uses parameterised queries (no SQL injection).
* Input validation on every form and JSON endpoint.
* Friendly error pages (404 / 413 / 500) and clear messages for AI failures.
* **Offline demo mode**: without an API key the app still works using clearly-labelled demo content, so a demonstration never fails because of Wi-Fi.

---

## 2. Technology stack

| Layer | Technology |
|-------|-----------|
| Frontend | HTML5, CSS3, JavaScript (ES6), Bootstrap 5.3, Bootstrap Icons, Chart.js |
| Backend | Python 3.11, Flask 3 |
| Database | SQLite 3 (file: `database.db`) |
| AI | Freebuff API — OpenAI-compatible `/chat/completions` endpoint |
| Config | `python-dotenv` + `.env` |

---

## 3. Project structure

```
AI-StudyMate/
├── app.py               # Flask routes, validation, API endpoints
├── database.py          # SQLite schema + connection helpers
├── ai_service.py        # Freebuff AI prompts, calls, parsing, demo fallback
├── requirements.txt
├── .env                 # your private configuration (not committed)
├── .env.example         # template for .env
├── database.db          # created automatically on first run
├── README.md
│
├── templates/
│   ├── base.html        # sidebar + navbar + flash messages
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── notes.html
│   ├── quiz.html
│   ├── ask_ai.html
│   ├── exam_mode.html
│   ├── planner.html
│   ├── progress.html
│   ├── error.html
│   └── _task_row.html   # reusable planner row
│
└── static/
    ├── css/style.css    # complete custom theme
    └── js/script.js     # notes, quiz, chat, exam plan, charts
```

---

## 4. How to install dependencies

Open a terminal **inside the project folder**.

### Windows (PowerShell / Git Bash)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

You should now have Flask, python-dotenv and requests installed inside `.venv`.

---

## 5. How to configure Freebuff AI

1. Create and fund an API key at **https://freebuff.com/account/api**
   (Desktop app: *Account → Developer API*).
2. Open `.env` and set:

   ```env
   FREEBUFF_API_KEY=your_key_here
   FREEBUFF_API_BASE=https://freebuff.com/api/v1/paid
   FREEBUFF_MODEL=deepseek/deepseek-v4-flash
   ```

3. Restart the app. The sidebar badge changes from **Offline demo mode** to **AI connected**.
4. If your account uses a different model name, change `FREEBUFF_MODEL` only.
   The model list is shown on the API page of your Freebuff account.

> **Never** hardcode the key in `app.py` or `script.js`, and never commit `.env`.
> `.gitignore` already excludes it.

**Offline demo mode:** leave `FREEBUFF_API_KEY` empty (or set `AI_DEMO_MODE=1`) and the
application still generates labelled demo notes/quizzes/plans. This is useful for a viva
without internet, but real AI answers require a key.

---

## 6. How to run the Flask application

```bash
python app.py
```

Then open the URL printed in the terminal — **http://127.0.0.1:5001** with this project's `.env` (`PORT=5001`, because port 5000 is often already in use).

1. Click **Create an account** and register (name, email, password ≥ 6 characters).
2. Log in and use the sidebar to explore the modules.
3. Press `Ctrl + C` in the terminal to stop the server.

Environment switches in `.env`:

| Variable | Meaning |
|----------|---------|
| `PORT` | Port for the dev server (`5001` in this copy; change it if busy) |
| `FLASK_DEBUG` | `1` = auto-reload + debug page, `0` = production-like |
| `SECRET_KEY` | Signs the session cookie. Changing it logs everyone out |
| `AI_TIMEOUT` | Seconds to wait for the AI response |

---

## 7. Database setup instructions

No manual SQL is required. `app.py` calls `init_db()` on start-up, which creates
`database.db` and all tables with `CREATE TABLE IF NOT EXISTS`.

To create/reset the database manually:

```bash
# create tables if missing
python database.py
```

To start completely fresh:

```bash
# stop the Flask server first
rm database.db        # Windows: del database.db
python app.py         # recreates the empty database
```

### Tables and relationships

```
users (id, name, email UNIQUE, password_hash, created_at)
  │
  ├──1:N── notes (id, user_id → users.id, subject, topic, difficulty, content, created_at)
  │
  ├──1:N── quizzes (id, user_id → users.id, subject, topic, difficulty,
  │                 questions_json, created_at)
  │            │
  │            └──1:N── quiz_results (id, quiz_id → quizzes.id, user_id → users.id,
  │                                   total, correct, wrong, percentage, created_at)
  │
  └──1:N── study_tasks (id, user_id → users.id, subject, topic, task_date,
                        duration, priority, status, created_at)
```

* `PRAGMA foreign_keys = ON` is enabled on every connection.
* `ON DELETE CASCADE` removes a student's notes/quizzes/tasks when the user is deleted.
* A quiz is stored once in `quizzes`; every attempt creates a row in `quiz_results`, so
  multiple attempts on the same quiz are possible.

---

## 8. Project architecture (short explanation)

The project uses a simple **three-layer architecture**:

```
Browser (Bootstrap UI + script.js)
        │  HTML pages + fetch() JSON
        ▼
Flask application (app.py)
  ├── routes / validation / sessions
  ├── ai_service.py  → Freebuff API
  └── database.py    → SQLite
        │
        ▼
database.db (users, notes, quizzes, quiz_results, study_tasks)
```

**Example flow — generating notes**

1. The student submits the notes form.
2. `script.js` sends `POST /api/notes/generate` as JSON.
3. Flask validates the input and calls `ai_service.generate_notes()`.
4. `ai_service` sends a prompt to `{FREEBUFF_API_BASE}/chat/completions` with the API key
   from `.env`, asks for JSON, extracts it and validates every field.
5. Flask returns JSON; JavaScript renders it into Bootstrap cards.
6. *Save Notes* sends the formatted text to `/api/notes/save`, which inserts a row in the
   `notes` table for the logged-in user.

**Example flow — quiz grading**

1. `POST /api/quiz/generate` stores the complete quiz (with answers) in `quizzes` and
   returns only the questions and options.
2. The student answers in the browser; `POST /api/quiz/submit` sends `quiz_id + answers`.
3. Flask reloads the quiz from SQLite, compares answers **server-side**, saves the score in
   `quiz_results` and returns a full review with explanations.

**Security notes**

* Passwords: `werkzeug.security.generate_password_hash` / `check_password_hash` (salted).
* Sessions: signed Flask cookie stores only `user_id`; every query filters by `user_id`.
* SQL: `?` placeholders everywhere.
* XSS: AI/user text is escaped before insertion (`escapeHtml` in `script.js`).
* API keys: server-side only, read from `.env`, never sent to the browser.

---

## 9. API endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/` | Dashboard |
| GET/POST | `/register`, `/login` | Authentication |
| GET | `/logout` | Clear session |
| GET | `/notes` | Notes page + saved notes |
| POST | `/api/notes/generate` | Generate notes (JSON) |
| POST | `/api/notes/save` | Save notes (JSON) |
| POST | `/notes/<id>/delete` | Delete saved notes |
| GET | `/quiz` | Quiz page + history |
| POST | `/api/quiz/generate` | Generate a quiz |
| POST | `/api/quiz/submit` | Grade + save result |
| GET | `/ask-ai` | Chat page |
| POST | `/api/ask` | Answer an academic doubt |
| GET | `/exam-mode` | Exam mode page |
| POST | `/api/exam-plan` | Generate exam plan |
| GET | `/planner` | Planner page |
| POST | `/planner/add` | Add task |
| POST | `/planner/<id>/edit` | Edit task |
| POST | `/planner/<id>/toggle` | Complete / reopen task |
| POST | `/planner/<id>/delete` | Delete task |
| GET | `/progress` | Progress charts |

---

## 10. Common errors and solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `ModuleNotFoundError: No module named 'flask'` | Dependencies not installed / wrong interpreter | Activate `.venv` and run `pip install -r requirements.txt` |
| `'flask' is not recognized` | Flask CLI not on PATH | Use `python app.py` instead of the `flask` command |
| `Address already in use` / port 5000 busy | Another server is running | Set `PORT=5001` in `.env`, or stop the other process |
| `sqlite3.OperationalError: no such table` | Database file missing/old | Run `python database.py`, or delete `database.db` and restart |
| `database is locked` | Two processes writing at once | Stop extra Flask instances; SQLite allows one writer |
| `sqlite3.IntegrityError: UNIQUE constraint failed` | Email already registered | Log in, or use another email |
| AI answers always say "Demo mode" | No key, or `AI_DEMO_MODE=1` | Set `FREEBUFF_API_KEY` in `.env`, set `AI_DEMO_MODE=0`, restart |
| `The AI API key was rejected` (401/403) | Wrong/expired key | Generate a new key at freebuff.com/account/api |
| `The selected AI model was not found` (404) | `FREEBUFF_MODEL` invalid for the account | Copy an exact model name from your API page |
| `Could not connect to the AI service` | Internet/firewall/proxy issue | Check connection; demo mode still lets you run the app |
| `TemplateNotFound` | App started from the wrong folder | `cd` into the project folder before `python app.py` |
| Styling/icons missing | CDN blocked offline | Connect to the internet, or download Bootstrap locally |
| Logged out after every restart | `SECRET_KEY` changes | Keep a fixed `SECRET_KEY` in `.env` |
| `413 Request too large` | Payload over 1 MB | Keep generated content/questions smaller |
| Chart not showing | Chart.js CDN blocked | Check browser console/network; charts need the CDN |

**Debug tips:** the Flask terminal prints AI errors with status codes. Open the browser
console (F12) for JavaScript/network errors. Delete `database.db` for a clean demo.

---

## 11. Viva questions and answers

**1. What is AI StudyMate?**
A Flask-based web application that helps college students study: it generates AI notes,
quizzes, doubt answers and exam plans, and tracks tasks and quiz progress in SQLite.

**2. Why did you choose Flask?**
Flask is a lightweight Python micro-framework. It needs very little boilerplate, has clear
routing and Jinja templates, and is easy to explain and extend — ideal for a mini-project.

**3. Why SQLite instead of MySQL?**
SQLite is serverless and stores everything in one file (`database.db`). There is nothing to
install or configure, which makes the project portable and easy to demonstrate, while still
supporting SQL, relationships and transactions.

**4. Explain the architecture.**
Three layers: the Bootstrap/JavaScript frontend, the Flask backend (`app.py`) containing
routes and validation, and the data layer (`database.py`) plus the AI service
(`ai_service.py`) which talks to Freebuff. The browser only exchanges HTML and JSON with Flask.

**5. How does login work?**
Registration stores the name, email and a **salted password hash** (never the password).
Login fetches the user by email, verifies the hash with `check_password_hash`, and stores
only the user id in the signed Flask session cookie. `@login_required` checks `g.user` on
every protected route.

**6. What is a session and how does logout work?**
A session keeps the user logged in between requests. Flask signs a cookie containing the
session data using `SECRET_KEY`. Logout calls `session.clear()`, so the cookie no longer
identifies a user.

**7. Why hash passwords?**
If the database is leaked, hashes cannot be reversed easily. Werkzeug adds a random salt per
password, so identical passwords produce different hashes.

**8. How is AI integrated?**
`ai_service.py` sends an HTTP POST to Freebuff's OpenAI-compatible `/chat/completions`
endpoint with a `Bearer` API key from `.env`, the model name and a prompt. The response text
is parsed as JSON, validated and returned to Flask.

**9. Why keep AI code in a separate file?**
Separation of concerns: keys and prompts are not mixed with routing, a different provider or
model can be swapped in one place, and the main app stays readable for a beginner.

**10. How do you stop the AI from returning bad data?**
The prompt fixes the exact JSON shape, and `_normalise_notes/_normalise_quiz/_normalise_exam_plan`
check types, required keys, valid answer letters and question counts. Invalid output raises
`AIError` and the app falls back to labelled demo content.

**11. How is the quiz graded?**
The full quiz including correct answers is stored in the `quizzes` table. The browser
receives only questions and options. On submit, Flask reloads the quiz and compares answers
on the server, then saves total/correct/wrong/percentage in `quiz_results`.

**12. Why not send correct answers to the browser?**
A student could inspect the JavaScript/network data and see the answers. Server-side grading
keeps the answers private and the score trustworthy.

**13. What is a foreign key? Give an example from your project.**
A foreign key links a row to a row in another table. Example: `notes.user_id` references
`users.id`, so notes always belong to a real student. `ON DELETE CASCADE` deletes their notes
if the user is removed, preventing orphan rows.

**14. How do you prevent SQL injection?**
Every query uses `?` placeholders with a parameter tuple, so user input is treated as data,
never as SQL code. Example:
`db.execute("SELECT * FROM notes WHERE user_id = ?", (user_id,))`.

**15. What input validation is implemented?**
Name length, email format (`regex`), password length and confirmation, subject/topic limits,
difficulty whitelists, question count 3–15, duration 5–480 minutes, priority/level whitelists,
valid ISO dates, future-only exam dates and a 2000-character chat limit.

**16. What is demo mode?**
When no API key is configured (or the AI request fails), `ai_service.py` returns built-in
study content and the UI labels it "Demo mode". This keeps every feature testable offline
without pretending it came from the AI.

**17. How is overall study progress calculated?**
`progress = completed tasks / total tasks × 100`. Average quiz score is
`AVG(percentage)` over `quiz_results`; best score is `MAX(percentage)`. All statistics are
computed per user.

**18. How does the progress chart get its data?**
The `/progress` route queries the last eight quiz attempts, passes labels/scores to Jinja as
JSON inside a `<script type="application/json">` tag, and `script.js` renders a Chart.js bar
chart (plus a doughnut for task completion).

**19. What happens if the AI is slow or offline?**
`requests` uses a timeout (`AI_TIMEOUT`). Timeouts/connection errors are caught in
`ai_service`, logged on the server, and the endpoint returns validated demo content with a
`warning` message; the UI shows a toast and the page still works.

**20. How would you deploy this project?**
For a demo: run `python app.py`. For production: use a WSGI server such as Gunicorn behind
Nginx, set `FLASK_DEBUG=0`, use a strong `SECRET_KEY`, enable HTTPS, add CSRF protection and
regular database backups.

**21. What are the limitations and future scope?**
Current limitations: no email verification/password reset, no CSRF tokens, no streaming AI
responses, SQLite suits single-server use, and demo mode content is generic.
Future scope: PDF export of notes, timer-based mock exams, spaced-repetition reminders,
multi-language support, admin analytics, and PostgreSQL for multi-user deployment.

---

## 12. Limitations (honest notes)

* The app is a **learning project**, not a production service: there is no CSRF token,
  email verification, rate limiting or password reset.
* AI answers must still be checked by the student; the UI says so.
* Bootstrap, Bootstrap Icons, Google Fonts and Chart.js load from CDNs, so the first load
  needs internet (the AI itself works only with a key, by design).
* `database.db` and `.env` are git-ignored and must not be shared publicly.

---

## 13. Deploying online (free) – Render

Freebuff Sites can only run JavaScript/Cloudflare Workers, so a Flask app is hosted on a
Python-friendly platform. **Render** is used here because its free tier can reach the
Freebuff API (PythonAnywhere's free tier can only reach allowlisted sites, so AI calls
there fall back to demo mode).

The project already contains everything Render needs:

| File | Purpose |
| --- | --- |
| `wsgi.py` | Production entry point (`application` / `app`) |
| `requirements.txt` | Now includes `gunicorn`, the production WSGI server |
| `render.yaml` | Blueprint: build command, start command and env vars |

### Step 1 – Push the code to GitHub

In the project folder:

```powershell
git init
git add .
git commit -m "AI StudyMate – Flask mini project"
```

Create an empty repository on github.com (no README), then:

```powershell
git remote add origin https://github.com/<your-username>/ai-studymate.git
git branch -M main
git push -u origin main
```

`.gitignore` keeps `.env`, `.venv` and `database.db` out of the repo, so the API key is
never uploaded.

### Step 2 – Create the service on Render

1. Sign up at render.com with GitHub (no card needed for the free plan).
2. **New → Blueprint** → choose the repository → **Apply**. Render reads `render.yaml`
   and creates the web service automatically.
   (Manual alternative: **New → Web Service**, Build command `pip install -r requirements.txt`,
   Start command `gunicorn wsgi:app --bind 0.0.0.0:$PORT --timeout 120`.)
3. Open the service → **Environment** and paste the values that are not in the repo:

| Key | Value |
| --- | --- |
| `FREEBUFF_API_KEY` | your key from freebuff.com/account/api |
| `SECRET_KEY` | auto-generated by the blueprint (or any long random string) |
| `FREEBUFF_API_BASE` | `https://freebuff.com/api/v1/paid` |
| `FREEBUFF_MODEL` | `deepseek/deepseek-v4-flash` |
| `AI_DEMO_MODE` | `0` |
| `FLASK_DEBUG` | `0` |

4. **Manual Deploy → Deploy latest commit**. Wait for “Live” and open
   `https://<service-name>.onrender.com`.

### Step 3 – After deploy

* Register a new account on the live URL and check the sidebar shows **AI connected**.
* Run one notes generation to confirm the API key works from the server (the key is never
  sent to the browser).
* Every `git push` to `main` redeploys automatically.

### Free-tier caveats (important for the viva)

* The free instance **sleeps after 15 minutes** of inactivity; the next request takes about
  a minute to wake it.
* Render’s free filesystem is **ephemeral**: `database.db` is recreated on every restart or
  deploy, so accounts/notes do not survive. For a demo this is fine; for real use move to
  PostgreSQL (see future scope).
* Never set `FLASK_DEBUG=1` online – the debugger would be public.
* The live site is HTTPS, so cookies work normally, but the `SECRET_KEY` must be a real
  random value (otherwise every restart logs users out).

### Alternative – PythonAnywhere (free, but AI needs allowlisting)

1. Create a **Beginner** account, open a Bash console, `git clone` the repo.
2. `pip install --user -r requirements.txt`.
3. **Web → Add a new web app → Manual configuration → Python 3.11**.
4. Point the `Source code` and `Working directory` at the cloned folder, edit the generated
   WSGI file to:
   ```python
   import sys
   sys.path.insert(0, "/home/<username>/ai-studymate")
   from wsgi import application
   ```
5. Create `.env` in the project folder (or use the Web tab’s environment variables), then
   **Reload**.
6. Free accounts may only reach allowlisted domains, so the Freebuff call can fail and the
   app falls back to demo mode. Free web apps also must be renewed once a month.

