"""Pytest global configuration to isolate test database from live database."""
import os
import tempfile

# Ensure tests run against an isolated test database
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/test_ranjish.db"
os.environ["ENVIRONMENT"] = "testing"

import pytest


@pytest.fixture(autouse=True)
def _isolate_pdf_storage(tmp_path, monkeypatch):
    # Publishing tests store PDFs locally; keep them out of the repo's editions_pdf/
    monkeypatch.setattr("app.publishing.storage.EDITIONS_DIR", tmp_path / "editions_pdf")
