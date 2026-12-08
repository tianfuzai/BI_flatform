"""看板、指标、趋势、异常、问数历史等查询接口。"""

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import db
from ..deps import bind_enterprise, current_user, require_admin
from ..llm.client import llm
from ..services import anomaly_service, metric_service, query_service
from ..agent import registry
from ..agent import tools as _tools  # noqa: F401

router = APIRouter(prefix="/api", tags=["数据与分析"])

VALID_PERIODS = set(metric_service.PERIODS)
FILTER_LABELS = {"region": "区域", "channel": "渠道", "category": "品类"}


def _require_metric(code: str) -> dict:
    metric = query_service.get_metric(code)
    if not metric:
        raise HTTPException(status_code=404, detail=f"指标不存在：{code}")
    return metric


def _period(period: str) -> str:
    if period not in VALID_PERIODS:
        raise HTTPException(status_code=400, detail=f"不支持的统计期间：{period}")
    return period


def _filters(region: str = "", channel: str = "", category: str = "") -> dict:
    """看板筛选条件：只接受当前企业库里真实存在的取值。"""
    values = query_service.known_values()
    filters: dict = {}
    for key, value in (("region", region), ("channel", channel), ("category", category)):
        value = (value or "").strip()
        if not value:
            continue
        if len(value) > 20:
            raise HTTPException(status_code=400, detail=f"{FILTER_LABELS[key]}取值过长")
        if value not in values.get(key, []):
            raise HTTPException(status_code=400, detail=f"不存在的{FILTER_LABELS[key]}：{value}")
        filters[key] = value
    return filters


@router.get("/health")
def health():
    from ..config import DEMO_DATE
    from ..services import periods

    return {"status": "ok", "db": db.ping(), "llm": llm.status()["mode"],
            "demo_date": periods.demo_today().isoformat(),
            "demo_date_fixed": bool(DEMO_DATE)}


@router.get("/dashboard")
def dashboard(period: str = "current_month", region: str = "", channel: str = "", category: str = "",
              user: dict = Depends(current_user)):
    bind_enterprise(user)
    period = _period(period)
    filters = _filters(region, channel, category)
    return metric_service.dashboard(user_id=user["id"], period=period, filters=filters)


@router.get("/filters")
def filters(user: dict = Depends(current_user)):
    bind_enterprise(user)
    return metric_service.filter_options()


@router.get("/metrics")
def metrics(user: dict = Depends(current_user)):
    rows = query_service.load_metrics()
    return [
        {
            "code": m["code"], "name": m["name"], "category": m["category"],
            "unit": m["unit"], "definition": m["definition"], "formula": m["formula"],
            "caliber": m["caliber"], "aliases": m["aliases"], "dims": m["dims"],
        }
        for m in rows
    ]


@router.get("/metrics/{code}")
def metric_detail(code: str, user: dict = Depends(current_user)):
    return _require_metric(code)


@router.get("/trend")
def trend(metric_code: str = "gmv", months: int = Query(12, ge=3, le=24),
          user: dict = Depends(current_user)):
    _require_metric(metric_code)
    bind_enterprise(user)
    return metric_service.trend(metric_code, months)


@router.get("/breakdown")
def breakdown(metric_code: str = "gmv", dimension: str = "region",
              period: str = "current_month", region: str = "", channel: str = "", category: str = "",
              user: dict = Depends(current_user)):
    _require_metric(metric_code)
    if dimension not in query_service.DIMENSION_COLUMNS:
        raise HTTPException(status_code=400, detail=f"不支持的维度：{dimension}")
    period = _period(period)
    bind_enterprise(user)
    filters = _filters(region, channel, category)
    return metric_service.breakdown(metric_code, dimension, period, filters=filters)


@router.get("/anomalies")
def anomalies(metric_code: str = "gmv", months: int = Query(12, ge=3, le=24),
              user: dict = Depends(current_user)):
    _require_metric(metric_code)
    bind_enterprise(user)
    items = anomaly_service.scan(metric_code, months)
    return {"items": items, "summary": anomaly_service.highlight_text(items)}


@router.get("/schema")
def schema(user: dict = Depends(require_admin)):
    # 数据字典包含全部表和字段结构，只给管理员看，不向普通分析师暴露元数据
    rows = db.query("SELECT table_name, column_name, data_type, comment FROM data_dictionary ORDER BY id")
    tables: dict[str, list] = {}
    for row in rows:
        tables.setdefault(row["table_name"], []).append({
            "column": row["column_name"], "type": row["data_type"], "comment": row["comment"],
        })
    return {"tables": tables}


@router.get("/logs")
def logs(limit: int = Query(20, ge=1, le=100), user: dict = Depends(require_admin)):
    # 问数日志里有其他同事的问句，只给管理员看
    return db.query(
        "SELECT question, metric_code, row_count, elapsed_ms, status, created_at"
        " FROM query_log ORDER BY id DESC LIMIT ?", (limit,),
    )


@router.get("/history")
def history(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
            scope: str = "mine", user: dict = Depends(current_user)):
    """问数历史：普通账号只看自己的，管理员可以看全企业提问。"""
    conditions, params = [], []
    if not (scope == "all" and user["role"] == "admin"):
        conditions.append("user_id = ?")
        params.append(user["id"])
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    total = db.scalar(f"SELECT COUNT(*) FROM query_log {where}", params) or 0
    rows = db.query(
        "SELECT id, question, metric_code, row_count, elapsed_ms, status, created_at"
        f" FROM query_log {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [size, (page - 1) * size],
    )
    return {"total": total, "page": page, "size": size, "items": rows, "scope": scope}


@router.get("/history/{item_id}")
def history_detail(item_id: int, user: dict = Depends(current_user)):
    row = db.query_one(
        "SELECT id, user_id, question, metric_code, sql_text, row_count, elapsed_ms, status, created_at"
        " FROM query_log WHERE id = ?", (item_id,),
    )
    if not row:
        raise HTTPException(status_code=404, detail="记录不存在")
    if user["role"] != "admin" and int(row.get("user_id") or 0) != int(user["id"]):
        raise HTTPException(status_code=404, detail="记录不存在")
    return row


@router.get("/suggestions")
def suggestions(user: dict = Depends(current_user)):
    return {"items": query_service.suggested_questions()}


@router.get("/agent/tools")
def agent_tools(user: dict = Depends(current_user)):
    return {"items": registry.list_tools()}
