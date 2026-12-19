"""自然语言问数的核心链路：问题 -> 指标 -> 时间/维度/筛选 -> SQL -> 结果 -> 解释。

这里刻意不做成"让模型自由写 SQL"，而是模板生成 + 校验器兜底：
模型只负责在指标和口径上做理解，SQL 结构始终可控，演示时不容易翻车。
"""

import re
import time
from dataclasses import dataclass, field
from datetime import date

from .. import config, sqlguard
from ..db import db
from ..llm.client import llm
from ..llm.prompts import EXPLAIN_SYSTEM, SQL_SYSTEM
from ..rag import knowledge
from ..rag.retriever import retriever
from . import periods

DIMENSION_LABELS = {
    "month": "月份",
    "region": "区域",
    "channel": "渠道",
    "category": "品类",
    "department": "部门",
}

DIMENSION_COLUMNS = {
    "region": "region",
    "channel": "channel",
    "category": "category",
    "department": "department_name",
}

DIMENSION_KEYS = [
    ("month", ["各月", "每月", "每个月", "月度", "趋势", "走势", "变化趋势"]),
    ("department", ["各部门", "各事业部", "按部门", "按事业部", "部门", "事业部"]),
    ("category", ["各品类", "按品类", "品类", "商品类别", "产品线"]),
    ("channel", ["各渠道", "按渠道", "渠道", "通路"]),
    ("region", ["各区域", "按区域", "区域", "大区", "地区"]),
]

DIMENSION_HINT_WORDS = ("各", "按", "分", "哪个", "哪些", "排名", "占比", "贡献", "最好", "最差")

CN_NUM = {"一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6,
          "七": 7, "八": 8, "九": 9, "十": 10, "十二": 12, "半年": 6}

SUGGESTED_QUESTIONS = [
    "本月销售额是多少",
    "近6个月销售额趋势",
    "各区域的销售额排名",
    "各渠道销售额占比",
    "本月各品类的毛利率",
    "近3个月退货率变化",
    "各部门的订单量",
    "2026年6月华南区域的销售额",
]


def suggested_questions(limit: int = 12) -> list[str]:
    """推荐问题从 faq 表取；表空或不可用时退回内置列表。"""
    items = knowledge.list_faq(limit)
    if items:
        return [item["question"] for item in items]
    return SUGGESTED_QUESTIONS

_metric_cache: list[dict] = []
_value_cache: dict[str, dict[str, list[str]]] = {}
# 问答时间范围的上限：和趋势接口保持一致的 24 个月，避免“近999999个月”把服务拖死
MAX_QUESTION_MONTHS = 24


class InvalidQuestionError(ValueError):
    """问题本身不合法，比如 13 月、0 个月或超大月份数；路由层转成 400。"""


# ---------------- 指标 ----------------
def load_metrics(force: bool = False) -> list[dict]:
    global _metric_cache
    if force or not _metric_cache:
        _metric_cache = db.query("SELECT * FROM metric WHERE status = 1 ORDER BY id")
    return _metric_cache


def reload_cache() -> None:
    """后台改了指标或数据后调用，避免一直读旧缓存。"""
    global _value_cache
    _metric_cache.clear()
    _value_cache.clear()
    retriever.refresh()


def get_metric(code: str) -> dict | None:
    for m in load_metrics():
        if m["code"] == code:
            return m
    return None


def metric_label(metric: dict) -> str:
    return f"{metric['name']}（{metric['code']}）"


# ---------------- 时间 ----------------
def _to_int(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    return CN_NUM.get(text)


def parse_period(question: str, today: date | None = None) -> dict:
    """把中文时间说法落成日期区间。默认本月。"""
    today = today or periods.demo_today()
    q = question

    m = re.search(r"(20\d{2})\s*[-年/]\s*(\d{1,2})\s*月?", q)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if not 1 <= mo <= 12:
            raise InvalidQuestionError("月份必须在 1 到 12 之间")
        start, end = periods.month_range(y, mo)
        return {"start": start, "end": end, "label": f"{y}年{mo}月"}

    if re.search(r"本月|这个月|当月", q):
        start, end = periods.current_month(today)
        return {"start": start, "end": end, "label": f"{today.year}年{today.month}月"}

    if re.search(r"上月|上个月", q):
        start, end = periods.previous_month_bounds(today)
        y, mo = periods.shift_month(today.year, today.month, -1)
        return {"start": start, "end": end, "label": f"{y}年{mo}月"}

    if re.search(r"今年|本年|年初至今", q):
        return {"start": date(today.year, 1, 1).isoformat(),
                "end": today.isoformat(), "label": f"{today.year}年至今"}

    if re.search(r"去年|上年", q):
        y = today.year - 1
        return {"start": date(y, 1, 1).isoformat(),
                "end": date(y, 12, 31).isoformat(), "label": f"{y}年"}

    m = re.search(r"(近|最近)\s*(\d+|[一二两三四五六七八九十]+)\s*个?月", q)
    if m:
        parsed = _to_int(m.group(2))
        n = parsed if parsed is not None else 6
        if n <= 0 or n > MAX_QUESTION_MONTHS:
            raise InvalidQuestionError(f"时间范围只支持 1 到 {MAX_QUESTION_MONTHS} 个月")
    else:
        if re.search(r"近半年|最近半年", q):
            n = 6
        elif re.search(r"近一年|最近一年", q):
            n = 12
        else:
            n = 0
    if n:
        start, end = periods.last_n_months(n, today)
        return {"start": start, "end": end, "label": f"近{n}个月"}

    # 只说了"6月"这种
    m = re.search(r"(\d{1,2})\s*月", q)
    if m:
        mo = int(m.group(1))
        if not 1 <= mo <= 12:
            raise InvalidQuestionError("月份必须在 1 到 12 之间")
        start, end = periods.month_range(today.year, mo)
        return {"start": start, "end": end, "label": f"{today.year}年{mo}月"}

    start, end = periods.current_month(today)
    return {"start": start, "end": end, "label": f"{today.year}年{today.month}月"}


# ---------------- 维度与筛选 --------------
def known_values() -> dict[str, list[str]]:
    """从库里取维度取值，用于识别"华东""电商平台"这类筛选词。按企业分开缓存。"""
    from ..deps import current_enterprise

    enterprise_id = current_enterprise.get()
    if not enterprise_id:
        return {"region": [], "channel": [], "category": [], "department": []}
    cache_key = f"enterprise:{enterprise_id}"
    if cache_key in _value_cache:
        return _value_cache[cache_key]

    where = "WHERE enterprise_id = ?" if enterprise_id else ""
    params = (enterprise_id,) if enterprise_id else ()
    values = {
        "region": [r["region"] for r in db.query(f"SELECT DISTINCT region FROM sales_order {where}", params)],
        "channel": [r["channel"] for r in db.query(f"SELECT DISTINCT channel FROM sales_order {where}", params)],
        "category": [r["category"] for r in db.query(f"SELECT DISTINCT category FROM sales_order {where}", params)],
        "department": [r["department_name"] for r in
                       db.query(f"SELECT DISTINCT department_name FROM sales_order {where}", params)],
    }
    _value_cache[cache_key] = values
    return values


def parse_dimension(question: str) -> str | None:
    values = known_values()
    hint = any(word in question for word in DIMENSION_HINT_WORDS)
    for dim, keys in DIMENSION_KEYS:
        if not any(key in question for key in keys):
            continue
        # 句子里出现了具体值，又没"各/按/排名"这类词，当筛选而不是维度
        hit_value = any(v in question for v in values.get(dim, []))
        if hit_value and not hint:
            continue
        return dim
    return None


def parse_filters(question: str) -> dict[str, str]:
    filters = {}
    for dim, values in known_values().items():
        for value in values:
            if value and value in question:
                filters[DIMENSION_COLUMNS[dim]] = value
                break
    return filters


# ---------------- 意图 --------------
@dataclass
class Intent:
    question: str
    metric_code: str
    metric: dict
    start: str | None
    end: str | None
    period_label: str
    dimension: str | None = None
    filters: dict = field(default_factory=dict)
    limit: int = 50
    matched_by: str = ""
    compare_yoy: bool = False

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "metric": {"code": self.metric["code"], "name": self.metric["name"],
                       "unit": self.metric["unit"], "category": self.metric["category"]},
            "period": {"start": self.start, "end": self.end, "label": self.period_label},
            "dimension": self.dimension,
            "dimension_label": DIMENSION_LABELS.get(self.dimension, ""),
            "filters": [{"field": k, "value": v} for k, v in self.filters.items()],
            "matched_by": self.matched_by,
        }


def match_metric(question: str) -> tuple[dict | None, str]:
    q = question.lower()
    best, best_len, matched = None, 0, ""
    for m in load_metrics():
        for alias in (m["aliases"] or "").split("|"):
            alias = alias.strip()
            if alias and alias.lower() in q and len(alias) > best_len:
                best, best_len, matched = m, len(alias), f"命中别名「{alias}」"
        if m["name"].lower() in q and len(m["name"]) > best_len:
            best, best_len, matched = m, len(m["name"]), f"命中指标名「{m['name']}」"

    if best:
        return best, matched

    docs = retriever.search(question, top_k=3, kind="metric")
    if docs and docs[0]["score"] >= 0.3:
        metric = get_metric(docs[0]["code"])
        if metric:
            return metric, f"知识库检索「{docs[0]['title']}」相似度 {docs[0]['score']}"

    # 常见问题也参与匹配：用户问法和入库问题接近时，直接落到对应指标
    faq_docs = retriever.search(question, top_k=3, kind="faq")
    if faq_docs and faq_docs[0]["score"] >= 0.5 and faq_docs[0].get("code"):
        metric = get_metric(faq_docs[0]["code"])
        if metric:
            return metric, f"命中常见问题「{faq_docs[0]['title']}」相似度 {faq_docs[0]['score']}"
    return None, ""


def parse(question: str, today: date | None = None) -> tuple[Intent | None, list[dict]]:
    """返回意图和检索到的口径文档，意图为空表示没认出指标。"""
    docs = retriever.search(question, top_k=3)
    metric, matched_by = match_metric(question)
    if not metric:
        return None, docs

    period = parse_period(question, today)
    intent = Intent(
        question=question,
        metric_code=metric["code"],
        metric=metric,
        start=period["start"],
        end=period["end"],
        period_label=period["label"],
        dimension=parse_dimension(question),
        filters=parse_filters(question),
        matched_by=matched_by,
        compare_yoy="同比" in question,
    )
    return intent, docs


# ---------------- SQL --------------
def build_sql(intent: Intent) -> tuple[str, list]:
    metric = intent.metric
    table = metric["table_name"]

    conditions, params = [], []
    if metric["base_where"]:
        conditions.append(f"({metric['base_where']})")
    # 数据范围按当前登录用户的企业收口，平台内多企业数据互不可见
    from ..deps import current_enterprise

    enterprise_id = current_enterprise.get()
    if table in ("sales_order", "sales_target"):
        if not enterprise_id:
            raise PermissionError("缺少企业范围，无法查询业务数据")
        conditions.append("enterprise_id = ?")
        params.append(enterprise_id)
    if intent.start:
        conditions.append("order_date >= ?")
        params.append(intent.start)
    if intent.end:
        conditions.append("order_date <= ?")
        params.append(intent.end)
    for column, value in intent.filters.items():
        conditions.append(f"{column} = ?")
        params.append(value)

    where_sql = " AND ".join(conditions) if conditions else "1 = 1"

    if intent.dimension == "month":
        dim_expr = db.month_expr("order_date")
        select_sql = f"{dim_expr} AS dim_value, {metric['expr']} AS metric_value"
        order_sql = "dim_value ASC"
        group_sql = "GROUP BY dim_value"
    elif intent.dimension:
        dim_col = DIMENSION_COLUMNS[intent.dimension]
        select_sql = f"{dim_col} AS dim_value, {metric['expr']} AS metric_value"
        order_sql = "metric_value DESC"
        group_sql = f"GROUP BY {dim_col}"
    else:
        select_sql = f"{metric['expr']} AS metric_value"
        order_sql = ""
        group_sql = ""

    parts = [f"SELECT {select_sql} FROM {table} WHERE {where_sql}"]
    if group_sql:
        parts.append(group_sql)
    if order_sql:
        parts.append(f"ORDER BY {order_sql}")
    parts.append(f"LIMIT {intent.limit}")
    return " ".join(parts), params


def run_query(metric_code: str, start: str | None = None, end: str | None = None,
              dimension: str | None = None, filters: dict | None = None,
              limit: int = 50) -> dict:
    """给看板、Agent 用的统一入口：构造意图 -> 生成 SQL -> 校验 -> 执行。"""
    metric = get_metric(metric_code)
    if not metric:
        raise ValueError(f"未知指标：{metric_code}")

    intent = Intent(
        question="", metric_code=metric_code, metric=metric,
        start=start, end=end, period_label="", dimension=dimension,
        filters=filters or {}, limit=limit,
    )
    sql, params = build_sql(intent)
    ok, safe_sql, reason = sqlguard.validate(sql)
    if not ok:
        raise ValueError(f"SQL 未通过校验：{reason}")

    started = time.perf_counter()
    rows = db.query(safe_sql, params, readonly=True)
    elapsed = int((time.perf_counter() - started) * 1000)

    value = None
    if rows and "metric_value" in rows[0]:
        value = rows[0]["metric_value"]
    return {"metric": metric, "sql": safe_sql, "rows": rows, "value": value, "elapsed_ms": elapsed}


# ---------------- 解释 --------------
def _round(metric: dict, value):
    if value is None:
        return None
    if metric["unit"] == "%":
        return round(value * 100, 2)
    if metric["unit"] == "元":
        return round(value, 2)
    return int(round(value))


def format_value(metric: dict, value) -> str:
    if value is None:
        return "暂无数据"
    if metric["unit"] == "%":
        return f"{value * 100:.2f}%"
    if metric["unit"] == "元":
        if abs(value) >= 100000:
            return f"{value / 10000:.2f} 万元"
        return f"{value:,.2f} 元"
    return f"{int(round(value)):,} {metric['unit']}"


def _previous_window(start: str, end: str) -> tuple[str, str]:
    from datetime import timedelta

    s, e = date.fromisoformat(start), date.fromisoformat(end)
    length = (e - s).days + 1
    prev_end = s - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length - 1)
    return prev_start.isoformat(), prev_end.isoformat()


def _period_value(metric: dict, intent: Intent, start: str | None, end: str | None):
    """按同一套筛选条件算另一个区间的值，用于环比。"""
    from ..deps import current_enterprise

    conditions, params = [], []
    if metric["base_where"]:
        conditions.append(f"({metric['base_where']})")
    enterprise_id = current_enterprise.get()
    if metric["table_name"] in ("sales_order", "sales_target"):
        if not enterprise_id:
            raise PermissionError("缺少企业范围，无法查询业务数据")
        conditions.append("enterprise_id = ?")
        params.append(enterprise_id)
    if start:
        conditions.append("order_date >= ?")
        params.append(start)
    if end:
        conditions.append("order_date <= ?")
        params.append(end)
    for column, value in intent.filters.items():
        conditions.append(f"{column} = ?")
        params.append(value)

    where_sql = " AND ".join(conditions) if conditions else "1 = 1"
    sql = f"SELECT {metric['expr']} AS metric_value FROM {metric['table_name']} WHERE {where_sql} LIMIT 1"
    row = db.query_one(sql, params, readonly=True)
    return row["metric_value"] if row else None


def rule_explain(intent: Intent, result: dict) -> str:
    metric, rows = result["metric"], result["rows"]
    if not rows:
        return f"{intent.period_label}没有查到{metric['name']}的数据，可能是筛选条件过窄，建议放宽时间范围再试。"

    if intent.dimension and intent.dimension != "month":
        top, bottom = rows[0], rows[-1]
        total_value = result.get("total")
        total = total_value if total_value not in (None, 0) else sum(float(r["metric_value"] or 0) for r in rows)

        # 比率类指标不能谈"贡献占比"，求和没有意义，改成最高/最低的说法
        is_ratio = metric["unit"] == "%" or metric["code"] in ("aov",)
        if is_ratio:
            text = (f"{intent.period_label}{metric['name']}整体为 {format_value(metric, total_value)}，"
                    f"按{DIMENSION_LABELS[intent.dimension]}看，{top['dim_value']}最高"
                    f"（{format_value(metric, top['metric_value'])}），"
                    f"{bottom['dim_value']}最低（{format_value(metric, bottom['metric_value'])}）。")
        else:
            share = float(top["metric_value"] or 0) / total if total else 0
            text = (f"{intent.period_label}{metric['name']}合计 {format_value(metric, total)}，"
                    f"按{DIMENSION_LABELS[intent.dimension]}拆分，{top['dim_value']}贡献最高，"
                    f"占 {share * 100:.1f}%。")
    elif intent.dimension == "month":
        first, last = rows[0], rows[-1]
        change = 0.0
        if float(first["metric_value"] or 0):
            change = (float(last["metric_value"] or 0) - float(first["metric_value"] or 0)) / float(first["metric_value"] or 0)
        verb = "升至" if change > 0 else ("降至" if change < 0 else "持平于")
        text = (f"{intent.period_label}共 {len(rows)} 个数据点，{metric['name']}从 {format_value(metric, first['metric_value'])}"
                f"{verb} {format_value(metric, last['metric_value'])}，首尾变化 {change * 100:+.1f}%。")
    else:
        prev_start, prev_end = _previous_window(intent.start, intent.end)
        prev = _period_value(metric, intent, prev_start, prev_end)
        text = f"{intent.period_label}{metric['name']}为 {format_value(metric, result['value'])}。"
        if prev:
            rate = (float(result["value"] or 0) - float(prev)) / float(prev)
            text += f"上一周期为 {format_value(metric, prev)}，环比 {rate * 100:+.1f}%。"
        else:
            text += "上一周期没有可比数据。"

    caliber = (metric["caliber"] or "").split("；")[0]
    text += f"口径说明：{caliber}。"
    return text


def explain(intent: Intent, result: dict, docs: list[dict] | None = None) -> tuple[str, bool]:
    """先用规则生成，模型可用时再润色；模型挂了直接返回规则文案。

    检索到的指标口径、字段说明会作为上下文塞进提示词，
    避免模型只看到结果数字、却按自己的理解乱解释口径。
    """
    base = rule_explain(intent, result)
    context = "\n".join(
        f"- {d.get('title', '')}：{str(d.get('text', ''))[:300]}" for d in (docs or [])[:3]
    ) or "（无额外资料）"

    if not llm.available:
        # 没有 key 也要让检索到的口径资料进入回答，否则 RAG 在默认交付环境里等于没接。
        # 只补一条最相关的口径出处，数字仍由确定性查询给出，不编造。
        if docs:
            top = docs[0]
            body = str(top.get("text", "")).strip()
            # 优先取真正的口径说明那一行，而不是"常见分析问题：..."这类标签行
            parts = [s for s in body.replace("\n", "。").split("。") if s.strip()]
            caliber_line = next((s for s in parts if "口径" in s), "")
            picked = caliber_line or (parts[0] if parts else "")
            detail = picked.strip(" ；;。")[:100]
            if detail:
                base += f"参考口径（《{top.get('title', '知识库')}》）：{detail}。"
        return base, False

    rows_preview = result["rows"][:10]
    prompt = (
        f"检索到的口径资料：\n{context}\n\n"
        f"用户问题：{intent.question}\n"
        f"识别出的指标：{metric_label(intent.metric)}，期间：{intent.period_label}，"
        f"维度：{DIMENSION_LABELS.get(intent.dimension, '无')}，筛选：{intent.filters}\n"
        f"查询结果（最多10行）：{rows_preview}\n"
        f"按规则生成的初稿：{base}\n"
        "请在此基础上写2-3句话的分析结论，口径以资料为准，不要重复数字堆砌，不要编造结果里没有的数据。"
    )
    text = llm.chat(EXPLAIN_SYSTEM, prompt, temperature=0.3, max_tokens=400)
    if not text:
        return base, False
    return text.strip(), True


_FENCE = re.compile(r"^```(?:sql)?\s*|```\s*$", re.I)


def llm_sql(question: str, metric: dict, docs: list[dict]) -> str | None:
    """可选路径：让模型直接写 SQL，失败就返回 None 交给模板兜底。"""
    if not (config.LLM_ENABLE_SQL and llm.available):
        return None
    schema = db.query("SELECT table_name, column_name, data_type, comment FROM data_dictionary"
                      " WHERE table_name IN ('sales_order', 'sales_target') ORDER BY id")
    context = "\n".join(f"{d['table_name']}.{d['column_name']}({d['data_type']})：{d['comment']}"
                        for d in schema)
    prompt = (
        f"可用表：sales_order（销售明细）、sales_target（月度目标），字段如下：\n{context}\n\n"
        f"指标口径资料：\n" + "\n".join(str(d.get("text", ""))[:300] for d in docs[:3]) + "\n\n"
        f"用户问题：{question}\n"
        "只输出一条 SELECT 语句。销售明细必须带 enterprise_id = ? 条件，不要写具体企业编号，"
        "参数由系统绑定；不要使用 markdown 代码块。"
    )
    text = llm.chat(SQL_SYSTEM, prompt, temperature=0.1, max_tokens=300)
    if not text:
        return None
    # 模型有时会套一层 ```sql 围栏，先剥掉再校验
    return _FENCE.sub("", text.strip()).strip() or None


def check_llm_sql(sql: str) -> tuple[bool, str, str]:
    """模型 SQL 的额外闸门：除了通用校验，还必须带企业占位符参数。"""
    ok, safe_sql, reason = sqlguard.validate(sql)
    if not ok:
        return False, safe_sql, reason
    lowered = safe_sql.lower()
    if "sales_order" in lowered or "sales_target" in lowered:
        if "enterprise_id" not in lowered:
            return False, safe_sql, "模型 SQL 缺少企业范围条件"
        if "?" not in safe_sql:
            return False, safe_sql, "模型 SQL 没有使用参数占位符绑定企业"
    if "metric_value" not in lowered:
        return False, safe_sql, "模型 SQL 没有按约定把结果列命名为 metric_value"
    return True, safe_sql, ""


