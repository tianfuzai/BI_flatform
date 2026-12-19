
import statistics
from datetime import date

from ..llm.client import llm
from ..llm.prompts import ATTRIBUTION_SYSTEM
from . import periods, query_service

ATTRIBUTION_DIMENSIONS = (("region", "区域"), ("channel", "渠道"), ("category", "品类"))


def _attribution_text(point: dict, metric: dict, rule_text: str) -> str:
    if not llm.available:
        return rule_text
    facts = [
        f"- {item['dimension_label']}：{item['name']}，环比变化 {item['delta']:+,.0f}，"
        f"占该维度总变化 {item['share']}%"
        for item in point.get("attribution", [])
    ]
    prompt = (
        f"异常点：{point['month']} 的{metric['name']}为 "
        f"{query_service.format_value(metric, point['value'])}，环比 {point['mom'] * 100:+.1f}%。\n"
        "三层贡献（系统已算好）：\n" + "\n".join(facts) + "\n"
        "请把它解释成一句能落地的结论。"
    )
    text = llm.chat(ATTRIBUTION_SYSTEM, prompt, temperature=0.3, max_tokens=150)
    return text.strip() if text else rule_text


def _month_series(metric_code: str, months: int, today: date | None = None) -> list[dict]:
    start, end = periods.last_n_months(months, today)
    result = query_service.run_query(metric_code, start, end, dimension="month")
    labels = periods.last_n_month_labels(months, today)
    mapping = {str(r["dim_value"]): float(r["metric_value"] or 0) for r in result["rows"]}
    return [{"month": label, "value": mapping.get(label, 0.0)} for label in labels]


def scan(metric_code: str = "gmv", months: int = 12, today: date | None = None) -> list[dict]:
    metric = query_service.get_metric(metric_code)
    if not metric:
        return []

    series = _month_series(metric_code, months, today)
    today = today or periods.demo_today()
    current_label = f"{today.year}-{today.month:02d}"
    if series and series[-1]["month"] == current_label:
        series = series[:-1]

    values = [p["value"] for p in series]
    if len(values) < 3 or not any(values):
        return []

    mean = statistics.fmean(values)
    std = statistics.pstdev(values) or 1.0

    points = []
    for idx, point in enumerate(series):
        prev = values[idx - 1] if idx > 0 else None
        mom = (point["value"] - prev) / prev if prev else 0.0
        z = (point["value"] - mean) / std
        if (abs(z) >= 1.4 and abs(mom) >= 0.2) or abs(mom) >= 0.45:
            points.append({**point, "prev": prev, "mom": mom, "z": z,
                           "level": "偏高" if mom > 0 else "偏低"})

    points.sort(key=lambda p: abs(p["mom"]), reverse=True)
    top = points[:3]

    for point in top:
        year, month = point["month"].split("-")
        start, end = periods.month_range(int(year), int(month))
        py, pm = periods.shift_month(int(year), int(month), -1)
        prev_start, prev_end = periods.month_range(py, pm)

        attribution = []
        for dimension, label in ATTRIBUTION_DIMENSIONS:
            item = _top_change(metric_code, dimension, start, end, prev_start, prev_end)
            if item:
                item["dimension"] = dimension
                item["dimension_label"] = label
                attribution.append(item)
        point["attribution"] = attribution

        by_dim = {item["dimension"]: item for item in attribution}
        region = by_dim.get("region") or {}
        point["top_region"] = region.get("name", "—")
        point["top_share"] = region.get("share", 0)
        point["top_delta"] = region.get("delta", 0)

        point["metric_name"] = metric["name"]
        parts = [
            f"{point['month']} 的{metric['name']}为 {query_service.format_value(metric, point['value'])}",
            f"环比 {point['mom'] * 100:+.1f}%（{point['level']}）",
            f"偏离均值 {point['z']:+.2f} 个标准差",
        ]
        for item in attribution:
            parts.append(f"{item['dimension_label']}看 {item['name']} 变化 {item['delta']:+,.0f}，"
                         f"占该维度总变化 {item['share']}%")
        rule_text = "；".join(parts) + "。"
        point["text"] = _attribution_text(point, metric, rule_text)

    return top


def _top_change(metric_code: str, dimension: str, start: str, end: str,
                prev_start: str, prev_end: str) -> dict | None:
    cur_rows = query_service.run_query(metric_code, start, end, dimension=dimension)["rows"]
    prev_rows = query_service.run_query(metric_code, prev_start, prev_end, dimension=dimension)["rows"]
    prev_map = {str(r["dim_value"]): float(r["metric_value"] or 0) for r in prev_rows}

    delta_list = []
    for row in cur_rows:
        name = str(row["dim_value"])
        cur = float(row["metric_value"] or 0)
        old = prev_map.get(name, 0.0)
        delta_list.append((cur - old, name, cur, old))
    if not delta_list:
        return None
    delta_list.sort(key=lambda x: abs(x[0]), reverse=True)

    total_delta = sum(d[0] for d in delta_list)
    top = delta_list[0]
    return {
        "name": top[1],
        "delta": round(top[0], 2),
        "current": round(top[2], 2),
        "previous": round(top[3], 2),
        "share": round(top[0] / total_delta * 100, 1) if total_delta else 0,
    }


def highlight_text(items: list[dict]) -> str:
    if not items:
        return "近12个月没有检测到明显异常波动。"
    return items[0]["text"]

