"""生成《09 项目例会纪要》和《10 项目开发总结报告》。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import (PROJECT, TODAY, caption, clear_all, fill_cover, open_template,
                    p, table)
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

OUT_DIR = Path(r"D:\PythonProject2\BI_flatform\docs\提交材料")


def _title(doc, text: str, size: int = 20) -> None:
    para = doc.add_paragraph()
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(size)
    run.font.name = "黑体"


def _sec(doc, text: str, size: int = 14):
    para = doc.add_paragraph()
    fmt = para.paragraph_format
    fmt.space_before = Pt(12)
    fmt.space_after = Pt(6)
    run = para.add_run(text)
    run.bold = True
    run.font.size = Pt(size)
    run.font.name = "黑体"
    return para


def _sub(doc, text: str):
    return _sec(doc, text, size=12)


MEETINGS = [
    {
        "no": "第一次",
        "date": "2026-11-03",
        "place": "图书馆研讨室 302",
        "host": "项目经理",
        "topics": [
            "逐条读任务书，确认五个任务的验收点",
            "确定技术选型和目录结构",
            "分配第一周任务",
        ],
        "decisions": [
            "后端定 Python 3.11 + FastAPI，前端用 Jinja2 模板加原生 JavaScript，不引入构建工具",
            "数据库演示用 SQLite，同时准备 MySQL 建表脚本，保证两边字段一致",
            "看板、问数、报告三条主链路优先，后台维护放第三周",
        ],
        "todo": [
            ["需求规约初稿", "项目经理", "11-05", "完成"],
            ["数据库设计与建表脚本", "开发 A", "11-06", "完成"],
            ["页面原型与配色", "开发 B", "11-06", "完成"],
            ["搭建工程骨架", "开发 A", "11-07", "完成"],
        ],
    },
    {
        "no": "第二次",
        "date": "2026-11-10",
        "place": "线上会议",
        "host": "项目经理",
        "topics": [
            "检查第一周产出",
            "联调登录、看板、问数主链路",
            "讨论问数结果的展示结构",
        ],
        "decisions": [
            "问数结果统一为结论、图表、明细、报告片段、执行过程五块",
            "所有指标必须带统计区间和口径说明，避免业务人员误解",
            "接口统一返回 items 和 total，错误统一用 detail 字段",
        ],
        "todo": [
            ["补问数澄清与兜底", "开发 A", "11-12", "完成"],
            ["看板筛选联动", "开发 B", "11-12", "完成"],
            ["接口用例", "测试", "11-13", "完成"],
            ["第一次接口联调记录", "项目经理", "11-11", "完成"],
        ],
    },
    {
        "no": "第三次",
        "date": "2026-11-17",
        "place": "图书馆研讨室 302",
        "host": "项目经理",
        "topics": [
            "语音方案评审",
            "分析 Agent 的工具链设计",
            "报告版本与权限",
        ],
        "decisions": [
            "浏览器语音识别依赖外网，答辩现场不可控，改为本地 Vosk 模型识别，浏览器识别作为兜底",
            "Agent 工具链固定为解析、取数、校验、计算、绘图、归因六步，每步通过流式事件反馈",
            "报告只有作者和管理员能改，同企业其他成员只读，正文变化才记版本",
        ],
        "todo": [
            ["接入本地语音识别", "开发 B", "11-20", "完成"],
            ["Agent 流式与归因", "开发 A", "11-20", "完成"],
            ["报告编辑与历史版本", "开发 B", "11-21", "完成"],
            ["准备语音测试音频", "测试", "11-19", "完成"],
        ],
    },
    {
        "no": "第四次",
        "date": "2026-11-24",
        "place": "线上会议",
        "host": "项目经理",
        "topics": [
            "功能封版检查",
            "回归测试结果",
            "答辩分工与材料清单",
        ],
        "decisions": [
            "功能冻结，只修缺陷不加功能",
            "SQLite 与 MySQL 两套库都要跑通全量用例",
            "答辩按目标、一条完整用户流程、实现说明、一个技术难点、成员分工五段讲",
        ],
        "todo": [
            ["双库全量回归", "测试", "11-27", "完成"],
            ["十二份提交文档与实习报告", "项目经理", "11-30", "进行中"],
            ["演示脚本与彩排", "全体", "12-01", "进行中"],
            ["源码包整理", "配置管理员", "12-01", "进行中"],
        ],
    },
]


def build_meeting():
    doc = open_template("9.项目例会纪要")
    fill_cover(doc, "项目例会纪要", "009")
    clear_all(doc)

    _title(doc, "项目例会纪要")
    p(doc, f"项目名称：{PROJECT}", indent=False)

    for item in MEETINGS:
        _sec(doc, f"{item['no']}例会（{item['date']}）")
        table(doc, ["项目", "内容"], [
            ["会议时间", item["date"] + " 19:00-20:30"],
            ["会议地点", item["place"]],
            ["主持人", item["host"]],
            ["记录人", "配置管理员"],
            ["参会人员", "项目经理、开发成员 A、开发成员 B、测试工程师"],
        ], widths=[3.2, 12.2], font_size=9)

        _sub(doc, "一、会议议题")
        for index, topic in enumerate(item["topics"], start=1):
            p(doc, f"{index}. {topic}", indent=False)

        _sub(doc, "二、会议结论")
        for index, decision in enumerate(item["decisions"], start=1):
            p(doc, f"{index}. {decision}", indent=False)

        _sub(doc, "三、待办事项")
        table(doc, ["序号", "事项", "负责人", "截止日期", "状态"], [
            [str(i), name, owner, due, status]
            for i, (name, owner, due, status) in enumerate(item["todo"], start=1)
        ], widths=[1.6, 7.4, 3.0, 2.4, 1.8], font_size=9)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DIR / "09.项目例会纪要.docx"))
    print("saved 09")


def build_summary():
    doc = open_template("10.项目开发总结报告")
    fill_cover(doc, "项目开发总结报告", "010")
    clear_all(doc)

    _title(doc, "项目开发总结报告")
    p(doc, f"项目名称：{PROJECT}　　版本：V1.0", indent=False)
    p(doc, f"总结日期：{TODAY}", indent=False)

    _sec(doc, "一、项目概况")
    p(doc, "本项目是软件工程综合实训的小组作业，目标是做一个面向企业内部经营分析的 BI 平台，"
           "让业务人员自己看板、自己用中文提问，并把结论直接整理成报告。"
           "系统采用前后端一体的轻量架构，后端 Python 3.11 + FastAPI，前端 Jinja2 模板加原生 JavaScript，"
           "演示环境用 SQLite 单文件数据库，同时提供 MySQL 8.0 建表脚本。"
           "开发周期四周，交付十二份过程文档、一份实习报告、一套源码和答辩材料。")

    _sec(doc, "二、任务完成情况")
    p(doc, "对照任务书的五个任务，功能全部实现，并在答辩用的演示库上逐条验证过。")
    table(doc, ["任务", "要求", "完成情况"], [
        ["任务一", "指标与数据字典知识库", "完成。十一个业务指标、一百零五条字段说明、常见问题与口径规则，支持后台维护和检索"],
        ["任务二", "自然语言问数返回图表与解释", "完成。识别指标、时间、维度与筛选，返回结论、图表、明细、报告片段和口径说明"],
        ["任务三", "分析 Agent", "完成。六步工具链、流式返回、异常检测与三层归因、语音问数、报告片段"],
        ["任务四", "BI 前端", "完成。看板七张指标卡与四张图、筛选与联动、问答页、报告预览编辑导出、问数历史"],
        ["任务五", "后台管理", "完成。企业、部门、数据源、指标、字段字典、常见问题、口径规则、报告、用户、审计十类对象"],
    ], widths=[2.0, 5.6, 8.2], font_size=8.5)
    caption(doc, "表 1 任务完成对照")

    _sec(doc, "三、技术实现要点")
    _sub(doc, "1. 问数的解析与安全")
    p(doc, "问数不直接把用户的话拼进 SQL。先做规则解析，抽出指标、时间、区域、渠道、品类，"
           "再由指标配置生成参数化查询，最后过两道闸门：一道检查 SQL 是否只读、是否只访问白名单表，"
           "另一道限制返回行数。用户输入里带分号、注释、删表语句都会被拒绝或当普通文本处理，"
           "测试里专门有一条注入用例。")
    _sub(doc, "2. 分析过程的流式展示")
    p(doc, "分析 Agent 每一步完成就通过 SSE 推一条事件，页面按顺序显示“解析问题、取数、校验、计算、绘图、归因”，"
           "每步带耗时。这样即使某一步慢，用户也能看到进展，不会以为页面卡死。"
           "服务端给事件队列加了等待上限，工具异常时推一条 error 并主动断开，避免连接一直挂着。")
    _sub(doc, "3. 语音问数的本地化")
    p(doc, "最初用浏览器自带的语音识别，教室断网时直接报网络错误，演示风险太大。"
           "后来改成后端加载本地 Vosk 中文小模型，前端按 16kHz 单声道采集 PCM 上传，"
           "识别后把“二零二六年十一月”这类说法归一化成“2026年11月”再自动提交。"
           "模型缺失时接口返回 503，前端自动回退到浏览器识别，两条路都不通才提示打字。")
    _sub(doc, "4. 报告与权限")
    p(doc, "报告正文用 Markdown 保存，导出时转成 Word。只有作者和管理员能改，同企业其他成员只读；"
           "正文真正变化时才记一条历史版本，可以查看和恢复。"
           "所有报告查询都带企业条件，跨企业访问按 404 处理，不暴露记录是否存在。")

    _sec(doc, "四、测试与质量")
    p(doc, "测试分三轮。接口与服务层用 pytest 覆盖，SQLite 下 144 条全部通过，"
           "MySQL 下 136 条通过、1 条按环境跳过；页面用 Playwright 驱动真实 Chrome 跑端到端，"
           "覆盖登录、筛选联动、问数、报告编辑和历史页；部署后还有一份冒烟脚本检查八个关键链路。"
           "三轮共发现缺陷十二个，其中一级三个、二级六个、三级三个，全部修复并回测通过。")

    _sec(doc, "五、遇到的问题与解决")
    table(doc, ["问题", "原因", "解决方式"], [
        ["未分配企业的账号能看到别人的报告", "查询只按作者过滤", "所有报告查询补企业条件，越权返回 404"],
        ["重置密码后旧浏览器还能用", "会话只校验签名和过期时间", "用户表加会话版本号，改密和停用时加一"],
        ["流式连接偶发挂死", "队列读取没有超时", "等待加 180 秒上限，超时推 error 并断开"],
        ["点击饼图扇区不触发筛选", "命中测试只判断外接矩形", "按角度和半径判断扇区"],
        ["语音按钮点了没反应", "响应头把麦克风权限关掉了", "改为只放开同源页面"],
        ["MySQL 下换个用户名大小写能绕过锁定", "两库对大小写处理不同", "锁定计数统一做大小写归一"],
    ], widths=[5.0, 5.4, 5.4], font_size=8.5)
    caption(doc, "表 2 主要问题与解决方式")

    _sec(doc, "六、不足与改进")
    p(doc, "一是数据是脚本生成的模拟数据，指标之间的业务关系比较简单，真实企业数据里的口径冲突还没遇到。"
           "二是登录锁定和限流存在单进程内存里，多实例部署会失效，后面要换成 Redis。"
           "三是流式队列也是单进程内存实现，重启会丢正在进行的任务。"
           "四是只测了 Chrome 和 Edge，Safari 和 Firefox 没做兼容性验证。"
           "如果继续做，优先补多实例部署和真实数据接入，其次是移动端适配。")

    _sec(doc, "七、总结")
    p(doc, "这次实训把课堂上分散的需求、设计、编码、测试串成了一条完整链路。"
           "最大的收获不是写了多少行代码，而是学会了先想清楚异常路径再动手："
           "权限边界、断网、模型缺失、数据被误改，这些才是演示当天真正会出问题的地方。"
           "小组并行开发也暴露出沟通成本，后面再合作会先把接口和数据结构定死再分头写。")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DIR / "10.项目开发总结报告.docx"))
    print("saved 10")


if __name__ == "__main__":
    build_meeting()
    build_summary()
