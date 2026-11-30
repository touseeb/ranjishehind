"""Pytest global configuration to isolate test database from live database."""
import os

# Ensure tests run against an isolated test database
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_ranjish.db"
os.environ["ENVIRONMENT"] = "testing"
