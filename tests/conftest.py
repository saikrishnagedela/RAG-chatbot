"""
pytest fixtures for the Netflix-RAG test suite.

The tests use the real Flask app (via create_app()) but with the
SQLite fallback (no PostgreSQL needed) and the mock LLM (no API key
needed).  This exercises every code path except the LLM provider
network calls.
"""

from __future__ import annotations

import os
import sys
import tempfile
import pytest


# Force the mock LLM and a file-based SQLite DB for tests so data persists
# across connection pools.  Each pytest session gets its own DB file.
_TEST_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["LLM_PROVIDER"] = "mock"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.name}"
os.environ.setdefault("RATE_LIMIT_DEFAULT", "1000 per minute")
os.environ.setdefault("RATE_LIMIT_REGISTER", "10000 per hour")
os.environ.setdefault("MAX_REQUEST_BYTES", str(10 * 1024 * 1024))

# Make backend package importable.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


@pytest.fixture(scope="session")
def app():
    from backend.app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    return app.test_client()
