"""Production entry point for the hosted demo (gunicorn wsgi:app). Forces hosted mode: read-only evidence, no live AI."""
import os
os.environ.setdefault("REVIEWIQ_HOSTED", "1")
from app import create
app = create()
