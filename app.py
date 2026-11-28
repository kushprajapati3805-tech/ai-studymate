"""
AI StudyMate – Intelligent Student Study & Revision Assistant
=============================================================

A simple Flask + SQLite + Bootstrap 5 mini-project.

Run:
    python app.py
Then open http://127.0.0.1:5000

Structure of this file:
    1. App configuration and helpers
    2. Authentication (register / login / logout)
    3. Pages (dashboard, notes, quiz, ask AI, exam mode, planner, progress)
    4. JSON API endpoints used by static/js/script.js
    5. Study planner actions (add / edit / toggle / delete)
    6. Error handlers and start-up

The AI calls live in ai_service.py; the database schema lives in database.py.
"""

import json
import logging
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from dotenv import load_dotenv
from flask import (Flask, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import ai_service
from database import close_db, get_db, init_db

# Read SECRET_KEY, FREEBUFF_* and other values from .env
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

# --------------------------------------------------------------------------
# 1. App configuration
# --------------------------------------------------------------------------
app = Flask(__name__)
app.config.update(
    # In production set a long random SECRET_KEY in .env. The fallback keeps
    # local development working if .env is missing.
    SECRET_KEY=os.getenv("SECRET_KEY", "ai-studymate-local-dev-secret"),
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=1 * 1024 * 1024,  # reject uploads/requests over 1 MB
)

# Create database.db and tables the first time the app starts.
init_db()

# Close the SQLite connection when each request finishes.
app.teardown_appcontext(close_db)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
DATE_FORMAT = "%Y-%m-%d"
PRIORITIES = ("Low", "Medium", "High")
LEVELS = ("Beginner", "Intermediate", "Advanced")


def clean_text(value, max_length=200):
    """Trim, collapse whitespace and limit the length of user input."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:max_length]


def parse_iso_date(value):
    """Return a date object from 'YYYY-MM-DD', or None if invalid."""
    try:
        return datetime.strptime(str(value), DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None


def login_required(view):
    """Protect HTML pages: send guests to the login page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def api_login_required(view):
    """Protect JSON endpoints: return 401 instead of redirecting."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            return jsonify(ok=False, error="Your session expired. Please log in again."), 401
        return view(*args, **kwargs)
    return wrapped


def api_error(message, status=400):
    """Small helper for consistent JSON errors."""
    return jsonify(ok=False, error=message), status


@app.before_request
def load_logged_in_user():
    """Load the student from the session into g.user for every request."""
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        row = get_db().execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

        if row is None:
            session.clear()          # account was deleted -> log out safely
        else:
            g.user = dict(row)


@app.context_processor
def inject_globals():
    """Values every template can use without passing them explicitly."""
    return {
        "user": g.get("user"),
        "today": datetime.now().strftime("%d %b %Y"),
        "today_iso": date.today().isoformat(),
        "ai_ready": ai_service.is_ai_enabled(),
    }


# --------------------------------------------------------------------------
# 2. Authentication
# --------------------------------------------------------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.get("user"):
        return redirect(url_for("dashboard"))

    form = {"name": "", "email": ""}

    if request.method == "POST":
        name = clean_text(request.form.get("name"), 60)
        email = clean_text(request.form.get("email"), 120).lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        form.update(name=name, email=email)

        error = None
        if len(name) < 2:
            error = "Please enter your full name (at least 2 characters)."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(password) < 6:
            error = "Password must be at least 6 characters long."
        elif password != confirm:
            error = "Passwords do not match."

        if error:
            flash(error, "danger")
        else:
            db = get_db()
            try:
                db.execute(
                    "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                    (name, email, generate_password_hash(password)),
                )
                db.commit()
                flash("Account created successfully. Please log in.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("An account with this email already exists.", "danger")

    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user"):
        return redirect(url_for("dashboard"))

    email_value = ""

    if request.method == "POST":
        email = clean_text(request.form.get("email"), 120).lower()
        password = request.form.get("password") or ""
        email_value = email

        user = get_db().execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            # One generic message so we do not reveal whether the email exists.
            flash("Incorrect email or password. Please try again.", "danger")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = bool(request.form.get("remember"))
            flash(f"Welcome back, {user['name'].split()[0]}!", "success")
            return redirect(url_for("dashboard"))

    return render_template("login.html", email=email_value)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# --------------------------------------------------------------------------
# 3. Shared statistics + pages
# --------------------------------------------------------------------------
def collect_stats(user_id):
    """Gather all numbers used by the dashboard and progress pages."""
    db = get_db()
    today = date.today().isoformat()

    notes_count = db.execute(
        "SELECT COUNT(*) AS c FROM notes WHERE user_id = ?", (user_id,)
    ).fetchone()["c"]

    quiz_count = db.execute(
        "SELECT COUNT(*) AS c FROM quiz_results WHERE user_id = ?", (user_id,)
    ).fetchone()["c"]

    scores = db.execute(
        "SELECT COALESCE(AVG(percentage), 0) AS avg_score, "
        "       COALESCE(MAX(percentage), 0) AS best_score "
        "FROM quiz_results WHERE user_id = ?",
        (user_id,),
    ).fetchone()

    task_row = db.execute(
        "SELECT COUNT(*) AS total, "
        "       COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS done "
        "FROM study_tasks WHERE user_id = ?",
        (user_id,),
    ).fetchone()

    total_tasks = task_row["total"] or 0
    tasks_done = task_row["done"] or 0

    today_tasks = db.execute(
        "SELECT * FROM study_tasks WHERE user_id = ? AND task_date = ? "
        "ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, "
        "         CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END",
        (user_id, today),
    ).fetchall()

    recent_notes = db.execute(
        "SELECT * FROM notes WHERE user_id = ? ORDER BY id DESC LIMIT 3", (user_id,)
    ).fetchall()

    recent_results = db.execute(
        "SELECT r.*, q.subject, q.topic FROM quiz_results r "
        "JOIN quizzes q ON q.id = r.quiz_id "
        "WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 3",
        (user_id,),
    ).fetchall()

    return {
        "notes_count": notes_count,
        "quiz_count": quiz_count,
        "avg_score": round(scores["avg_score"] or 0),
        "best_score": round(scores["best_score"] or 0),
        "tasks_total": total_tasks,
        "tasks_done": tasks_done,
        "pending_count": total_tasks - tasks_done,
        "progress": round(tasks_done / total_tasks * 100) if total_tasks else 0,
        "today_tasks": today_tasks,
        "recent_notes": recent_notes,
        "recent_results": recent_results,
    }


@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", stats=collect_stats(g.user["id"]))


@app.route("/notes")
@login_required
def notes_page():
    saved_notes = get_db().execute(
        "SELECT * FROM notes WHERE user_id = ? ORDER BY id DESC", (g.user["id"],)
    ).fetchall()
    return render_template("notes.html", saved_notes=saved_notes)


@app.route("/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(note_id):
    db = get_db()
    cursor = db.execute(
        "DELETE FROM notes WHERE id = ? AND user_id = ?", (note_id, g.user["id"])
    )
    db.commit()

    if cursor.rowcount:
        flash("Note deleted.", "success")
    else:
        flash("Note not found.", "warning")
    return redirect(url_for("notes_page"))


@app.route("/quiz")
@login_required
def quiz_page():
    history = get_db().execute(
        "SELECT r.*, q.subject, q.topic, q.difficulty FROM quiz_results r "
        "JOIN quizzes q ON q.id = r.quiz_id "
        "WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 10",
        (g.user["id"],),
    ).fetchall()
    return render_template("quiz.html", quiz_history=history)


@app.route("/ask-ai")
@login_required
def ask_ai_page():
    return render_template("ask_ai.html")


@app.route("/exam-mode")
@login_required
def exam_mode_page():
    return render_template("exam_mode.html")


@app.route("/planner")
@login_required
def planner_page():
    db = get_db()
    today = date.today().isoformat()

    tasks = db.execute(
        "SELECT * FROM study_tasks WHERE user_id = ? "
        "ORDER BY task_date ASC, "
        "         CASE priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END",
        (g.user["id"],),
    ).fetchall()

    today_tasks = [task for task in tasks if task["task_date"] == today]
    pending_tasks = [task for task in tasks if task["status"] == "pending" and task["task_date"] != today]
    completed_tasks = [task for task in tasks if task["status"] == "completed"]

    total = len(tasks)
    done = len(completed_tasks)

    return render_template(
        "planner.html",
        today_tasks=today_tasks,
        pending_tasks=pending_tasks,
        completed_tasks=completed_tasks,
        total_tasks=total,
        progress=round(done / total * 100) if total else 0,
    )


@app.route("/progress")
@login_required
def progress_page():
    db = get_db()
    user_id = g.user["id"]
    stats = collect_stats(user_id)

    results = db.execute(
        "SELECT r.*, q.subject, q.topic, q.difficulty FROM quiz_results r "
        "JOIN quizzes q ON q.id = r.quiz_id "
        "WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 20",
        (user_id,),
    ).fetchall()

    # Last 8 attempts (oldest first) for the score chart.
    recent = db.execute(
        "SELECT r.percentage, r.created_at, q.topic FROM quiz_results r "
        "JOIN quizzes q ON q.id = r.quiz_id "
        "WHERE r.user_id = ? ORDER BY r.id DESC LIMIT 8",
        (user_id,),
    ).fetchall()
    recent = list(reversed(recent))

    chart_data = {
        "labels": [row["topic"][:16] for row in recent],
        "scores": [round(row["percentage"], 1) for row in recent],
        "tasks": {
            "done": stats["tasks_done"],
            "pending": stats["pending_count"],
        },
    }

    return render_template(
        "progress.html", stats=stats, results=results, chart_data=chart_data
    )


# --------------------------------------------------------------------------
# 4. JSON API endpoints
# --------------------------------------------------------------------------
@app.route("/api/notes/generate", methods=["POST"])
@api_login_required
def api_generate_notes():
    payload = request.get_json(silent=True) or {}
    subject = clean_text(payload.get("subject"), 80)
    topic = clean_text(payload.get("topic"), 120)
    difficulty = clean_text(payload.get("difficulty"), 20).title()

    if difficulty not in ai_service.DIFFICULTIES:
        difficulty = "Medium"
    if not subject or not topic:
        return api_error("Subject and topic are required.")

    note, source = ai_service.generate_notes(subject, topic, difficulty)
    return jsonify(
        ok=True,
        note=note,
        source=source,
        warning=ai_service.source_warning(source),
    )


@app.route("/api/notes/save", methods=["POST"])
@api_login_required
def api_save_notes():
    payload = request.get_json(silent=True) or {}
    subject = clean_text(payload.get("subject"), 80)
    topic = clean_text(payload.get("topic"), 120)
    difficulty = clean_text(payload.get("difficulty"), 20).title()
    content = payload.get("content")

    if difficulty not in ai_service.DIFFICULTIES:
        difficulty = "Medium"
    if not subject or not topic:
        return api_error("Subject and topic are required.")
    if not isinstance(content, str) or not content.strip():
        return api_error("The note content is empty. Generate notes first.")

    db = get_db()
    cursor = db.execute(
        "INSERT INTO notes (user_id, subject, topic, difficulty, content) "
        "VALUES (?, ?, ?, ?, ?)",
        (g.user["id"], subject, topic, difficulty, content.strip()[:20000]),
    )
    db.commit()

    return jsonify(ok=True, note_id=cursor.lastrowid, message="Notes saved.")


@app.route("/api/quiz/generate", methods=["POST"])
@api_login_required
def api_generate_quiz():
    payload = request.get_json(silent=True) or {}
    subject = clean_text(payload.get("subject"), 80)
    topic = clean_text(payload.get("topic"), 120)
    difficulty = clean_text(payload.get("difficulty"), 20).title()

    if difficulty not in ai_service.DIFFICULTIES:
        difficulty = "Medium"
    if not subject or not topic:
        return api_error("Subject and topic are required.")

    try:
        count = int(payload.get("num_questions", 5))
    except (TypeError, ValueError):
        count = 5
    count = max(3, min(count, 15))

    questions, source = ai_service.generate_quiz(subject, topic, count, difficulty)

    # Store the full quiz (including answers) so grading happens on the server.
    db = get_db()
    cursor = db.execute(
        "INSERT INTO quizzes (user_id, subject, topic, difficulty, questions_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (g.user["id"], subject, topic, difficulty, json.dumps(questions)),
    )
    db.commit()

    # Send questions to the browser WITHOUT the correct answers.
    public_questions = [
        {
            "question": question["question"],
            "options": [{"key": key, "text": question["options"][key]} for key in "ABCD"],
        }
        for question in questions
    ]

    return jsonify(
        ok=True,
        source=source,
        warning=ai_service.source_warning(source),
        quiz={
            "id": cursor.lastrowid,
            "subject": subject,
            "topic": topic,
            "difficulty": difficulty,
            "questions": public_questions,
        },
    )


@app.route("/api/quiz/submit", methods=["POST"])
@api_login_required
def api_submit_quiz():
    payload = request.get_json(silent=True) or {}
    try:
        quiz_id = int(payload.get("quiz_id"))
    except (TypeError, ValueError):
        return api_error("Invalid quiz. Please generate a new quiz.")

    answers = payload.get("answers") or {}
    if not isinstance(answers, dict):
        answers = {}

    db = get_db()
    quiz = db.execute(
        "SELECT * FROM quizzes WHERE id = ? AND user_id = ?",
        (quiz_id, g.user["id"]),
    ).fetchone()

    if quiz is None:
        return api_error("Quiz not found. Please generate a new quiz.", 404)

    try:
        questions = json.loads(quiz["questions_json"])
    except (TypeError, ValueError):
        return api_error("This quiz could not be loaded. Please generate a new one.")

    correct = 0
    review = []

    for index, question in enumerate(questions):
        chosen = str(answers.get(str(index)) or "").strip().upper()[:1]
        if chosen not in ("A", "B", "C", "D"):
            chosen = ""

        is_correct = chosen == question["correct_answer"]
        if is_correct:
            correct += 1

        review.append({
            "question": question["question"],
            "options": [{"key": key, "text": question["options"][key]} for key in "ABCD"],
            "correct_answer": question["correct_answer"],
            "chosen": chosen,
            "is_correct": is_correct,
            "explanation": question.get("explanation", ""),
        })

    total = len(questions)
    wrong = total - correct
    percentage = round(correct / total * 100, 1) if total else 0

    db.execute(
        "INSERT INTO quiz_results (quiz_id, user_id, total, correct, wrong, percentage) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (quiz_id, g.user["id"], total, correct, wrong, percentage),
    )
    db.commit()

    return jsonify(ok=True, result={
        "quiz_id": quiz_id,
        "total": total,
        "correct": correct,
        "wrong": wrong,
        "percentage": percentage,
        "review": review,
    })


@app.route("/api/ask", methods=["POST"])
@api_login_required
def api_ask_ai():
    payload = request.get_json(silent=True) or {}
    raw_question = payload.get("question")
    question = raw_question.strip() if isinstance(raw_question, str) else ""

    if len(question) < 2:
        return api_error("Please type a question first.")
    if len(question) > 2000:
        return api_error("That question is too long. Please keep it under 2000 characters.")

    answer, source = ai_service.answer_question(question)
    return jsonify(
        ok=True,
        answer=answer,
        source=source,
        warning=ai_service.source_warning(source),
    )


@app.route("/api/exam-plan", methods=["POST"])
@api_login_required
def api_exam_plan():
    payload = request.get_json(silent=True) or {}
    subject = clean_text(payload.get("subject"), 80)
    topics = clean_text(payload.get("topics"), 600)
    exam_date = parse_iso_date(payload.get("exam_date"))
    level = clean_text(payload.get("preparation_level"), 20).title()

    if level not in LEVELS:
        level = "Intermediate"

    try:
        hours = float(payload.get("hours_per_day", 3))
    except (TypeError, ValueError):
        hours = 3.0
    hours = max(1.0, min(hours, 12.0))

    if not subject or not topics:
        return api_error("Subject and at least one topic are required.")
    if exam_date is None:
        return api_error("Please choose a valid exam date.")
    if exam_date < date.today():
        return api_error("The exam date cannot be in the past.")

    days_left = (exam_date - date.today()).days
    topic_list = [clean_text(item, 100) for item in topics.split(",")]
    topic_list = [item for item in topic_list if item][:12]

    plan, source = ai_service.generate_exam_plan(
        subject, ", ".join(topic_list), exam_date.isoformat(), days_left, hours, level
    )

    # Always attach our own countdown so the UI is consistent.
    plan["exam_summary"] = {
        "exam_date": exam_date.isoformat(),
        "days_left": days_left,
        "total_topics": len(topic_list),
    }

    return jsonify(
        ok=True,
        plan=plan,
        source=source,
        warning=ai_service.source_warning(source),
    )


# --------------------------------------------------------------------------
# 5. Study planner actions
# --------------------------------------------------------------------------
def read_task_form():
    """Validate the planner form. Returns (values, error_message)."""
    subject = clean_text(request.form.get("subject"), 80)
    topic = clean_text(request.form.get("topic"), 120)
    task_date = parse_iso_date(request.form.get("task_date"))
    priority = clean_text(request.form.get("priority"), 20).title()

    try:
        duration = int(request.form.get("duration", 45))
    except (TypeError, ValueError):
        duration = 0

    if not subject or not topic:
        return None, "Subject and topic are required."
    if task_date is None:
        return None, "Please choose a valid date."
    if not 5 <= duration <= 480:
        return None, "Duration must be between 5 and 480 minutes."
    if priority not in PRIORITIES:
        priority = "Medium"

    return {
        "subject": subject,
        "topic": topic,
        "task_date": task_date.isoformat(),
        "duration": duration,
        "priority": priority,
    }, None


@app.route("/planner/add", methods=["POST"])
@login_required
def add_task():
    values, error = read_task_form()
    if error:
        flash(error, "danger")
        return redirect(url_for("planner_page"))

    db = get_db()
    db.execute(
        "INSERT INTO study_tasks (user_id, subject, topic, task_date, duration, priority) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (g.user["id"], values["subject"], values["topic"], values["task_date"],
         values["duration"], values["priority"]),
    )
    db.commit()
    flash("Study task added.", "success")
    return redirect(url_for("planner_page"))


@app.route("/planner/<int:task_id>/edit", methods=["POST"])
@login_required
def edit_task(task_id):
    values, error = read_task_form()
    if error:
        flash(error, "danger")
        return redirect(url_for("planner_page"))

    db = get_db()
    cursor = db.execute(
        "UPDATE study_tasks SET subject = ?, topic = ?, task_date = ?, "
        "duration = ?, priority = ? WHERE id = ? AND user_id = ?",
        (values["subject"], values["topic"], values["task_date"], values["duration"],
         values["priority"], task_id, g.user["id"]),
    )
    db.commit()

    if cursor.rowcount:
        flash("Task updated.", "success")
    else:
        flash("Task not found.", "warning")
    return redirect(url_for("planner_page"))


@app.route("/planner/<int:task_id>/toggle", methods=["POST"])
@login_required
def toggle_task(task_id):
    db = get_db()
    task = db.execute(
        "SELECT status FROM study_tasks WHERE id = ? AND user_id = ?",
        (task_id, g.user["id"]),
    ).fetchone()

    if task is None:
        flash("Task not found.", "warning")
        return redirect(url_for("planner_page"))

    new_status = "pending" if task["status"] == "completed" else "completed"
    db.execute(
        "UPDATE study_tasks SET status = ? WHERE id = ? AND user_id = ?",
        (new_status, task_id, g.user["id"]),
    )
    db.commit()

    flash("Task marked as completed." if new_status == "completed" else "Task moved back to pending.",
          "success")
    return redirect(url_for("planner_page"))


@app.route("/planner/<int:task_id>/delete", methods=["POST"])
@login_required
def delete_task(task_id):
    db = get_db()
    cursor = db.execute(
        "DELETE FROM study_tasks WHERE id = ? AND user_id = ?", (task_id, g.user["id"])
    )
    db.commit()

    flash("Task deleted." if cursor.rowcount else "Task not found.",
          "success" if cursor.rowcount else "warning")
    return redirect(url_for("planner_page"))


# --------------------------------------------------------------------------
# 6. Error handlers + start-up
# --------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(error):
    return render_template(
        "error.html", code=404, title="Page not found",
        message="The page you are looking for does not exist or was moved."
    ), 404


@app.errorhandler(413)
def request_too_large(error):
    return render_template(
        "error.html", code=413, title="Request too large",
        message="That request was too large. Please send less data."
    ), 413


@app.errorhandler(500)
def internal_error(error):
    app.logger.exception("Unhandled server error: %s", error)
    return render_template(
        "error.html", code=500, title="Server error",
        message="Something went wrong on the server. Please try again."
    ), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "1").strip() == "1"

    if ai_service.is_ai_enabled():
        print(f"[AI] Freebuff AI enabled (model: {ai_service.MODEL})")
    else:
        print("[AI] No API key found - running in offline demo mode.")

    # 127.0.0.1 locally; set HOST=0.0.0.0 when a host runs `python app.py`.
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=port, debug=debug)
