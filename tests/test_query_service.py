"""问数解析与 SQL 生成的测试。

除了逐条断言，还会跑一遍 golden_questions.json 里的标准问题，
这批复现集同时也是《测试用例》文档的素材。
"""

import json
from pathlib import Path

import pytest

from backend.app import sqlguard
from backend.app.services import query_service


def test_period_month(today):
    p = query_service.parse_period("本月销售额", today)
    assert p["start"] == "2026-11-01"
    assert p["end"] == "2026-11-28"


def test_period_last_month(today):
    p = query_service.parse_period("上个月销售额", today)
    assert p["start"] == "2026-10-01"
    assert p["end"] == "2026-10-31"


def test_period_explicit_month(today):
    p = query_service.parse_period("2026年6月销售额", today)
    assert p["start"] == "2026-06-01"
    assert p["end"] == "2026-06-30"


def test_period_recent_months(today):
    p = query_service.parse_period("近6个月销售额", today)
    assert p["start"] == "2026-06-01"
    assert p["end"] == "2026-11-28"


def test_period_last_year(today):
    p = query_service.parse_period("去年销售额", today)
    assert p["start"] == "2025-01-01"


def test_metric_alias_longest_match():
    metric, matched = query_service.match_metric("本月毛利率是多少")
    assert metric["code"] == "gross_margin"
    assert "别名" in matched


def test_metric_unknown():
    metric, _ = query_service.match_metric("今天天气怎么样")
    assert metric is None


def test_dimension_detection():
    assert query_service.parse_dimension("各区域的销售额排名") == "region"
    assert query_service.parse_dimension("近6个月销售额趋势") == "month"
    assert query_service.parse_dimension("各部门的订单量") == "department"
    # 具体值出现时按筛选处理，不当维度
    assert query_service.parse_dimension("华东区域的销售额") is None


def test_filter_detection():
    filters = query_service.parse_filters("2026年6月华南区域的销售额")
    assert filters.get("region") == "华南"


def test_build_sql_and_guard(today):
    intent, _ = query_service.parse("各区域的销售额排名", today)
    sql, params = query_service.build_sql(intent)
    assert "GROUP BY region" in sql
    assert "ORDER BY metric_value DESC" in sql
    ok, safe_sql, reason = sqlguard.validate(sql)
    assert ok, reason


def test_run_query_returns_value():
    result = query_service.run_query("gmv", "2026-06-01", "2026-06-30", filters={"region": "华南"})
    assert result["value"] and result["value"] > 0
    assert result["rows"][0]["metric_value"] == result["value"]


GOLDEN_FILE = Path(__file__).parent / "golden_questions.json"


def _load_golden():
    return json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", _load_golden(), ids=lambda c: c["question"])
def test_golden_questions(case, today):
    intent, _ = query_service.parse(case["question"], today)
    assert intent is not None, f"未识别指标：{case['question']}"
    assert intent.metric_code == case["expected_metric"]
    assert intent.dimension == case["expected_dimension"]

    if case.get("expected_start"):
        assert intent.start == case["expected_start"]
    for field, value in (case.get("expected_filters") or {}).items():
        assert intent.filters.get(field) == value

    sql, params = query_service.build_sql(intent)
    ok, safe_sql, reason = sqlguard.validate(sql)
    assert ok, reason
    expected_params = len(intent.filters) + (1 if intent.start else 0) + (1 if intent.end else 0)
    if intent.metric["table_name"] in ("sales_order", "sales_target"):
        expected_params += 1  # 企业范围条件
    assert len(params) == expected_params
