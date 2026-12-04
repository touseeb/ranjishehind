"""Pytest global configuration to isolate test database from live database."""
import os
import tempfile

# Ensure tests run against an isolated test database
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/test_ranjish.db"
os.environ["ENVIRONMENT"] = "testing"
