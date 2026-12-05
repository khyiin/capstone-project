"""Development entry point.

Usage:
    python run.py

For production use a WSGI server, e.g.:
    waitress-serve --port 5000 run:app
"""
from __future__ import annotations

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
