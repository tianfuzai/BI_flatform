
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if not os.environ.get("BI_DB_URL"):
    os.environ["BI_DB_URL"] = f"sqlite:///{(ROOT / 'db' / 'test_run.db').as_posix()}"

from backend.app.db import db
from backend.app.deps import current_enterprise
from backend.app.services import query_service


@pytest.fixture(scope="session", autouse=True)
def ensure_database():
    if not db.exists():
        from backend.scripts.init_db import seed
        seed()
    query_service.reload_cache()
    yield


@pytest.fixture(autouse=True)
def enterprise_scope():
    token = current_enterprise.set(1)
    yield
    current_enterprise.reset(token)


@pytest.fixture()
def today():
    from datetime import date
    return date(2026, 11, 28)
