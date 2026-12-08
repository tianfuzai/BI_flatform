"""看板与指标相关的聚合服务。

所有数字都走 query_service.run_query，保证看板和问数用的是同一套口径，
不会出现"看板一个数、问数另一个数"的情况。
"""
from datetime import date

from ..db import db
from . import anomaly_service, chart_service, periods, query_service

CARD_METRICS = ["gmv", "orders", "aov", "gross_margin", "refund_rate", "active_customers"]

# 看板时间范围：前端下拉直接传这些值
PERIODS = ("current_month", "last_month", "last_3_months", "current_year", "last_year")


def _change(cur, prev) -> float | None:
    if prev in (None, 0):
        return None
    return (float(cur or 0) - float(prev)) / float(prev)


def period_window(period: str, today: date | None = None) -> dict:
    """把一个期间名落成当前区间、上一周期和去年同期。"""
    today = today or periods.demo_today()
    if period == "last_month":
        cur_start, cur_end = periods.previous_month_bounds(today)
        y, m = periods.shift_month(today.year, today.month, -1)
        label = f"{y}年{m}月"
    elif period == "last_3_months":
        cur_start, cur_end = periods.last_n_months(3, today)
        label = "近3个月"
    elif period == "current_year":
        cur_start, cur_end = date(today.year, 1, 1).isoformat(), today.isoformat()
        label = f"{today.year}年至今"
    elif period == "last_year":
        y = today.year - 1
        cur_start, cur_end = date(y, 1, 1).isoformat(), date(y, 12, 31).isoformat()
        label = f"{y}年"
    else:
        cur_start, cur_end = periods.current_month(today)
        label = f"{today.year}年{today.month}月"

    prev_start, prev_end = query_service._previous_window(cur_start, cur_end)
    yoy_start, yoy_end = periods.same_period_last_year(cur_start, cur_end)
    return {
        "start": cur_start, "end": cur_end, "label": label,
        "prev_start": prev_start, "prev_end": prev_end,
        "yoy_start": yoy_start, "yoy_end": yoy_end,
    }


def overview(today: date | None = None, period: str = "current_month",
             filters: dict | None = None) -> dict:
    today = today or periods.demo_today()
    filters = filters or {}
    window = period_window(period, today)

    cards = []
    for code in CARD_METRICS:
        metric = query_service.get_metric(code)
        if not metric:
            continue
        cur = query_service.run_query(code, window["start"], window["end"], filters=filters)
        prev = query_service.run_query(code, window["prev_start"], window["prev_end"], filters=filters)
        yoy = query_service.run_query(code, window["yoy_start"], window["yoy_end"], filters=filters)

        cards.append({
            "code": code,
            "name": metric["name"],
            "unit": metric["unit"],
            "value": query_service._round(metric, cur["value"]),
            "display": query_service.format_value(metric, cur["value"]),
            "mom": None if _change(cur["value"], prev["value"]) is None else round(_change(cur["value"], prev["value"]) * 100, 1),
            "yoy": None if _change(cur["value"], yoy["value"]) is None else round(_change(cur["value"], yoy["value"]) * 100, 1),
        })

    # 目标只按企业+月份维护，带维度筛选或非本月期间时不硬凑完成率
    target_amount = None
    completion = None
    from ..deps import current_enterprise

    enterprise_id = current_enterprise.get()
    if not enterprise_id:
        raise PermissionError("缺少企业范围，无法统计销售目标")
    if period == "current_month" and not filters:
        target_amount = db.scalar(
            "SELECT SUM(target_amount) FROM sales_target WHERE enterprise_id = ? AND month = ?",
            (enterprise_id, f"{today.year}-{today.month:02d}"), readonly=True,
        )
        gmv = next((c["value"] for c in cards if c["code"] == "gmv"), 0) or 0
        completion = round(float(gmv) / float(target_amount) * 100, 1) if target_amount else None

    return {
        "period": period,
        "period_label": window["label"],
        "period_range": {"start": window["start"], "end": window["end"]},
        "cards": cards,
        "target": {"amount": round(float(target_amount or 0), 2), "completion": completion},
    }


def trend(metric_code: str = "gmv", months: int = 12, today: date | None = None,
          filters: dict | None = None) -> dict:
    metric = query_service.get_metric(metric_code)
    if not metric:
        raise ValueError(f"未知指标：{metric_code}")
    start, end = periods.last_n_months(months, today)
    result = query_service.run_query(metric_code, start, end, dimension="month", filters=filters)

    labels = periods.last_n_month_labels(months, today)
    mapping = {str(r["dim_value"]): float(r["metric_value"] or 0) for r in result["rows"]}
    rows = [{"dim_value": label, "metric_value": mapping.get(label, 0.0)} for label in labels]

    title = f"{metric['name']}近{months}个月趋势"
    if filters:
        title += "（已筛选）"
    return {
        "metric": {"code": metric["code"], "name": metric["name"], "unit": metric["unit"]},
        "chart": chart_service.build_spec(metric, rows, "month", title),
        "rows": rows,
        "sql": result["sql"],
    }


def breakdown(metric_code: str = "gmv", dimension: str = "region",
              period: str = "current_month", today: date | None = None,
              filters: dict | None = None) -> dict:
    metric = query_service.get_metric(metric_code)
    if not metric:
        raise ValueError(f"未知指标：{metric_code}")
    today = today or periods.demo_today()
    window = period_window(period, today)
    start, end, label = window["start"], window["end"], window["label"]

    result = query_service.run_query(metric_code, start, end, dimension=dimension, filters=filters)
    total = sum(float(r["metric_value"] or 0) for r in result["rows"]) or 0
    rows = []
    for row in result["rows"]:
        value = float(row["metric_value"] or 0)
        rows.append({
            "name": str(row["dim_value"]),
            "value": query_service._round(metric, value),
            "share": round(value / total * 100, 1) if total else 0,
        })

    title = f"{label}{metric['name']}按{query_service.DIMENSION_LABELS.get(dimension, '')}分布"
    if filters:
        title += "（已筛选）"
    return {
        "metric": {"code": metric["code"], "name": metric["name"], "unit": metric["unit"]},
        "dimension": dimension,
        "dimension_label": query_service.DIMENSION_LABELS.get(dimension, dimension),
        "period": period,
        "period_label": label,
        "rows": rows,
        "total": query_service._round(metric, total),
        "chart": chart_service.build_spec(metric, result["rows"], dimension, title),
        "sql": result["sql"],
    }


def filter_options() -> dict:
    """看板筛选下拉的候选值，全部来自当前企业库内实际数据。"""
    values = query_service.known_values()
    return {
        "region": [v for v in values.get("region", []) if v],
        "channel": [v for v in values.get("channel", []) if v],
        "category": [v for v in values.get("category", []) if v],
    }


def dashboard(today: date | None = None, user_id: int | None = None,
              period: str = "current_month", filters: dict | None = None) -> dict:
    """首页一次性把要用的数据给全，减少前端请求次数。"""
    today = today or periods.demo_today()
    filters = filters or {}
    overview_data = overview(today, period, filters)
    if user_id:
        # 最近问数只展示自己的，别把同事的问句推给别人
        recent = db.query(
            "SELECT question, metric_code, row_count, elapsed_ms, status, created_at"
            " FROM query_log WHERE user_id = ? ORDER BY id DESC LIMIT 5", (user_id,),
        )
    else:
        recent = []

    trend_data = trend("gmv", 12, today, filters)
    region_data = breakdown("gmv", "region", period, today, filters)
    channel_data = breakdown("gmv", "channel", period, today, filters)
    category_data = breakdown("gmv", "category", period, today, filters)
    return {
        "overview": overview_data,
        "period": period,
        "filters": filters,
        "filter_options": filter_options(),
        "trend": trend_data["chart"],
        "trend_rows": trend_data["rows"],
        "region": region_data,
        "channel": channel_data,
        "category": category_data,
        "sqls": {
            "trend": trend_data["sql"],
            "region": region_data["sql"],
            "channel": channel_data["sql"],
            "category": category_data["sql"],
        },
        "anomalies": anomaly_service.scan("gmv", 12, today),
        "recent": recent,
    }

