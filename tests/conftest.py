"""pytest 公共配置：把项目根目录加进 sys.path，并保证库里有数据。"""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# 没显式指定库时，测试固定用自己的临时库，避免误读写 db/bi.db 里的演示数据
if not os.environ.get("BI_DB_URL"):
    os.environ["BI_DB_URL"] = f"sqlite:///{(ROOT / 'db' / 'test_run.db').as_posix()}"

from backend.app.db import db  # noqa: E402
from backend.app.deps import current_enterprise  # noqa: E402
from backend.app.services import query_service  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def ensure_database():
    if not db.exists():
        from backend.scripts.init_db import seed
        seed()
    query_service.reload_cache()
    yield


@pytest.fixture(autouse=True)
def enterprise_scope():
    """测试默认以企业 1 的视角跑，业务查询必须带企业条件。"""
    token = current_enterprise.set(1)
    yield
    current_enterprise.reset(token)


@pytest.fixture()
def today():
    """固定一个日期，避免测试结果随系统时间变化。"""
    from datetime import date
    return date(2026, 11, 28)
