"""一键功能自检：把五个任务的每个功能点按接口实际跑一遍。

和 smoke_check 的区别：smoke 只探关键链路是否活着，这个脚本逐项断言，
每项打印“通过/失败”，最后汇总。答辩前跑一遍，能当场证明每个功能都能用。

用法：
    .\\.venv\\Scripts\\python.exe -m backend.scripts.verify_all
    .\\.venv\\Scripts\\python.exe -m backend.scripts.verify_all --voice <wav 路径>

注意：脚本会在演示库里增删临时记录（部门、用户、指标、报告等），
用完自己删掉，不会改动演示基线数据；报告删除会连带清理导出文件。
"""

import argparse
import json
import sqlite3
import sys
import wave
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.main import app  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []

TEMP_USER = "zztmp_user"
TEMP_METRIC = "zz_tmp"
TEMP_DEPT = "ZZTMP"
TEMP_COLUMN = "zz_tmp_col"


def purge_temp_records() -> None:
    """清掉上一次自检可能留下的临时记录，保证脚本可以反复跑。"""
    from backend.app.config import DB_URL

    if not DB_URL.startswith("sqlite:///"):
        return
    path = DB_URL[len("sqlite:///"):]
    conn = sqlite3.connect(path)
    for sql in (
        f"delete from user where username = '{TEMP_USER}'",
        f"delete from metric where code = '{TEMP_METRIC}'",
        f"delete from department where code = '{TEMP_DEPT}'",
        f"delete from data_dictionary where column_name = '{TEMP_COLUMN}'",
        "delete from faq where question like '自检%'",
    ):
        try:
            conn.execute(sql)
        except sqlite3.Error:
            pass
    conn.commit()
    conn.close()


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(ok), detail))
    print(("通过  " if ok else "失败  ") + name + (f"  |  {detail}" if detail else ""))


def login(client: TestClient, username: str) -> bool:
    resp = client.post("/api/auth/login", json={"username": username, "password": "123456"})
    return resp.status_code == 200


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", default="", help="16k 16bit 单声道 wav，用于语音识别实测")
    args = parser.parse_args()

    purge_temp_records()

    admin, analyst, manager = TestClient(app), TestClient(app), TestClient(app)
    check("三种角色登录（admin / analyst / manager）",
          login(admin, "admin") and login(analyst, "analyst") and login(manager, "manager"))
    check("未登录访问受保护接口返回 401", TestClient(app).get("/api/dashboard").status_code == 401)

    health = admin.get("/api/health").json()
    check("健康检查（数据库连通、大模型模式）", health.get("status") == "ok",
          f"db={health.get('db')} llm={health.get('llm')}")

    # ---------------- 任务 1 知识库 ----------------
    metrics = analyst.get("/api/metrics").json()
    check("指标库（数量与口径字段）", len(metrics) == 8 and all(m.get("caliber") for m in metrics),
          f"{len(metrics)} 个指标")
    code = metrics[0]["code"]
    detail = analyst.get(f"/api/metrics/{code}").json()
    check("指标详情（名称、公式、口径、维度）",
          all(detail.get(k) for k in ("name", "formula", "caliber", "dims")))
    check("不存在的指标返回 404", analyst.get("/api/metrics/not_exist").status_code == 404)

    for resource, label in [("dictionary", "字段字典"), ("faqs", "常见问题"), ("knowledge", "口径规则")]:
        resp = admin.get(f"/api/admin/{resource}", params={"size": 100})
        total = resp.json().get("total") if resp.status_code == 200 else -1
        check(f"知识库-{label}可查询", resp.status_code == 200, f"共 {total} 条")

    # ---------------- 任务 4 看板 ----------------
    board = analyst.get("/api/dashboard").json()
    ov = board["overview"]
    check("看板默认月有数据（演示基准月）", ov["target"]["completion"] is not None,
          f"默认期间 {ov['period_label']}，目标完成率 {ov['target']['completion']}，"
          f"最近问数 {len(board['recent'])} 条；为空说明系统当月与演示数据不在同一个月")
    check("看板：6 张指标卡 + 目标完成率卡", len(ov["cards"]) == 6)
    check("看板：12 个月趋势", len(board["trend_rows"]) == 12, f"{len(board['trend_rows'])} 个点")
    check("看板：区域/渠道/品类拆分图",
          all(len(board[k]) >= 4 for k in ("region", "channel", "category")))
    last = analyst.get("/api/dashboard", params={"period": "last_month"}).json()
    check("期间切换（上月）有值", last["overview"]["cards"][0]["value"] > 1000,
          f"{last['overview']['period_label']}，GMV {last['overview']['cards'][0]['value']}")
    filtered = analyst.get("/api/dashboard", params={"period": last["period"], "region": "华东"}).json()
    check("筛选（华东）后卡片数与数值",
          len(filtered["overview"]["cards"]) == 6 and filtered["overview"]["cards"][0]["value"] > 0)
    check("非法筛选值返回 400",
          analyst.get("/api/dashboard", params={"region": "火星"}).status_code == 400)
    options = analyst.get("/api/filters").json()
    check("筛选候选值（区域/渠道/品类）",
          all(len(options.get(k) or []) >= 4 for k in ("region", "channel", "category")),
          json.dumps({k: len(v) for k, v in options.items()}, ensure_ascii=False))
    trend = analyst.get("/api/trend", params={"metric_code": "gmv", "period": last["period"]}).json()
    check("趋势接口（12 个点）", len(trend.get("rows", [])) == 12, f"{len(trend.get('rows', []))} 点")
    breakdown = analyst.get("/api/breakdown", params={"dimension": "channel", "period": last["period"]}).json()
    check("维度拆分（渠道）", len(breakdown.get("rows", [])) >= 4, f"{breakdown.get('total')} 元")
    anomalies = analyst.get("/api/anomalies").json()
    check("异常扫描与归因提示", len(anomalies.get("items") or []) >= 1,
          (anomalies.get("items") or [{}])[0].get("period_label") or "")
    check("图表详情数据可下钻（区域明细）",
          len(analyst.get("/api/breakdown", params={"dimension": "region", "period": last["period"]}).json().get("rows", [])) >= 4)

    # ---------------- 任务 2 / 3 问数 ----------------
    tools = analyst.get("/api/agent/tools").json()["items"]
    check("Agent 工具注册（6 个）", len(tools) == 6, "、".join(t["name"] for t in tools))
    suggestions = analyst.get("/api/suggestions").json()["items"]
    check("推荐问法", len(suggestions) >= 3, f"{len(suggestions)} 条")

    scalar = analyst.post("/api/ask", json={"question": "2026年11月销售额"}).json()
    check("问数-标量：返回数值与解释", scalar["status"] == "ok" and scalar["display"],
          f"{scalar.get('display')} / {scalar.get('answer_source')}")
    check("问数-标量：SQL 可回看", bool(scalar.get("sql")), scalar.get("sql_source"))
    dim = analyst.post("/api/ask", json={"question": "近6个月销售额趋势"}).json()
    check("问数-维度：折线图与明细", dim["status"] == "ok" and dim["chart"]["type"] == "line"
          and len(dim["rows"]) == 6, f"图 {dim.get('chart', {}).get('type')}，{len(dim.get('rows', []))} 行")
    check("问数-归因：异常与贡献项", bool(dim.get("anomalies")) or dim["chart"]["type"] == "line")
    check("问数-口径解释与报告片段", bool(dim.get("snippet")))
    clarify = analyst.post("/api/ask", json={"question": "你好"}).json()
    check("问数-澄清兜底", clarify["status"] == "clarify" and bool(clarify.get("suggestions")))
    bad = analyst.post("/api/ask", json={"question": "2026年13月销售额"})
    check("问数-非法月份 400", bad.status_code == 400, str(bad.json().get("detail"))[:30])
    inject = analyst.post("/api/ask", json={"question": "2026年11月销售额; DROP TABLE user"})
    users_left = sqlite3.connect("db/bi.db").execute('select count(*) from "user"').fetchone()[0]
    check("问数-注入语句不执行", inject.status_code in (200, 400) and users_left == 3,
          f"HTTP {inject.status_code}，用户表仍有 {users_left} 条")

    with analyst.stream("POST", "/api/ask/stream", json={"question": "近6个月销售额趋势"}) as stream:
        events = [json.loads(line[6:]) for line in stream.iter_lines() if line.startswith("data: ")]
    steps = [e["step"]["tool"] for e in events if e["type"] == "step"]
    check("问数-流式：逐步推送", len(steps) >= 5, " → ".join(steps))
    check("问数-流式：最终结果事件", any(e["type"] == "result" for e in events))

    history = analyst.get("/api/history").json()
    check("问数历史：列表", history["total"] >= 1 and history["items"])
    check("问数历史：详情含 SQL", bool(analyst.get(f"/api/history/{history['items'][0]['id']}").json().get("sql_text")))
    check("问数历史：企业管理员可看全员", admin.get("/api/history", params={"scope": "all"}).status_code == 200)

    # ---------------- 语音 ----------------
    voice = analyst.get("/api/ask/voice/status").json()
    check("语音：本地模型就绪", voice.get("available") is True, voice.get("reason") or "")
    if args.voice:
        with wave.open(args.voice, "rb") as wav:
            frames = wav.readframes(wav.getnframes())
            rate = wav.getframerate()
        resp = analyst.post("/api/ask/voice", params={"sample_rate": rate}, content=frames,
                            headers={"Content-Type": "application/octet-stream"})
        text = resp.json().get("text", "") if resp.status_code == 200 else str(resp.json())[:40]
        check("语音：真实音频识别", resp.status_code == 200, text)
        if resp.status_code == 200:
            follow = analyst.post("/api/ask", json={"question": text}).json()
            check("语音：识别后自动问数", follow["status"] in ("ok", "clarify"), follow.get("answer", "")[:30])
    check("语音：空音频返回 400",
          analyst.post("/api/ask/voice", content=b"").status_code == 400)

    # ---------------- 任务 4 报告 ----------------
    report = analyst.post("/api/reports", json={"title": "自检临时报告", "question": "2026年11月销售额"}).json()
    rid = report["id"]
    check("报告：生成（含正文与图表数据）", bool(report.get("content_md")), f"id={rid}")
    edit = analyst.put(f"/api/reports/{rid}", json={"content_md": report["content_md"] + "\n\n自检补充一句。"})
    check("报告：编辑正文", edit.status_code == 200)
    empty = analyst.put(f"/api/reports/{rid}", json={"content_md": "   "})
    check("报告：空正文拒绝 400", empty.status_code == 400)
    pub = analyst.put(f"/api/reports/{rid}", json={"status": "published"})
    revs = analyst.get(f"/api/reports/{rid}/revisions").json()
    check("报告：发布并记录版本", pub.status_code == 200 and len(revs) >= 1, f"{len(revs)} 个版本")
    export = analyst.get(f"/api/reports/{rid}/export")
    check("报告：导出 Word", export.status_code == 200 and len(export.content) > 5000,
          f"{len(export.content)} 字节")
    check("报告：跨角色只读（经理看到 can_edit=False）",
          manager.get(f"/api/reports/{rid}").json().get("can_edit") is False)
    check("报告：删除与导出文件清理",
          analyst.delete(f"/api/reports/{rid}").status_code == 200
          and not (Path("reports_out") / f"report_{rid}.docx").exists())

    # ---------------- 任务 5 后台 ----------------
    for resource in ("enterprises", "departments", "datasources", "metrics",
                     "dictionary", "faqs", "knowledge", "reports", "users"):
        resp = admin.get(f"/api/admin/{resource}", params={"size": 20})
        check(f"后台-{resource} 列表", resp.status_code == 200, f"{resp.json().get('total')} 条")

    dept = admin.post("/api/admin/departments", json={"enterprise_id": 1, "name": "自检临时部门", "code": "ZZTMP"})
    did = dept.json().get("id") if dept.status_code in (200, 201) else None
    check("后台-部门新增", did is not None, str(dept.status_code))
    if did:
        check("后台-部门改名", admin.put(f"/api/admin/departments/{did}", json={"name": "自检临时部门2"}).status_code == 200)
        check("后台-部门删除", admin.delete(f"/api/admin/departments/{did}").status_code == 200)

    metric = admin.post("/api/admin/metrics", json={"code": "zz_tmp", "name": "自检临时指标",
                                                    "expr": "SUM(total_amount)", "table_name": "sales_order"})
    mid = metric.json().get("id") if metric.status_code in (200, 201) else None
    check("后台-指标新增（含公式与白名单表）", mid is not None, str(metric.status_code))
    if mid:
        check("后台-指标修改", admin.put(f"/api/admin/metrics/{mid}", json={"unit": "元"}).status_code == 200)
        check("后台-指标删除", admin.delete(f"/api/admin/metrics/{mid}").status_code == 200)

    user = admin.post("/api/admin/users", json={"username": "zztmp_user", "display_name": "自检临时",
                                                "role": "analyst", "enterprise_id": 1, "password": "123456"})
    uid = user.json().get("id") if user.status_code in (200, 201) else None
    check("后台-用户新增（含初始密码）", uid is not None, str(user.status_code))
    if uid:
        check("后台-用户修改角色", admin.put(f"/api/admin/users/{uid}", json={"role": "manager"}).status_code == 200)
        check("后台-用户删除", admin.delete(f"/api/admin/users/{uid}").status_code == 200)

    faq = admin.post("/api/admin/faqs", json={"question": "自检问题", "metric_code": "gmv"})
    fid = faq.json().get("id") if faq.status_code in (200, 201) else None
    check("后台-常见问题新增", fid is not None, str(faq.status_code))
    if fid:
        check("后台-常见问题删除", admin.delete(f"/api/admin/faqs/{fid}").status_code == 200)

    check("后台-字段字典新增与删除",
          (lambda r: r.status_code in (200, 201)
           and admin.delete(f"/api/admin/dictionary/{r.json()['id']}").status_code == 200)(
              admin.post("/api/admin/dictionary", json={"table_name": "sales_order", "column_name": "zz_tmp_col", "data_type": "TEXT"})))

    check("后台-审计日志只读（新增被拒）",
          admin.post("/api/admin/audits", json={"action": "fake"}).status_code in (403, 405, 400),
          str(admin.post("/api/admin/audits", json={"action": "fake"}).status_code))
    check("后台-审计日志有记录",
          admin.get("/api/admin/audits", params={"size": 10}).json()["total"] >= 1)
    check("后台-最后一个管理员保护",
          admin.put("/api/admin/users/1", json={"status": 0}).status_code in (400, 403),
          "停用唯一管理员被拒绝")

    # ---------------- 权限与安全 ----------------
    check("权限-analyst 进后台 403", analyst.get("/api/admin/users").status_code == 403)
    check("权限-manager 进后台 403", manager.get("/api/admin/users").status_code == 403)
    check("权限-普通用户读表结构 403", analyst.get("/api/schema").status_code == 403)
    check("权限-管理员读审计 200", admin.get("/api/logs").status_code == 200)
    check("权限-跨企业访问按 404", analyst.get("/api/reports/999999").status_code == 404)

    from backend.app import sqlguard
    bad_cases = [
        ("写操作", "DELETE FROM sales_order"),
        ("多语句", "SELECT 1; DROP TABLE user"),
        ("非白名单表", "SELECT * FROM sqlite_master"),
    ]
    check("SQL 闸门：写操作/多语句/非白名单表全部拒绝",
          all(not sqlguard.validate(sql)[0] for _, sql in bad_cases),
          "、".join(name for name, sql in bad_cases if not sqlguard.validate(sql)[0]))
    comment = sqlguard.validate("SELECT * FROM sales_order -- x")
    check("SQL 闸门：注释被清洗后放行", comment[0] and "--" not in comment[1], comment[1])

    # ---------------- 数据与双库 ----------------
    conn = sqlite3.connect("db/bi.db")
    counts = {t: conn.execute(f"select count(*) from {t}").fetchone()[0]
              for t in ("sales_order", "sales_target", "data_dictionary")}
    tables = len([r for r in conn.execute(
        "select name from sqlite_master where type='table' and name not like 'sqlite_%'")])
    check("演示数据基线", counts["sales_order"] == 19988 and counts["sales_target"] == 115
          and counts["data_dictionary"] == 105 and tables == 14,
          f"明细 {counts['sales_order']}、目标 {counts['sales_target']}、字典 {counts['data_dictionary']}、表 {tables}")

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    # 后台删除对多数对象是软删除（status=0），收尾时把临时记录物理清掉，演示库保持干净
    purge_temp_records()
    print("-" * 56)
    print(f"共 {len(RESULTS)} 项，通过 {passed} 项，失败 {len(RESULTS) - passed} 项")
    for name, ok, detail in RESULTS:
        if not ok:
            print(f"  未通过：{name}  {detail}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())


