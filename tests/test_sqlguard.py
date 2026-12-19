
import pytest

from backend.app import sqlguard


def test_select_passes_and_limit_added():
    ok, sql, reason = sqlguard.validate("SELECT SUM(amount) FROM sales_order")
    assert ok, reason
    assert "LIMIT" in sql.upper()


def test_limit_is_capped():
    ok, sql, _ = sqlguard.validate("SELECT SUM(amount) FROM sales_order LIMIT 999999")
    assert ok
    assert "LIMIT 200" in sql.upper()


@pytest.mark.parametrize("sql", [
    "DELETE FROM sales_order",
    "UPDATE sales_order SET amount = 0",
    "INSERT INTO sales_order (amount) VALUES (1)",
    "DROP TABLE sales_order",
    "SELECT 1; DROP TABLE sales_order",
    "PRAGMA table_info(sales_order)",
])
def test_dangerous_sql_rejected(sql):
    ok, _, reason = sqlguard.validate(sql)
    assert not ok
    assert reason


def test_unknown_table_rejected():
    ok, _, reason = sqlguard.validate("SELECT * FROM sqlite_master LIMIT 10")
    assert not ok
    assert "未授权" in reason


def test_comment_cannot_hide_keyword():
    ok, _, reason = sqlguard.validate("SELECT 1 -- drop table\n FROM sales_order")
    assert ok or "禁止" in reason

    ok2, _, _ = sqlguard.validate("SELECT 1 /* delete */ FROM sales_order LIMIT 5")
    assert ok2


def test_empty_sql_rejected():
    ok, _, reason = sqlguard.validate("   ")
    assert not ok
    assert "为空" in reason


@pytest.mark.parametrize("sql", [
    'SELECT * FROM "user" LIMIT 10',
    "SELECT * FROM `user` LIMIT 10",
    "SELECT * FROM [user] LIMIT 10",
    "SELECT * FROM (user) LIMIT 10",
    'SELECT * FROM sales_order WHERE 1 = 1 UNION SELECT password_hash FROM "user"',
])
def test_quoted_identifier_bypass_rejected(sql):
    ok, _, reason = sqlguard.validate(sql)
    assert not ok
    assert reason
