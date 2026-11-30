"""图表配置生成。

后端只输出"图表类型 + 类目 + 数值"，具体怎么画交给前端 SVG 渲染器，
这样后端不用管 ECharts 的细节，前端也不依赖外网 CDN。
"""

DIMENSION_TYPE = {
    "month": "line",
    "channel": "pie",
    "region": "bar",
    "category": "bar",
    "department": "bar",
}


def _value(metric: dict, raw) -> float:
    raw = float(raw or 0)
    if metric["unit"] == "%":
        return round(raw * 100, 2)
    if metric["unit"] == "元":
        return round(raw / 10000, 2)   # 图表统一用万元，轴标签更好看
    return round(raw, 2)


def build_spec(metric: dict, rows: list[dict], dimension: str | None, title: str = "") -> dict:
    if not dimension or not rows:
        value = rows[0]["metric_value"] if rows else 0
        return value_card(metric, value, title or metric["name"])

    if dimension == "month":
        # 趋势图按时间正序，SQL 已经是 ASC
        categories = [r["dim_value"] for r in rows]
        values = [_value(metric, r["metric_value"]) for r in rows]
        return {
            "type": "line",
            "title": title or f"{metric['name']}趋势",
            "unit": "万元" if metric["unit"] == "元" else metric["unit"],
            "categories": categories,
            "series": [{"name": metric["name"], "data": values}],
        }

    if dimension and dimension != "month":
        rows = sorted(rows, key=lambda r: float(r["metric_value"] or 0), reverse=True)
    categories = [str(r["dim_value"]) for r in rows]
    values = [_value(metric, r["metric_value"]) for r in rows]

    chart_type = DIMENSION_TYPE.get(dimension or "", "bar")
    if chart_type == "pie" and len(categories) > 6:
        head, tail = rows[:5], rows[5:]
        categories = [str(r["dim_value"]) for r in head] + ["其他"]
        values = [_value(metric, r["metric_value"]) for r in head] + \
                 [round(sum(_value(metric, r["metric_value"]) for r in tail), 2)]

    return {
        "type": chart_type,
        "title": title or f"{metric['name']}分布",
        "unit": "万元" if metric["unit"] == "元" else metric["unit"],
        "categories": categories,
        "series": [{"name": metric["name"], "data": values}],
    }


def value_card(metric: dict, value, label: str = "") -> dict:
    """没有维度时用一个大数字卡片展示。"""
    display = round(float(value or 0), 2)
    unit = metric["unit"]
    if unit == "元":
        display = round(float(value or 0) / 10000, 2)
        unit = "万元"
    elif unit == "%":
        display = round(float(value or 0) * 100, 2)
        unit = "%"
    return {"type": "value", "title": label or metric["name"], "value": display, "unit": unit}
