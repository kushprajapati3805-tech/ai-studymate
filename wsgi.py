"""
wsgi.py – production entry point for AI StudyMate
=================================================

Hosts such as Render, Railway or PythonAnywhere do not use `python app.py`.
They import this module and look for a callable named `application`.

    gunicorn wsgi:app          # Render / Railway

For local development nothing changes: keep using `python app.py`.

Environment variables (SECRET_KEY, FREEBUFF_API_KEY, ...) are read from the
host's dashboard in production. A local .env file is still picked up if present,
which is handy when you test this file on your own machine.
"""

import os

from dotenv import load_dotenv

# Load .env if it exists; real environment variables always win.
load_dotenv()

# Import after load_dotenv() so the app never starts half-configured.
from app import app  # noqa: E402

# PythonAnywhere's generated WSGI file expects the name `application`.
application = app


if __name__ == "__main__":
    # Only used if someone runs `python wsgi.py` directly.
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=False,
    )
