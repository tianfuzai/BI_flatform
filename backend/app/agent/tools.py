"""Agent 的五个工具。

每个工具只做一件事，输入输出都尽量简单，方便单测和前端展示。
"""

from ..db import db
from ..rag.retriever import retriever
from ..services import anomaly_service, chart_service, query_service
from . import registry


@registry.register("rag_retrieve", "检索指标口径、字段说明和业务规则，作为问数的上下文")
def rag_retrieve(question: str, top_k: int = 3) -> list[dict]:
    return [{"title": d["title"], "kind": d["kind"], "score": d["score"]} for d in
            retriever.search(question, top_k=top_k)]


@registry.register("sql_query", "执行一条只读 SQL（已通过 SQL 校验器）并返回结果行")
def sql_query(sql: str, params: list | None = None) -> dict:
    from .. import sqlguard

    ok, safe_sql, reason = sqlguard.validate(sql)
    if not ok:
        raise ValueError(f"SQL 未通过校验：{reason}")
    rows = db.query(safe_sql, params or [], readonly=True)
    return {"sql": safe_sql, "rows": rows, "row_count": len(rows)}


@registry.register("metric_calc", "按指标编码和时间区间计算指标值，可按维度拆分")
def metric_calc(metric_code: str, start: str | None = None, end: str | None = None,
                dimension: str | None = None, filters: dict | None = None) -> dict:
    result = query_service.run_query(metric_code, start, end, dimension, filters)
    metric = result["metric"]
    return {
        "metric": metric["name"],
        "code": metric["code"],
        # value 保持原始精度，展示交给 display；否则比率指标会被二次换算
        "value": result["value"],
        "display": query_service.format_value(metric, result["value"]),
        "rows": result["rows"],
        "sql": result["sql"],
    }


@registry.register("chart_gen", "把查询结果转成图表配置（折线/柱状/饼图）")
def chart_gen(metric_code: str, rows: list[dict], dimension: str | None) -> dict:
    metric = query_service.get_metric(metric_code)
    if not metric:
        raise ValueError(f"未知指标：{metric_code}")
    return chart_service.build_spec(metric, rows, dimension)


@registry.register("anomaly_detect", "检测指标近 N 个月的异常波动，并给出区域/渠道/品类归因")
def anomaly_detect(metric_code: str = "gmv", months: int = 12) -> list[dict]:
    return anomaly_service.scan(metric_code, months)


@registry.register("report_snippet", "根据指标结果生成一段可直接放进报告的结论文字")
def report_snippet(metric_code: str, start: str | None = None, end: str | None = None,
                   filters: dict | None = None) -> dict:
    result = query_service.run_query(metric_code, start, end, filters=filters)
    metric = result["metric"]
    text = (f"{metric['name']}为 {query_service.format_value(metric, result['value'])}，"
            f"统计区间 {start or '不限'} 至 {end or '不限'}。")
    if filters:
        text += "筛选条件：" + "、".join(f"{k}={v}" for k, v in filters.items()) + "。"
    text += f"口径：{(metric['caliber'] or '').split('；')[0]}。"
    return {"text": text, "display": query_service.format_value(metric, result["value"])}
