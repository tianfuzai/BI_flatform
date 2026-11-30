"""线上冒烟脚本：对已启动的服务跑一遍任务1/3/4的关键接口。

用法：python -m backend.scripts.smoke_check [base_url]
默认 http://127.0.0.1:8000，账号 admin/123456。
"""

import sys

import httpx


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    client = httpx.Client(base_url=base, timeout=60)

    login = client.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    print("登录:", login.status_code)
    assert login.status_code == 200

    dashboard = client.get("/api/dashboard", params={"period": "current_month", "region": "华东"}).json()
    print("筛选看板: 卡片", len(dashboard["overview"]["cards"]), "目标完成率", dashboard["overview"]["target"]["completion"])
    assert len(dashboard["overview"]["cards"]) == 6
    assert dashboard["filters"] == {"region": "华东"}

    options = client.get("/api/filters").json()
    print("筛选候选:", {key: len(value) for key, value in options.items()})
    assert all(options.values())

    answer = client.post("/api/ask", json={"question": "近6个月销售额趋势"}).json()
    tools = [step["tool"] for step in answer["trace"]]
    print("问数:", answer["status"], "明细", len(answer["rows"]), "片段", bool(answer["snippet"]))
    print("工具链:", " -> ".join(tools))
    assert answer["status"] == "ok" and answer["snippet"]
    assert {"metric_calc", "report_snippet"} <= set(tools)

    history = client.get("/api/history", params={"scope": "all", "size": 3}).json()
    print("问数历史:", history["total"], "条，当前页", len(history["items"]))
    assert history["total"] >= 1

    with client.stream("POST", "/api/ask/stream", json={"question": "本月销售额"}) as response:
        print("流式接口:", response.status_code, response.headers.get("content-type"))
        body = "".join(response.iter_text())
    print("SSE 字节:", len(body), "含结果事件:", '"type": "result"' in body)
    assert response.status_code == 200 and '"type": "result"' in body

    page = client.get("/history")
    print("问数历史页:", page.status_code, "标题命中:", "问数历史" in page.text)
    assert page.status_code == 200

    # 语音：只查模型是否就绪，不上传音频（冒烟不该依赖本机麦克风或大文件）
    voice = client.get("/api/ask/voice/status")
    payload = voice.json()
    print("本地语音:", payload["available"], payload["reason"])
    assert voice.status_code == 200 and payload["sample_rate"] == 16000

    print("冒烟通过")


if __name__ == "__main__":
    main()
