"""生成《05 系统构架设计说明书》。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import (AUTHOR, DEPT, PROJECT, TODAY, bullets, caption, fill_cover,
                    h1, h2, open_template, p, reset_body, table)

OUT = Path(r"D:\PythonProject2\BI_flatform\docs\提交材料\05.系统构架设计说明书.docx")


def build():
    doc = open_template("5.系统构架设计说明书")
    fill_cover(doc, "软件系统构架设计说明书", "005")
    reset_body(doc)

    h1(doc, "1 简介")

    h2(doc, "1.1 目的")
    p(doc, "本文说明智能BI数据洞察与报告生成平台的总体构架，包括分层方式、模块划分、"
           "关键流程和部署形态。写作目的是让开发成员在编码前对模块边界有共同理解，"
           "也让评审老师能对照代码快速定位每个功能点落在哪个文件里。")

    h2(doc, "1.2 范围")
    p(doc, "覆盖五个任务对应的全部模块：指标与数据字典知识库、自然语言问数、分析Agent、"
           "BI前端和后台管理端。不涉及移动端、多租户计费和第三方数据同步。"
           "数据库同时支持SQLite和MySQL，本文以SQLite演示环境为主，MySQL只说明差异点。")

    h2(doc, "1.3 定义、缩略语")
    table(doc, ["缩写", "全称", "说明"], [
        ["BI", "Business Intelligence", "商业智能，指把业务数据加工成指标、图表和结论"],
        ["RAG", "Retrieval-Augmented Generation", "检索增强生成，先查知识库再让模型回答"],
        ["SSE", "Server-Sent Events", "服务器单向推送，本项目用它逐步返回分析过程"],
        ["KPI", "Key Performance Indicator", "关键指标，如销售额、客单价、毛利率"],
        ["Agent", "智能体", "按固定顺序调用多个工具的编排器"],
        ["ASR", "Automatic Speech Recognition", "语音识别，本项目用本地Vosk模型"],
        ["ORM", "Object Relational Mapping", "对象关系映射，本项目未用，直接写参数化SQL"],
    ], widths=[2.2, 5.2, 8.2])

    h2(doc, "1.4 参考资料")
    bullets(doc, [
        "《智能BI数据洞察与报告生成平台》综合实训任务书",
        "《综合实训项目提交材料说明》",
        "项目README.md（安装、接口、测试与已知边界）",
        "FastAPI 0.115 官方文档、Jinja2 3.1 文档",
    ])

    h2(doc, "1.5 概述")
    p(doc, "平台采用“浏览器页面 + 单体后端 + 本地数据库”的结构。后端用 FastAPI 提供"
           "JSON 接口和 SSE 流式接口，页面用 Jinja2 服务端渲染，交互逻辑用原生 JavaScript 写在"
           "static/js 下，图表由自己写的 Canvas 渲染函数绘制，没有引入前端框架和图表库。"
           "这样做的原因有三个：一是四周时间要先把五个任务的功能点做全，框架带来的构建链"
           "会增加联调成本；二是答辩现场只需要一条命令启动，不依赖 Node 环境；三是图表交互"
           "（点击柱子联动筛选）自己写反而更容易控制。")
    p(doc, "智能部分分成两条路径。默认路径是规则解析：把问题里的指标、时间、维度、筛选词"
           "抽出来，用模板拼出参数化 SQL，结果稳定、可测试。可选路径是大模型：配置 API Key 后"
           "让模型生成 SQL 或写分析结论，生成的 SQL 必须先过校验器，不通过就退回模板。"
           "两条路径共用同一套查询、计算、出图和报告片段工具，所以演示时即使没有网络也不影响"
           "主流程。")

    h1(doc, "2 构架表示方式")
    p(doc, "本文用四种视图描述系统：用例视图说明角色怎么用，逻辑视图说明代码怎么分层，"
           "部署视图说明跑在哪台机器上，接口视图说明前后端怎么约定。开发视图不单独展开，"
           "目录结构在逻辑视图的层次表中给出。")

    h1(doc, "3 构架目标和约束")
    p(doc, "设计时确定了五个目标。")
    bullets(doc, [
        "功能覆盖：任务书的五个任务都要有可演示的入口，不能只做后端接口不接页面。",
        "可解释：每次问数都要能看到用了哪些工具、生成了什么SQL、口径是什么，方便答辩追问。",
        "可测试：核心逻辑放在 services 层，接口层只做参数校验和权限，测试可以绕开浏览器直接跑。",
        "可降级：没有大模型、没有外网、没有麦克风时，系统仍能完成主要流程并向用户说明原因。",
        "可迁移：SQLite 和 MySQL 共用一套业务代码，只改连接串和少量方言差异。",
    ])
    p(doc, "约束主要来自课程安排和演示环境：开发周期四周，小组成员课业并行；演示机器是普通"
           "笔记本，没有独立显卡，不能部署本地大语言模型；答辩教室网络情况不确定，所以外部"
           "依赖必须可关闭；浏览器以 Chrome 和 Edge 为主，不保证 Safari 和 Firefox。")

    h1(doc, "4 关键用例视图")

    h2(doc, "4.1 用户登录与会话")
    p(doc, "用户在登录页输入账号密码，后端校验 PBKDF2 哈希，签发 HMAC 签名的会话令牌写入"
           "HttpOnly Cookie，同时把 token_version 和 enterprise_id 带进会话。后续每个请求由"
           "deps.current_user 解出用户，再把企业范围绑定到当前线程。密码连续错五次锁一分钟，"
           "管理员重置密码或停用账号会让旧令牌立即失效。涉及 auth.py、security.py、deps.py。")

    h2(doc, "4.2 自然语言问数")
    p(doc, "用户在问数页输入一句话，前端向 /api/ask/stream 发起请求。后端先做时间和长度校验，"
           "再进入 Agent 编排：rag_retrieve 从知识库取指标口径和字段说明，sql_query 生成并执行"
           "参数化查询，metric_calc 把结果转成带单位的展示值，chart_gen 决定图表类型，"
           "anomaly_detect 检查近十二个月是否有异常并给出三层归因，report_snippet 拼出一段"
           "可直接放进报告的文字。每一步通过 SSE 推给前端，最后推完整结果。涉及 ask.py、"
           "orchestrator.py、tools.py、query_service.py。")

    h2(doc, "4.3 指标看板与筛选联动")
    p(doc, "看板页加载时请求 /api/dashboard，一次取回指标卡、趋势、区域、渠道、品类分布、"
           "异常、最近问数和筛选项。用户切换时间范围或区域、渠道、品类后，前端重新请求并"
           "替换整块内容；点击柱状图、饼图或折线点时，把图形对应的维度值写进筛选条件再刷新，"
           "这就是图表联动。筛选值只接受当前企业数据里真实存在的值，非法值返回 400。"
           "涉及 dashboard.py、metric_service.py。")

    h2(doc, "4.4 分析报告生成与版本")
    p(doc, "用户在报告页选择问题生成报告，后端复用问数链路拿到结论和片段，拼成 Markdown 正文，"
           "按模板导出 docx。报告支持编辑标题、正文和发布状态，正文真正发生变化时才写一条"
           "report_revision 快照，历史版本可以查看并恢复到编辑器。只有作者和管理员能改，"
           "同企业其他成员只读。涉及 reports.py、report_service.py。")

    h2(doc, "4.5 后台对象维护")
    p(doc, "管理员在后台维护企业、部门、数据源、业务指标、字段字典、常见问题、口径规则、"
           "报告和用户九类对象，审计日志只读。九类对象共用一套通用增删改查，字段白名单写在"
           "admin.py 的 RESOURCES 里，避免为每张表重复写接口。字段字典按“表名+字段名”唯一，"
           "常见问题关联的指标必须存在，改动后刷新检索缓存。")

    h2(doc, "4.6 本地语音问数")
    p(doc, "用户点击语音按钮后，前端用 getUserMedia 拿麦克风，AudioContext 按 16kHz 采样，"
           "把 Float32 转成 16 位单声道 PCM，再点一次结束并上传到 /api/ask/voice。后端用"
           "Vosk 中文小模型离线识别，把“二零二六年十一月”这类中文数字归一化后返回文本，"
           "前端填进输入框并自动提交。模型缺失时接口返回 503，前端自动改用浏览器 Web Speech；"
           "两者都不可用时提示用户打字。涉及 asr_service.py 和 ask.js。")

    h1(doc, "5 层次结构")
    p(doc, "代码按职责分六层，依赖方向从上到下，下层不反向引用上层。")
    table(doc, ["层次", "目录", "职责", "典型文件"], [
        ["页面层", "backend/frontend/templates", "服务端渲染页面骨架，只放结构和占位", "dashboard.html、ask.html"],
        ["交互层", "backend/frontend/static", "请求接口、渲染结果、图表绘制、语音录制", "dashboard.js、ask.js、chart.js"],
        ["接口层", "backend/app/routers", "路由、参数校验、权限依赖、状态码", "ask.py、dashboard.py、admin.py"],
        ["服务层", "backend/app/services", "问题解析、指标计算、异常归因、报告、语音识别", "query_service.py、metric_service.py"],
        ["Agent层", "backend/app/agent", "编排工具链，维护同步与流式两种执行方式", "orchestrator.py、tools.py"],
        ["数据层", "backend/app/db.py、db/schema.sql", "连接管理、占位符适配、建表脚本、种子数据", "db.py、init_db.py"],
    ], widths=[2.0, 4.6, 5.6, 4.2], font_size=8.5)
    caption(doc, "表 5-1 分层结构与职责")

    h1(doc, "6 逻辑视图")

    h2(doc, "6.1 概述")
    p(doc, "一次完整的问数会穿过全部六层。以“近6个月销售额趋势”为例：ask.js 把问题 POST 到"
           "/api/ask/stream；ask.py 校验后调用 orchestrator.ask_stream；编排器依次调用工具；"
           "query_service 解析出指标 gmv、期间近六个月、维度 month，生成带 enterprise_id 和"
           "占位符的 SQL；db.py 执行查询；metric_service 把金额换算成万元；chart_gen 返回折线图"
           "规格；anomaly_service 计算近十二个月的环比和归因；report_snippet 输出一段话。"
           "所有中间结果通过队列转成 SSE 事件，前端逐条渲染。")

    h2(doc, "6.2 接口层")
    p(doc, "接口层只做三件事：解析请求、调用依赖做权限判断、把服务层异常翻译成 HTTP 状态码。"
           "所有写接口都要求 Origin 与 Host 一致，请求体上限 1MB；所有查询接口在进入服务层前"
           "调用 deps.bind_enterprise，把企业范围绑定到当前线程，避免服务层忘记加企业条件。")

    h2(doc, "6.3 服务层")
    p(doc, "服务层是测试的主要对象，不依赖 FastAPI 的请求对象。query_service 负责问题解析和"
           "SQL 生成，内置 20 条标准问题的回归语料；metric_service 负责指标口径、期间窗口和"
           "筛选；anomaly_service 负责异常判定与区域、渠道、品类三层归因；report_service 负责"
           "报告正文、版本和导出；asr_service 负责本地语音模型加载和识别。")

    h2(doc, "6.4 Agent 层")
    p(doc, "Agent 用固定顺序而不是自由规划。固定的好处是每一步都能预测、能测试、能在页面上"
           "解释；代价是遇到复合问题需要拆成多次提问。工具定义在 tools.py，统一返回字典，"
           "包含 ok、elapsed_ms 和业务字段；任何一个工具抛异常都会被捕获成 ok=False，"
           "错误信息只写日志，前端只看到“工具执行失败”，不暴露 SQL 和表名。流式版本用子线程"
           "跑编排、主线程读队列，子线程里重新绑定企业范围，避免上下文丢失。")

    h2(doc, "6.5 数据访问层")
    p(doc, "db.py 统一封装连接和查询。SQLite 用 check_same_thread=False，并对查询连接挂"
           "authorizer，只允许 SELECT 和白名单表；MySQL 用 pymysql，通过占位符替换把 ? 转成 %s，"
           "并设置 socket 读超时。schema.sql 和 schema_mysql.sql 保持字段一致，共十四张表，"
           "其中 faq、knowledge_rule、report_revision 是知识库和版本功能新增的。")

    h2(doc, "6.6 前端层")
    p(doc, "页面不引入构建工具，每个页面一个 js 文件，公共函数放在 base.html 引入的 app.js 里。"
           "图表用 Canvas 手绘，renderChart(container, spec, options) 接受 onSelect 回调，"
           "柱、饼、折线点都可以点击并触发筛选。所有动态内容先 escapeHtml 再插入，避免把"
           "模型返回的文本当 HTML 执行。")

    h1(doc, "7 部署视图")
    p(doc, "演示环境是单机部署，浏览器和后端在同一台笔记本上。正式使用时可以把后端放到"
           "实验室服务器，数据库换成 MySQL，前端仍然是浏览器访问同一地址。")
    table(doc, ["项目", "演示环境", "说明"], [
        ["操作系统", "Windows 10/11", "开发机与答辩机一致，路径不要带空格"],
        ["运行时", "Python 3.11", "3.10 及以上均可，虚拟环境放在项目内 .venv"],
        ["Web 服务", "uvicorn 单进程", "监听 127.0.0.1:8000，不开放外网"],
        ["数据库", "SQLite 3（db/bi.db）", "随项目携带，两万行演示数据；可切 MySQL 8.0"],
        ["浏览器", "Chrome / Edge 最新版", "Canvas 图表和麦克风权限在这两个浏览器上验证过"],
        ["外部依赖", "无（默认）", "大模型和云端语音都可关闭，本地语音模型离线运行"],
    ], widths=[3.0, 5.4, 8.2])
    caption(doc, "表 7-1 部署环境")
    p(doc, "启动顺序是：安装 requirements.txt 依赖，执行 init_db 建库灌数据，运行 run.py，"
           "浏览器打开 127.0.0.1:8000。数据库文件不存在时会自动建表，但演示数据需要 init_db 生成。")

    h1(doc, "8 接口设计")
    p(doc, "前后端统一用 JSON，鉴权靠 Cookie，失败时返回 {detail: \"原因\"}。列表接口统一返回"
           "items 和 total，分页参数 page 从 1 开始、size 最大 100。流式接口返回 text/event-stream，"
           "每条事件是 data: {json} 加两个换行，事件类型分 step、result、error 三种。")
    table(doc, ["分组", "接口", "说明"], [
        ["认证", "POST /api/auth/login、/api/auth/logout", "登录、退出，写会话 Cookie"],
        ["看板", "GET /api/dashboard、/api/filters、/api/trend、/api/breakdown", "看板聚合数据与筛选项"],
        ["问数", "POST /api/ask、/api/ask/stream", "同步问数与 SSE 流式问数"],
        ["语音", "GET /api/ask/voice/status、POST /api/ask/voice", "本地模型状态与 PCM 转文字"],
        ["历史", "GET /api/history、/api/history/{id}", "问数历史分页与详情，scope=all 仅管理员"],
        ["报告", "GET/POST /api/reports、GET/PUT/DELETE /api/reports/{id}", "生成、编辑、版本、导出"],
        ["后台", "GET/POST/PUT/DELETE /api/admin/{resource}", "九类对象维护，审计日志只读"],
        ["运维", "GET /api/health", "健康检查，返回数据库与模型状态"],
    ], widths=[2.2, 7.6, 7.2], font_size=8.5)
    caption(doc, "表 8-1 主要接口分组")
    p(doc, "接口文档默认关闭，需要时设置 BI_ENABLE_DOCS=1 再访问 /docs。这样处理是因为演示"
           "环境会把地址投到屏幕上，不希望把全部接口结构直接暴露出去。")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT))
    print("saved", OUT)


if __name__ == "__main__":
    build()
