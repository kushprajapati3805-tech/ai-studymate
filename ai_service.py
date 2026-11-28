"""
ai_service.py – all Freebuff AI configuration and calls
=======================================================

Why a separate file?
  * The API key, base URL and model name are read from .env (never hardcoded).
  * app.py only asks for "notes" / "quiz" / "answer" and stays readable.
  * If you change AI provider, this is the only file you need to edit.

The Freebuff API is OpenAI-compatible, so a POST to
    {FREEBUFF_API_BASE}/chat/completions
with an "Authorization: Bearer <key>" header and a {"model", "messages"} body
is all that is required. We ask the model to reply with JSON, then validate
that JSON before using it.

Fallback: if no API key is configured (or the request fails), clearly labelled
"demo" content is returned so every page keeps working during a college demo.
Set AI_DEMO_MODE=1 in .env to force this mode.
"""

import json
import logging
import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()  # read FREEBUFF_* values from .env

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Configuration – change these values in .env, not in this file
# --------------------------------------------------------------------------
API_KEY = (os.getenv("FREEBUFF_API_KEY") or os.getenv("OPENAI_API_KEY") or "").strip()
API_BASE = (os.getenv("FREEBUFF_API_BASE") or "https://freebuff.com/api/v1/paid").strip().rstrip("/")
MODEL = (os.getenv("FREEBUFF_MODEL") or "deepseek/deepseek-v4-flash").strip()
TIMEOUT = int(os.getenv("AI_TIMEOUT", "60"))
DEMO_MODE = os.getenv("AI_DEMO_MODE", "0").strip().lower() in ("1", "true", "yes", "on")

DIFFICULTIES = ("Easy", "Medium", "Hard")


class AIError(Exception):
    """Raised when the AI service cannot produce a usable answer."""


def is_ai_enabled():
    """True when a key is present and demo mode has not been forced."""
    return bool(API_KEY) and not DEMO_MODE


def source_warning(source):
    """Message shown in the UI when demo content is used instead of real AI."""
    if source == "ai":
        return None
    if is_ai_enabled():
        return ("The AI service could not be reached, so built-in demo content is shown. "
                "Check your API key, model name and internet connection.")
    return ("Demo mode is active. Add FREEBUFF_API_KEY to .env and restart the app "
            "to get real AI-generated content.")


# --------------------------------------------------------------------------
# Low-level request helper
# --------------------------------------------------------------------------
def _chat(messages, temperature=0.4, max_tokens=2600):
    """Send a chat request to Freebuff and return the assistant text."""
    if not API_KEY:
        raise AIError("No API key configured.")

    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    try:
        response = requests.post(
            f"{API_BASE}/chat/completions",
            headers=headers,
            json=payload,
            timeout=TIMEOUT,
        )
    except requests.Timeout as exc:
        logger.warning("AI request timed out: %s", exc)
        raise AIError("The AI took too long to respond. Please try again.") from exc
    except requests.RequestException as exc:
        logger.warning("AI connection error: %s", exc)
        raise AIError("Could not connect to the AI service. Check your internet connection.") from exc

    if response.status_code != 200:
        # Keep the detail in the server log, but show a friendly message in the UI.
        logger.warning("AI HTTP %s: %s", response.status_code, response.text[:400])
        if response.status_code in (401, 403):
            raise AIError("The AI API key was rejected. Check FREEBUFF_API_KEY in .env.")
        if response.status_code == 404:
            raise AIError("The selected AI model was not found. Check FREEBUFF_MODEL in .env.")
        if response.status_code == 429:
            raise AIError("The AI usage limit was reached. Please wait and try again.")
        raise AIError(f"The AI service returned an error (HTTP {response.status_code}).")

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("Unexpected AI response body: %s", response.text[:400])
        raise AIError("The AI returned an unexpected response. Please try again.") from exc

    if not content or not str(content).strip():
        raise AIError("The AI returned an empty answer. Please try again.")
    return str(content).strip()


def _extract_json(text):
    """Parse JSON even if the model wrapped it in ``` fences or extra words."""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    starts = [i for i in (cleaned.find("{"), cleaned.find("[")) if i != -1]
    if starts:
        start = min(starts)
        end = max(cleaned.rfind("}"), cleaned.rfind("]"))
        if end > start:
            try:
                return json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError:
                pass

    raise AIError("The AI reply was not valid JSON. Please try again.")


# --------------------------------------------------------------------------
# Validation helpers – never trust the model's output blindly
# --------------------------------------------------------------------------
def _text(value, limit=4000):
    if isinstance(value, (list, tuple)):
        value = "\n".join(str(item) for item in value)
    if value is None:
        return ""
    return str(value).strip()[:limit]


def _string_list(value, limit=12):
    """Accept ["a", "b"], a newline string, or [{"title": ..., "detail": ...}]."""
    if isinstance(value, str):
        value = [line.strip(" -*•\t") for line in value.splitlines() if line.strip()]

    if not isinstance(value, (list, tuple)):
        return []

    items = []
    for item in value:
        if isinstance(item, dict):
            parts = [str(v).strip() for v in item.values()
                     if isinstance(v, (str, int, float)) and str(v).strip()]
            if parts:
                items.append(" – ".join(parts[:2]))
        elif isinstance(item, (str, int, float)) and str(item).strip():
            items.append(str(item).strip())

    return items[:limit]


def _normalise_notes(payload, subject, topic, difficulty):
    if not isinstance(payload, dict):
        raise AIError("The AI notes were not in the expected format.")

    note = {
        "subject": subject,
        "topic": topic,
        "difficulty": difficulty,
        "introduction": _text(payload.get("introduction")),
        "easy_explanation": _text(payload.get("easy_explanation")),
        "important_concepts": _string_list(payload.get("important_concepts")),
        "examples": _string_list(payload.get("examples")),
        "important_points": _string_list(payload.get("important_points")),
        "quick_revision": _string_list(payload.get("quick_revision")),
    }

    if not note["introduction"] and not note["easy_explanation"] and not note["important_concepts"]:
        raise AIError("The AI notes were incomplete.")
    return note


def _normalise_quiz(payload, count):
    questions = payload.get("questions") if isinstance(payload, dict) else payload
    if not isinstance(questions, list):
        raise AIError("The AI quiz was not in the expected format.")

    result = []
    for item in questions:
        if not isinstance(item, dict):
            continue

        question = _text(item.get("question") or item.get("q"))
        options = item.get("options")
        mapping = {}

        if isinstance(options, dict):
            for key in "ABCD":
                mapping[key] = _text(options.get(key) or options.get(key.lower()))
        elif isinstance(options, list) and len(options) >= 4:
            for key, value in zip("ABCD", options[:4]):
                mapping[key] = _text(value.get("text") if isinstance(value, dict) else value)

        for key in "ABCD":
            if not mapping.get(key):
                mapping[key] = _text(item.get(f"option_{key.lower()}") or item.get(f"option{key}"))

        answer = _text(item.get("correct_answer") or item.get("answer")).upper()[:1]
        if answer in ("1", "2", "3", "4"):
            answer = "ABCD"[int(answer) - 1]

        if not question or answer not in "ABCD" or not all(mapping.get(k) for k in "ABCD"):
            continue

        result.append({
            "question": question[:600],
            "options": {key: mapping[key][:500] for key in "ABCD"},
            "correct_answer": answer,
            "explanation": _text(item.get("explanation"), 700) or "Review this concept in your notes.",
        })

        if len(result) >= count:
            break

    if len(result) < 3:
        raise AIError("The AI could not create a complete quiz. Please try again.")
    return result


def _normalise_exam_plan(payload):
    if not isinstance(payload, dict):
        raise AIError("The exam plan was not in the expected format.")

    priorities = []
    for item in payload.get("priority_topics") or []:
        if isinstance(item, dict):
            topic = _text(item.get("topic") or item.get("name"))
            if topic:
                priorities.append({
                    "topic": topic[:160],
                    "priority": _text(item.get("priority") or "Medium", 30),
                    "reason": _text(item.get("reason"), 400),
                })
        elif isinstance(item, str) and item.strip():
            priorities.append({"topic": item.strip()[:160], "priority": "Medium", "reason": ""})

    schedule = []
    for item in payload.get("revision_schedule") or []:
        if isinstance(item, dict):
            schedule.append({
                "day": _text(item.get("day"), 40),
                "date": _text(item.get("date"), 40),
                "focus": _text(item.get("focus") or item.get("topic"), 200),
                "hours": _text(item.get("hours"), 20),
                "tasks": _string_list(item.get("tasks"), 6),
            })

    practice = []
    for item in payload.get("practice_questions") or []:
        if isinstance(item, dict):
            question = _text(item.get("question") or item.get("q"), 600)
            if question:
                practice.append({"question": question, "answer": _text(item.get("answer"), 800)})
        elif isinstance(item, str) and item.strip():
            practice.append({"question": item.strip()[:600], "answer": ""})

    plan = {
        "overview": _text(payload.get("overview") or payload.get("strategy")),
        "important_topics": _string_list(payload.get("important_topics"), 15),
        "priority_topics": priorities[:10],
        "revision_schedule": schedule[:10],
        "quick_revision_points": _string_list(payload.get("quick_revision_points"), 15),
        "practice_questions": practice[:10],
    }

    if not (plan["important_topics"] or plan["priority_topics"] or plan["revision_schedule"]):
        raise AIError("The exam plan was incomplete.")
    return plan


# --------------------------------------------------------------------------
# Public API used by app.py
# --------------------------------------------------------------------------
def generate_notes(subject, topic, difficulty):
    """Return (note_dict, source) where source is 'ai' or 'demo'."""
    prompt = f"""
Create concise, exam-ready study notes for a college student.

Subject: {subject}
Topic: {topic}
Difficulty: {difficulty}

Return ONLY valid JSON (no markdown, no code fences) with exactly this shape:
{{
  "introduction": "2-4 sentence introduction to the topic",
  "easy_explanation": "A simple explanation a beginner can follow. Use short paragraphs.",
  "important_concepts": ["concept 1 with one-line explanation", "concept 2 ...", "concept 3 ...", "concept 4 ..."],
  "examples": ["a concrete example or solved mini-example", "another example"],
  "important_points": ["exam-focused point", "another point", "common mistake to avoid"],
  "quick_revision": ["one-line revision point", "another one-line point", "another", "another"]
}}

Rules:
- Write for a {difficulty.lower()} level student.
- Be accurate and subject-specific; avoid filler.
- Keep every list item under 40 words.
- Use plain text inside JSON strings (no markdown).
""".strip()

    try:
        raw = _chat([
            {"role": "system", "content": "You are a helpful college study-notes writer. You always reply with valid JSON only."},
            {"role": "user", "content": prompt},
        ])
        return _normalise_notes(_extract_json(raw), subject, topic, difficulty), "ai"
    except (AIError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Notes generation fell back to demo content: %s", exc)
        return _demo_notes(subject, topic, difficulty), "demo"


def generate_quiz(subject, topic, count, difficulty):
    """Return (questions_list, source). Each question has options A-D + answer key."""
    prompt = f"""
Create {count} multiple-choice questions for a college student.

Subject: {subject}
Topic: {topic}
Difficulty: {difficulty}

Return ONLY valid JSON (no markdown, no code fences):
{{
  "questions": [
    {{
      "question": "question text",
      "options": {{"A": "option text", "B": "option text", "C": "option text", "D": "option text"}},
      "correct_answer": "A",
      "explanation": "one or two sentences explaining why the answer is correct"
    }}
  ]
}}

Rules:
- Exactly {count} questions, four options each, one correct answer.
- Only one option must be correct; distractors must be plausible.
- Cover different parts of the topic; do not repeat questions.
- "correct_answer" must be one of A, B, C, D and vary the position.
- Keep questions and options short.
""".strip()

    try:
        raw = _chat([
            {"role": "system", "content": "You are an exam paper setter. You always reply with valid JSON only."},
            {"role": "user", "content": prompt},
        ], max_tokens=3500)
        return _normalise_quiz(_extract_json(raw), count), "ai"
    except (AIError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Quiz generation fell back to demo content: %s", exc)
        return _demo_quiz(count), "demo"


def answer_question(question):
    """Return (answer_text, source) for the Ask AI chat."""
    prompt = f"""
A college student asks this academic doubt:

"{question}"

Answer as a patient tutor:
1. Start with a one-line direct answer in simple language.
2. Explain step by step (numbered steps when explaining a process or numerical).
3. Give a short example if it helps.
4. End with one exam tip or a one-line summary.

Use short paragraphs and simple bullet points. Do not use markdown tables or code fences.
""".strip()

    try:
        raw = _chat([
            {
                "role": "system",
                "content": ("You are AI StudyMate, a friendly academic tutor for college students. "
                            "Only answer educational, study-related questions. If the question is not "
                            "academic, politely say you only help with studies and suggest a study topic. "
                            "Keep explanations simple, correct and student-friendly."),
            },
            {"role": "user", "content": prompt},
        ], temperature=0.5)
        return raw[:8000], "ai"
    except (AIError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Ask AI fell back to demo content: %s", exc)
        return _demo_answer(question), "demo"


def generate_exam_plan(subject, topics, exam_date, days_left, hours_per_day, level):
    """Return (plan_dict, source) for Exam Mode."""
    prompt = f"""
Build a practical exam revision plan for a college student.

Subject: {subject}
Topics: {topics}
Exam date: {exam_date} ({days_left} days from today)
Available study time: {hours_per_day} hours per day
Preparation level: {level}

Return ONLY valid JSON (no markdown, no code fences):
{{
  "overview": "3-4 sentences of strategy for this exam",
  "important_topics": ["topic 1", "topic 2", "topic 3", "topic 4", "topic 5"],
  "priority_topics": [
    {{"topic": "topic name", "priority": "High|Medium|Low", "reason": "why it matters and what to do"}}
  ],
  "revision_schedule": [
    {{"day": "Day 1", "date": "YYYY-MM-DD", "focus": "what to study", "hours": "3", "tasks": ["task 1", "task 2"]}}
  ],
  "quick_revision_points": ["last-minute point", "formula or definition to remember", "common mistake"],
  "practice_questions": [
    {{"question": "likely exam question", "answer": "short model answer"}}
  ]
}}

Rules:
- Use at most 7 schedule days spread sensibly across the available days.
- Scale the workload to {hours_per_day} hours per day and the {level.lower()} preparation level.
- Priority topics must be drawn from the given topics.
- Dates in the schedule must be today or later and before the exam date.
- Include 4-6 quick revision points and 4-6 practice questions.
""".strip()

    try:
        raw = _chat([
            {"role": "system", "content": "You are an exam preparation coach. You always reply with valid JSON only."},
            {"role": "user", "content": prompt},
        ], max_tokens=3500)
        plan = _normalise_exam_plan(_extract_json(raw))
        return plan, "ai"
    except (AIError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Exam plan fell back to demo content: %s", exc)
        return _demo_exam_plan(subject, topics, exam_date, days_left, hours_per_day, level), "demo"


# --------------------------------------------------------------------------
# Offline demo content (used when no key is configured)
# Clearly labelled in the UI, so it is never mistaken for a real AI answer.
# --------------------------------------------------------------------------
def _demo_notes(subject, topic, difficulty):
    return {
        "subject": subject,
        "topic": topic,
        "difficulty": difficulty,
        "introduction": (
            f"{topic} is a core topic in {subject}. This note walks through the definition, "
            f"the main ideas, worked examples and the points examiners usually look for. "
            f"It is written at a {difficulty.lower()} level so you can revise it quickly."
        ),
        "easy_explanation": (
            f"Start with the definition: {topic} describes how the main ideas of {subject} "
            f"fit together and why they matter in practice.\n\n"
            "Break the topic into three questions: What is it? How does it work? Where is it used? "
            "Answer those three in your own words and you already understand most of the topic.\n\n"
            "Once the basics are clear, connect them with an example. Examples turn definitions "
            "into something you can reason about in an exam."
        ),
        "important_concepts": [
            f"Definition and scope of {topic}",
            "Key terms and vocabulary you must be able to define",
            "The working process: inputs, steps and outputs",
            "Advantages, limitations and real-world applications",
            "How this topic connects to the previous unit",
        ],
        "examples": [
            f"Explain {topic} using a real system or situation you have seen in {subject}.",
            "Take one small numerical or logical example and solve it step by step.",
            "Compare two approaches to the same problem and note the trade-offs.",
        ],
        "important_points": [
            "Examiners reward precise definitions followed by a relevant example.",
            "Learn the difference between similar-sounding terms — it is a common trap.",
            "Draw a labelled diagram or flow where the topic allows it.",
            "Memorise only the key formulas; understand how each one is derived.",
            "Close with one limitation to show deeper understanding.",
        ],
        "quick_revision": [
            f"{topic} = definition + working + example + limitation.",
            "Link every new term back to the main definition.",
            "Practise one past-paper question on this topic.",
            "Explain it aloud in 60 seconds before the exam.",
        ],
    }


def _demo_quiz(count):
    """A small pool of study-skill MCQs (valid even without an AI key)."""
    pool = [
        {
            "question": "What is the best first step when you start revising a new topic?",
            "options": {
                "A": "Memorise the last paragraph of the textbook",
                "B": "Skim the topic and list what you already know",
                "C": "Solve the hardest past-paper question immediately",
                "D": "Read the notes ten times without writing anything",
            },
            "correct_answer": "B",
            "explanation": "Activating prior knowledge first makes the new information easier to connect and remember.",
        },
        {
            "question": "Which revision method usually improves long-term recall the most?",
            "options": {
                "A": "Highlighting the textbook",
                "B": "Re-reading notes passively",
                "C": "Active recall and spaced repetition",
                "D": "Listening to a lecture once",
            },
            "correct_answer": "C",
            "explanation": "Retrieving information from memory, repeated over increasing intervals, strengthens memory far more than passive review.",
        },
        {
            "question": "Your quiz score is low on one topic. What should you do next?",
            "options": {
                "A": "Ignore it and move to a new subject",
                "B": "Review that topic and retake a similar quiz",
                "C": "Assume the questions were wrong",
                "D": "Only revise the topics you already like",
            },
            "correct_answer": "B",
            "explanation": "A low score is useful feedback: revisit the weak topic, then retest to confirm the improvement.",
        },
        {
            "question": "How should you use a 45-minute study session?",
            "options": {
                "A": "Study for 45 minutes without a break, then stop for the day",
                "B": "Split it into focused blocks with short breaks",
                "C": "Spend it choosing the perfect playlist",
                "D": "Read everything once and hope it sticks",
            },
            "correct_answer": "B",
            "explanation": "Short focused blocks with brief breaks maintain concentration and reduce fatigue.",
        },
        {
            "question": "What makes a study task well defined?",
            "options": {
                "A": "A vague goal such as 'study everything'",
                "B": "A specific topic, a time limit and a clear outcome",
                "C": "A task that takes the whole day",
                "D": "A task with no deadline",
            },
            "correct_answer": "B",
            "explanation": "Specific scope, duration and a measurable outcome make it obvious when the task is done.",
        },
        {
            "question": "Which activity best tests whether you really understand a concept?",
            "options": {
                "A": "Reading the same notes again",
                "B": "Explaining it in your own words without looking",
                "C": "Copying the notes neatly",
                "D": "Watching a video at double speed",
            },
            "correct_answer": "B",
            "explanation": "Explaining from memory exposes gaps that re-reading tends to hide.",
        },
        {
            "question": "What is the best way to prepare the night before an exam?",
            "options": {
                "A": "Learn a completely new unit",
                "B": "Review summaries and get proper sleep",
                "C": "Study until 4 a.m. without breaks",
                "D": "Skip revision entirely",
            },
            "correct_answer": "B",
            "explanation": "A final light review plus sleep supports memory consolidation and concentration on exam day.",
        },
        {
            "question": "Why are practice questions useful during revision?",
            "options": {
                "A": "They replace the need to learn concepts",
                "B": "They show how concepts are applied and reveal gaps",
                "C": "They are easier than reading",
                "D": "They guarantee full marks",
            },
            "correct_answer": "B",
            "explanation": "Practice questions test application, expose weak areas and build exam-time confidence.",
        },
    ]

    questions = []
    for index in range(max(3, min(int(count), len(pool)))):
        item = pool[index]
        questions.append({
            "question": item["question"],
            "options": dict(item["options"]),
            "correct_answer": item["correct_answer"],
            "explanation": item["explanation"],
        })
    return questions


def _demo_answer(question):
    return (
        "Demo mode is on, so I cannot generate a full AI answer right now.\n\n"
        f"Your question was: \"{question}\"\n\n"
        "Here is a study framework you can use in the meantime:\n"
        "1. Define the key term in one sentence.\n"
        "2. Write down what you already know about it.\n"
        "3. Work through one small example or numerical step by step.\n"
        "4. Note one limitation or common mistake.\n"
        "5. Explain the whole thing aloud without looking at your notes.\n\n"
        "To get real explanations, ask your project guide to add a Freebuff API key "
        "to the .env file and restart the app."
    )


def _demo_exam_plan(subject, topics, exam_date, days_left, hours_per_day, level):
    topic_list = [t.strip() for t in str(topics).split(",") if t.strip()][:8] or ["All units"]
    days = max(1, min(int(days_left or 1), 7))
    sessions = max(1, min(len(topic_list), days))

    schedule = []
    for index in range(sessions):
        schedule.append({
            "day": f"Day {index + 1}",
            "date": "",
            "focus": topic_list[index],
            "hours": str(hours_per_day),
            "tasks": [
                f"Read and summarise {topic_list[index]}",
                "Solve 5 practice questions",
                "Write 3 quick revision points",
            ],
        })

    return {
        "overview": (
            f"You have {days_left} day(s) for {subject} and about {hours_per_day} hours per day. "
            f"Cover the highest-weight topics first, then move to revision and practice papers. "
            f"Since your preparation level is {level}, keep the first half of each session for "
            "learning and the second half for active recall."
        ),
        "important_topics": topic_list[:6],
        "priority_topics": [
            {
                "topic": topic,
                "priority": "High" if index < max(1, len(topic_list) // 2) else "Medium",
                "reason": "Appears frequently in exams and connects to several other topics.",
            }
            for index, topic in enumerate(topic_list[:6])
        ],
        "revision_schedule": schedule,
        "quick_revision_points": [
            "Revise definitions before moving on to numericals.",
            "Keep a one-page formula sheet for the final day.",
            "Practise at least one full past paper before the exam.",
            "Sleep properly the night before — memory consolidates during sleep.",
        ],
        "practice_questions": [
            {
                "question": f"Explain {topic_list[0]} with a suitable example.",
                "answer": "Define the concept, describe how it works, then give one applied example.",
            },
            {
                "question": f"List the advantages and limitations of {topic_list[0]}.",
                "answer": "Aim for two advantages, two limitations and a short concluding line.",
            },
        ],
    }
