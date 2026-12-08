"""Agent 编排：按固定顺序串起检索、生成 SQL、校验、执行、出图、异常检测、写结论。

没有引入 LangGraph：这个链路的步骤是确定的，用普通函数编排更好调试，
每一步的入参出参都会写进 trace，前端"工具链"面板直接展示。

工具链在主链路里的实际调用顺序：
rag_retrieve -> (可选) llm_sql -> sql_query -> metric_calc -> chart_gen
-> anomaly_detect -> report_snippet
"""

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
from . import tools  # noqa: F401  导入即完成工具注册


def ask(question: str, user_id: int | None = None, today: date | None = None,
        on_step=None) -> dict:
    """跑完整条问数链路；on_step 用于流式接口，每完成一个工具就回调一次。"""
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

    # 1. 检索口径
    step("rag_retrieve", question=question)

    # 2. 意图识别（parse 内部也会检索一次，返回带全文的文档给解释提示词）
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

    # 3. 生成 SQL：优先尝试模型直写（仅标量问题），失败或不合规就回退模板
    sql, params, sql_source = _build_and_check_sql(question, intent, docs, emit)

    # 4. 执行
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

    # 5. 指标计算：带维度时单独算一次合计，避免把第一名的值当成整体值
    if intent.dimension:
        calc = step("metric_calc", metric_code=metric["code"], start=intent.start,
                    end=intent.end, filters=intent.filters)
        total_value = calc["output"]["value"] if calc["ok"] else None
        if total_value is None:
            total_value = sum(float(r.get("metric_value") or 0) for r in rows)
    else:
        total_value = rows[0].get("metric_value") if rows else None

    # 6. 图表
    chart = step("chart_gen", metric_code=metric["code"], rows=rows, dimension=intent.dimension)
    chart_spec = chart["output"] if chart["ok"] else chart_service.value_card(metric, total_value or 0)

    # 7. 异常与归因（趋势类问题和显式问异常时才跑，避免每次问数都扫 12 个月）
    anomalies = []
    if intent.dimension == "month" or "异常" in question:
        anomaly_step = step("anomaly_detect", metric_code=metric["code"], months=12)
        anomalies = anomaly_step["output"] or []

    # 8. 结论：检索到的口径资料作为上下文传给模型
    explanation, llm_used = query_service.explain(
        intent, {"metric": metric, "rows": rows, "value": total_value, "total": total_value}, docs
    )

    # 9. 报告片段，可直接贴进报告或复制给同事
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
    """返回 (SQL, 参数, 来源)。模型 SQL 只在标量问题启用，且必须过双重校验。"""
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
    """SSE 事件流：每完成一步推一条 step，最后推 result 或 error。

    工具链是同步阻塞的，放子线程里跑，主生成器只负责从队列取事件，
    这样前端能逐条看到“检索 -> 生成 SQL -> 查询 -> 出图 -> 归因”的过程。
    企业范围显式传进来，不依赖 ContextVar 跨线程传递。
    """
    events: queue.Queue = queue.Queue()

    def run():
        if enterprise_id:
            current_enterprise.set(enterprise_id)
        try:
            result = ask(question, user_id=user_id, today=today,
                         on_step=lambda item: events.put({"type": "step", "step": item}))
            events.put({"type": "result", "data": result})
        except Exception as exc:  # 不能把内部异常原文推给前端
            events.put({"type": "error", "message": _friendly_error(exc)})
        finally:
            events.put(None)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    while True:
        try:
            # 工具链里任何一步卡死都不能把浏览器的连接一直挂着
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

