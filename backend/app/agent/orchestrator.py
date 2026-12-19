
import json
import queue
import threading
import time
from datetime import date, datetime

from .. import config, sqlguard
from ..db import db
from ..deps import current_enterprise
from ..llm.client import llm
from ..services import anomaly_service, chart_service, periods, query_service
from . import registry
from . import tools


def ask(question: str, user_id: int | None = None, today: date | None = None,
        on_step=None) -> dict:
    started = time.perf_counter()
    trace: list[dict] = []
    today = today or periods.demo_today()

    def emit(item: dict) -> None:
        trace.append(item)
        if on_step:
            on_step(item)

    def step(name: str, **kwargs):
        item = registry.run(name, **kwargs)
        emit(item)
        return item

    step("rag_retrieve", question=question)

    intent, docs = query_service.parse(question, today)
    if not intent:
        elapsed = int((time.perf_counter() - started) * 1000)
        return {
            "status": "clarify",
            "question": question,
            "answer": "没有识别出具体指标。可以说“销售额”“订单量”“毛利率”这类指标名，也可以直接点下面的推荐问题。",
            "suggestions": query_service.suggested_questions(),
            "trace": trace,
            "elapsed_ms": elapsed,
        }

    sql, params, sql_source = _build_and_check_sql(question, intent, docs, emit)

    result = step("sql_query", sql=sql, params=params)
    if not result["ok"]:
        elapsed = int((time.perf_counter() - started) * 1000)
        return {
            "status": "error",
            "question": question,
            "answer": f"查询执行失败：{result['error']}",
            "intent": intent.to_dict(),
            "trace": trace,
            "elapsed_ms": elapsed,
        }

    rows = result["output"]["rows"]
    metric = intent.metric

    if intent.dimension:
        calc = step("metric_calc", metric_code=metric["code"], start=intent.start,
                    end=intent.end, filters=intent.filters)
        total_value = calc["output"]["value"] if calc["ok"] else None
        if total_value is None:
            total_value = sum(float(r.get("metric_value") or 0) for r in rows)
    else:
        total_value = rows[0].get("metric_value") if rows else None

    chart = step("chart_gen", metric_code=metric["code"], rows=rows, dimension=intent.dimension)
    chart_spec = chart["output"] if chart["ok"] else chart_service.value_card(metric, total_value or 0)

    anomalies = []
    if intent.dimension == "month" or "异常" in question:
        anomaly_step = step("anomaly_detect", metric_code=metric["code"], months=12)
        anomalies = anomaly_step["output"] or []

    explanation, llm_used = query_service.explain(
        intent, {"metric": metric, "rows": rows, "value": total_value, "total": total_value}, docs
    )

    snippet_step = step("report_snippet", metric_code=metric["code"], start=intent.start,
                        end=intent.end, filters=intent.filters)
    snippet = snippet_step["output"]["text"] if snippet_step["ok"] else explanation

    elapsed = int((time.perf_counter() - started) * 1000)
    db.execute(
        "INSERT INTO query_log (user_id, question, metric_code, sql_text, row_count, elapsed_ms, status, created_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (user_id, question, metric["code"], sql, len(rows), elapsed, "ok",
         datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )

    return {
        "status": "ok",
        "question": question,
        "intent": intent.to_dict(),
        "metric": {"code": metric["code"], "name": metric["name"], "unit": metric["unit"]},
        "value": query_service._round(metric, total_value),
        "display": query_service.format_value(metric, total_value),
        "rows": rows,
        "chart": chart_spec,
        "anomalies": anomalies,
        "answer": explanation,
        "answer_source": "大模型润色" if llm_used else "规则生成",
        "snippet": snippet,
        "sql": sql,
        "sql_source": sql_source,
        "trace": trace,
        "elapsed_ms": elapsed,
    }


def _build_and_check_sql(question: str, intent, docs: list[dict], emit) -> tuple[str, list, str]:
    enterprise_id = current_enterprise.get()
    if not enterprise_id:
        raise PermissionError("缺少企业范围，无法查询业务数据")

    if config.LLM_ENABLE_SQL and llm.available and not intent.dimension:
        started = time.perf_counter()
        candidate = query_service.llm_sql(question, intent.metric, docs)
        ok, reason = False, "模型未返回可用 SQL"
        safe_sql = ""
        if candidate:
            ok, safe_sql, reason = query_service.check_llm_sql(candidate)
        emit({
            "tool": "llm_sql",
            "ok": ok,
            "output": {"sql": safe_sql} if ok else None,
            "error": "" if ok else f"{reason}，已降级模板",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        })
        if ok:
            return safe_sql, [enterprise_id], "llm"

    sql, params = query_service.build_sql(intent)
    valid, safe_sql, reason = sqlguard.validate(sql)
    if not valid:
        raise ValueError(f"SQL 未通过校验：{reason}")
    return safe_sql, params, "template"


def ask_stream(question: str, user_id: int | None = None, today: date | None = None,
               enterprise_id: int | None = None):
    events: queue.Queue = queue.Queue()

    def run():
        if enterprise_id:
            current_enterprise.set(enterprise_id)
        try:
            result = ask(question, user_id=user_id, today=today,
                         on_step=lambda item: events.put({"type": "step", "step": item}))
            events.put({"type": "result", "data": result})
        except Exception as exc:
            events.put({"type": "error", "message": _friendly_error(exc)})
        finally:
            events.put(None)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    while True:
        try:
            item = events.get(timeout=180)
        except queue.Empty:
            yield f"data: {json.dumps({'type': 'error', 'message': '分析超时，请稍后重试'}, ensure_ascii=False)}\n\n"
            break
        if item is None:
            break
        yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"


def _friendly_error(exc: Exception) -> str:
    from ..services.query_service import InvalidQuestionError

    if isinstance(exc, InvalidQuestionError):
        return str(exc)
    if isinstance(exc, PermissionError):
        return "缺少数据范围，无法查询业务数据"
    return "分析失败，请稍后重试"

