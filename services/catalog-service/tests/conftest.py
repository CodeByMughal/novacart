import os
import sys
import tempfile
from pathlib import Path

import pytest

# Point the app at a fresh SQLite file before main.py is imported.
_tmp = Path(tempfile.mkdtemp()) / "test_catalog.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    # "with" runs the lifespan, which creates the table and seeds products.
    with TestClient(app) as c:
        yield c
