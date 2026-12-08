"""生成答辩PPT。

模板里的版式（深蓝标题条 + 白底 + 章节页）沿用，但内容、截图、成员信息全部重写，
避免残留往届同学的照片和学号。
"""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

OUT = Path(r"C:\Users\Lenovo\Desktop\BI\答辩PPT.pptx")
SHOT = Path(r"D:\PythonProject2\BI_flatform\docs\screenshots")

NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x75, 0xB6)
LIGHT = RGBColor(0xD9, 0xE2, 0xF3)
INK = RGBColor(0x26, 0x26, 0x26)
GREY = RGBColor(0x76, 0x76, 0x76)
RED = RGBColor(0xC0, 0x00, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PAPER = RGBColor(0xF2, 0xF5, 0xFA)

W, H = 13.333, 7.5
FONT = "微软雅黑"


def set_font(run, size=16, bold=False, color=INK, name=FONT):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = name
    rpr = run._r.get_or_add_rPr()
    ea = rpr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
    if ea is None:
        from lxml import etree
        ea = etree.SubElement(rpr, "{http://schemas.openxmlformats.org/drawingml/2006/main}ea")
    ea.set("typeface", name)


def textbox(slide, left, top, width, height, lines, size=16, bold=False, color=INK,
            align=PP_ALIGN.LEFT, spacing=1.25, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    if isinstance(lines, str):
        lines = [lines]
    for index, item in enumerate(lines):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        if isinstance(item, tuple):
            text, opts = item
        else:
            text, opts = item, {}
        run = p.add_run()
        run.text = text
        set_font(run, size=opts.get("size", size), bold=opts.get("bold", bold),
                 color=opts.get("color", color))
    return box


def rect(slide, left, top, width, height, fill=NAVY, line=None, shape=MSO_SHAPE.RECTANGLE,
         radius=None):
    sp = slide.shapes.add_shape(shape, Inches(left), Inches(top), Inches(width), Inches(height))
    if fill is None:
        sp.fill.background()
    else:
        sp.fill.solid()
        sp.fill.fore_color.rgb = fill
    if line is None:
        sp.line.fill.background()
    else:
        sp.line.color.rgb = line
        sp.line.width = Pt(1)
    sp.shadow.inherit = False
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        sp.adjustments[0] = radius
    return sp


def shape_text(sp, text, size=14, bold=False, color=WHITE, align=PP_ALIGN.CENTER, spacing=1.1):
    tf = sp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    lines = text if isinstance(text, list) else [text]
    for index, item in enumerate(lines):
        p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        run = p.add_run()
        run.text = item
        set_font(run, size=size, bold=bold, color=color)


def footer(slide, page, note=""):
    rect(slide, 0, H - 0.42, W, 0.42, fill=RGBColor(0xEC, 0xEF, 0xF4))
    textbox(slide, 0.55, H - 0.37, 8.0, 0.3, note or "智能BI数据洞察与报告生成平台　|　第十五组", size=9, color=GREY)
    textbox(slide, W - 1.2, H - 0.37, 0.65, 0.3, f"{page:02d}", size=9, color=GREY, align=PP_ALIGN.RIGHT)


def content_slide(prs, page, title, en, note=""):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, W, 1.08, fill=NAVY)
    rect(slide, 0, 1.08, W, 0.05, fill=RGBColor(0xC9, 0xA2, 0x27))
    textbox(slide, 0.55, 0.20, 8.6, 0.62, title, size=27, bold=True, color=WHITE)
    textbox(slide, 9.1, 0.42, 3.75, 0.35, en, size=11, color=RGBColor(0xB4, 0xC6, 0xE7), align=PP_ALIGN.RIGHT)
    footer(slide, page, note)
    return slide


def kpi(prs, page, title, en, items, note=""):
    slide = content_slide(prs, page, title, en, note)
    count = len(items)
    gap = 0.35
    width = (W - 1.1 - gap * (count - 1)) / count
    for index, (num, label, desc) in enumerate(items):
        left = 0.55 + index * (width + gap)
        card = rect(slide, left, 1.85, width, 3.55, fill=PAPER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06)
        textbox(slide, left + 0.18, 2.10, width - 0.36, 0.95, num, size=46, bold=True, color=BLUE)
        textbox(slide, left + 0.18, 3.15, width - 0.36, 0.4, label, size=15, bold=True, color=INK)
        rect(slide, left + 0.18, 3.62, 1.1, 0.03, fill=RGBColor(0xC9, 0xA2, 0x27))
        textbox(slide, left + 0.18, 3.80, width - 0.36, 1.3, desc, size=11, color=GREY, spacing=1.35)
    return slide


def bullets(slide, left, top, width, items, size=15, gap=1.35):
    for index, (head, body) in enumerate(items):
        y = top + index * gap
        rect(slide, left, y + 0.09, 0.12, 0.12, fill=BLUE, shape=MSO_SHAPE.OVAL)
        textbox(slide, left + 0.3, y, width - 0.3, 0.38, head, size=size, bold=True, color=NAVY)
        textbox(slide, left + 0.3, y + 0.38, width - 0.3, 0.5, body, size=11.5, color=GREY, spacing=1.2)


def build():
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)

    # 1 封面
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, W, H, fill=NAVY)
    rect(slide, 0, 0, 0.28, H, fill=RGBColor(0xC9, 0xA2, 0x27))
    textbox(slide, 1.05, 1.45, 11.2, 0.45, "山西大学　软件工程综合实践", size=16, color=RGBColor(0xB4, 0xC6, 0xE7))
    textbox(slide, 1.05, 2.10, 11.2, 1.05, "智能BI数据洞察与报告生成平台", size=44, bold=True, color=WHITE)
    textbox(slide, 1.05, 3.20, 11.2, 0.45,
            "Intelligent BI Insight and Report Generation Platform", size=15, color=RGBColor(0xB4, 0xC6, 0xE7))
    rect(slide, 1.05, 3.95, 2.4, 0.05, fill=RGBColor(0xC9, 0xA2, 0x27))
    textbox(slide, 1.05, 4.35, 5.6, 1.9, [
        ("答辩人：刘泽廷　李东哲　彭刘哲　杨馨博", {"size": 15, "color": WHITE}),
        ("第十五组", {"size": 15, "color": WHITE}),
        ("指导教师：【待填：指导教师】", {"size": 15, "color": WHITE}),
        ("2026 年 11 月", {"size": 13, "color": RGBColor(0xB4, 0xC6, 0xE7)}),
    ], spacing=1.75)
    textbox(slide, 9.35, 4.55, 3.2, 0.9, ["一句话问数据", "一屏看经营", "一键出报告"],
            size=15, color=RGBColor(0xB4, 0xC6, 0xE7), align=PP_ALIGN.RIGHT, spacing=1.5)

    # 2 目录
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, 4.6, H, fill=NAVY)
    textbox(slide, 0.75, 2.55, 3.2, 0.8, "目录", size=40, bold=True, color=WHITE)
    textbox(slide, 0.78, 3.35, 3.2, 0.4, "CONTENTS", size=13, color=RGBColor(0xB4, 0xC6, 0xE7))
    items = [("01", "项目背景与目标"), ("02", "系统演示"), ("03", "任务完成情况"),
             ("04", "技术架构与关键实现"), ("05", "测试与质量"), ("06", "团队分工与总结")]
    for index, (num, name) in enumerate(items):
        y = 0.95 + index * 0.98
        textbox(slide, 5.5, y, 0.85, 0.6, num, size=26, bold=True, color=RGBColor(0xC9, 0xA2, 0x27))
        textbox(slide, 6.45, y + 0.1, 5.6, 0.5, name, size=20, color=INK)
        if index < len(items) - 1:
            rect(slide, 5.5, y + 0.82, 6.9, 0.012, fill=RGBColor(0xD8, 0xDD, 0xE6))
    footer(slide, 2)

    # 3 背景与目标
    slide = content_slide(prs, 3, "项目背景与目标", "Background & Goals")
    textbox(slide, 0.55, 1.45, 5.6, 0.4, "业务侧的问题", size=14, bold=True, color=RED)
    bullets(slide, 0.55, 2.05, 5.9, [
        ("取数慢", "一个需求要等分析师排期，口径调整一次就要重跑一遍"),
        ("口径乱", "同名的指标在不同报表里算法不一样，谁都说自己是对的"),
        ("结论散", "算完数还要手工贴进 Word，图表和数字经常对不上"),
    ], gap=1.45)
    textbox(slide, 6.95, 1.45, 5.6, 0.4, "我们的做法", size=14, bold=True, color=BLUE)
    bullets(slide, 6.95, 2.05, 5.9, [
        ("一句话问数", "自然语言提问，系统解析指标、时间和区域，生成受控 SQL 并执行"),
        ("一屏看经营", "看板、筛选、图表联动，指标口径统一由知识库提供"),
        ("一键出报告", "分析结论落成可编辑的报告，支持版本与 Word 导出"),
    ], gap=1.45)
    band = rect(slide, 0.55, 6.15, 12.25, 0.72, fill=RGBColor(0xEC, 0xF2, 0xFA),
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
    shape_text(band, "目标：覆盖任务书的五个任务，并且在一台普通笔记本上、断网也能完整演示",
               size=13, color=NAVY, align=PP_ALIGN.CENTER)

    # 4 演示-看板
    slide = content_slide(prs, 4, "系统演示：数据看板", "Dashboard")
    slide.shapes.add_picture(str(SHOT / "dashboard.png"), Inches(0.55), Inches(1.42), height=Inches(5.35))
    bullets(slide, 7.55, 1.75, 5.3, [
        ("七张指标卡", "销售额、订单、客单价、毛利率、退货率、活跃客户、目标完成率"),
        ("三图联动", "点柱、点扇区、点折线都会写入筛选条件，所有图表和指标卡同时刷新"),
        ("三层归因", "整体差异拆到地区，再拆到渠道，最后给出可执行的结论"),
    ], size=14, gap=1.85)

    # 5 演示-问数
    slide = content_slide(prs, 5, "系统演示：智能问数", "Ask in Natural Language")
    slide.shapes.add_picture(str(SHOT / "ask.png"), Inches(0.55), Inches(1.42), height=Inches(5.35))
    steps = ["① 解析时间与实体", "② 检索指标口径", "③ 生成受控 SQL", "④ 双闸门校验", "⑤ 执行与计算", "⑥ 归因与解释"]
    for index, step in enumerate(steps):
        y = 1.62 + index * 0.72
        chip = rect(slide, 7.55, y, 5.05, 0.58, fill=PAPER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.18)
        shape_text(chip, step, size=12, color=NAVY, align=PP_ALIGN.LEFT)
    textbox(slide, 7.55, 6.05, 5.05, 0.5,
            "结果 = 数值 + 图表 + 口径解释 + 可复查的 SQL，过程逐步推送",
            size=11, color=GREY, spacing=1.15)

    # 6 演示-报告与后台
    slide = content_slide(prs, 6, "系统演示：报告与后台", "Report & Admin")
    slide.shapes.add_picture(str(SHOT / "report_editor.png"), Inches(0.55), Inches(1.40), height=Inches(5.45))
    slide.shapes.add_picture(str(SHOT / "admin.png"), Inches(4.55), Inches(1.40), width=Inches(4.75))
    textbox(slide, 9.62, 1.55, 3.3, 4.6, [
        ("报告", {"size": 15, "bold": True, "color": NAVY}),
        ("看板或问数结果一键生成初稿，正文可改，发布前存草稿，每次发布留历史版本，可导出 Word", {"size": 11, "color": GREY}),
        ("后台", {"size": 15, "bold": True, "color": NAVY}),
        ("十类资源维护，审计日志只读；跨企业越权一律 404", {"size": 11, "color": GREY}),
        ("演示路径", {"size": 15, "bold": True, "color": NAVY}),
        ("登录 → 看板 → 问数 → 报告 → 后台，一条线走完", {"size": 11, "color": GREY}),
    ], spacing=1.25)

    # 7 任务完成情况
    slide = content_slide(prs, 7, "任务书五个任务完成情况", "Task Coverage")
    rows = [
        ("任务一", "指标与字段字典知识库", "105 条字段、指标口径与常见问法入库，问数按库取数", "已完成"),
        ("任务二", "自然语言问数", "解析、生成、校验、执行、出图、解释全链路打通", "已完成"),
        ("任务三", "分析 Agent", "六步工具链、流式推送、异常检测、三层归因、报告片段", "已完成"),
        ("任务四", "BI 前端", "看板、联动、筛选、问数页、报告预览与导出", "已完成"),
        ("任务五", "后台管理", "企业、部门、用户、数据源、指标、字典、问答、规则、报告、审计", "已完成"),
    ]
    top = 1.55
    widths = [1.25, 3.15, 6.55, 1.25]
    lefts = [0.55, 1.80, 4.95, 11.50]
    headers = ["任务", "内容", "实现情况", "状态"]
    for index, (head, left, width) in enumerate(zip(headers, lefts, widths)):
        cell = rect(slide, left, top, width, 0.46, fill=NAVY)
        shape_text(cell, head, size=12, bold=True)
    for r, row in enumerate(rows):
        y = top + 0.46 + r * 0.86
        fill = PAPER if r % 2 == 0 else WHITE
        for c, (value, left, width) in enumerate(zip(row, lefts, widths)):
            cell = rect(slide, left, y, width, 0.86, fill=fill, line=RGBColor(0xDD, 0xDD, 0xDD))
            shape_text(cell, value, size=11 if c == 2 else 12, color=BLUE if c == 3 else INK, bold=(c in (0, 3)))
    textbox(slide, 0.55, 6.55, 12.2, 0.4,
            "五个任务全部实现并在演示库上逐条验证，对应《软件需求规约》FR-01 至 FR-24",
            size=10, color=GREY)

    # 8 技术架构
    slide = content_slide(prs, 8, "技术架构", "Architecture")
    layers = [
        ("表现层", "Jinja2 模板 ＋ 原生 JavaScript ＋ 自绘 SVG 图表，不依赖 Node 与外网 CDN", NAVY),
        ("接口层", "FastAPI 路由：参数校验、登录态、企业范围绑定、响应组装", BLUE),
        ("服务层", "问数解析、SQL 校验、Agent 工具链、指标计算、归因、报告生成、语音识别", RGBColor(0x44, 0x8E, 0xD6)),
        ("数据层", "SQLite / MySQL 双库，十四张表，schema 与初始化脚本随包提供", RGBColor(0x6A, 0x9F, 0xDC)),
    ]
    for index, (name, desc, color) in enumerate(layers):
        y = 1.55 + index * 1.18
        tag = rect(slide, 0.55, y, 1.75, 0.95, fill=color)
        shape_text(tag, name, size=15, bold=True)
        body = rect(slide, 2.30, y, 6.85, 0.95, fill=PAPER)
        shape_text(body, desc, size=11, color=INK, align=PP_ALIGN.LEFT)
    principles = [
        ("少依赖", "不引 Node、不引外网 CDN、不引外部图库，前端就是静态文件"),
        ("可降级", "大模型不可用走规则解析，本地语音不可用回退浏览器识别"),
        ("测两遍", "同一套 DAO，SQLite 与 MySQL 各跑一轮全量回归"),
    ]
    for index, (head, body) in enumerate(principles):
        y = 1.55 + index * 1.55
        tag = rect(slide, 9.45, y, 3.35, 0.42, fill=NAVY if index % 2 == 0 else BLUE)
        shape_text(tag, head, size=12, bold=True)
        textbox(slide, 9.45, y + 0.5, 3.35, 0.9, body, size=10.5, color=GREY, spacing=1.25)

    # 9 关键实现一：知识库与 SQL 安全
    slide = content_slide(prs, 9, "关键实现：指标知识库与 SQL 双闸门", "Knowledge Base & SQL Guard")
    textbox(slide, 0.55, 1.4, 5.9, 0.4, "指标与字段字典知识库", size=15, bold=True, color=NAVY)
    bullets(slide, 0.55, 1.95, 5.9, [
        ("统一口径", "指标名称、别名、计算公式、单位、对应表与字段集中登记"),
        ("常见问法", "典型提问与预置查询模板匹配，命中后准确率明显高于自由生成"),
        ("规则约束", "例如销售额默认剔除已取消订单，避免同一指标两种算法"),
    ], size=13, gap=1.5)
    textbox(slide, 6.95, 1.4, 5.9, 0.4, "SQL 双闸门", size=15, bold=True, color=NAVY)
    gates = [
        ("闸门一：语法与关键字", "只允许单条 SELECT；出现 INSERT、UPDATE、DELETE、DROP、ATTACH 直接拒绝；禁止分号拼接与注释符"),
        ("闸门二：表字段白名单", "抽取出表名和字段名，与知识库登记内容比对，不认识的拒绝；通过后自动注入企业条件"),
    ]
    for index, (head, body) in enumerate(gates):
        y = 1.9 + index * 1.35
        card = rect(slide, 6.95, y, 5.85, 1.15, fill=PAPER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
        textbox(slide, 7.12, y + 0.10, 5.5, 0.32, head, size=12, bold=True, color=BLUE)
        textbox(slide, 7.12, y + 0.44, 5.5, 0.65, body, size=10.5, color=GREY, spacing=1.2)
    warn = rect(slide, 6.95, 4.75, 5.85, 1.0, fill=RGBColor(0xFD, 0xEC, 0xEC),
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
    textbox(slide, 7.12, 4.92, 5.5, 0.7,
            "模型生成的 SQL 一律当成不可信输入处理，校验不过就返回明确错误，不执行",
            size=11, color=RED, spacing=1.2)

    # 10 Agent 与流式
    slide = content_slide(prs, 10, "关键实现：Agent 工具链与流式返回", "Agent & Streaming")
    flow = ["检索口径", "生成 SQL", "执行查询", "指标计算", "异常归因", "报告片段"]
    for index, name in enumerate(flow):
        x = 0.6 + index * 2.06
        box = rect(slide, x, 2.0, 1.85, 1.0, fill=NAVY if index % 2 == 0 else BLUE,
                   shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
        shape_text(box, name, size=13, bold=True)
        if index < len(flow) - 1:
            arrow = rect(slide, x + 1.87, 2.36, 0.16, 0.28, fill=RGBColor(0xC9, 0xA2, 0x27),
                         shape=MSO_SHAPE.RIGHT_ARROW)
    bullets(slide, 0.6, 3.75, 5.9, [
        ("自研工具注册表", "七个工具统一注册，调度器按问题类型决定顺序，不用框架也够稳"),
        ("全程留痕", "每步的输入输出都记录下来，前端能看到完整调用轨迹，便于追问"),
    ], size=13, gap=1.55)
    bullets(slide, 6.95, 3.75, 5.9, [
        ("SSE 逐步推送", "步骤开始、步骤结果、文本增量、错误、结束五类事件，边算边看"),
        ("超时兜底", "队列读取设 180 秒上限，超时推 error 事件并断开，不会一直停在“正在分析”"),
    ], size=13, gap=1.55)
    band = rect(slide, 0.6, 6.45, 12.15, 0.5, fill=RGBColor(0xEC, 0xF2, 0xFA),
                shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
    shape_text(band, "为什么不用现成框架：链路固定、要能看到每一步的中间结果，普通函数编排更好调试",
               size=11, color=NAVY)

    # 11 离线语音
    slide = content_slide(prs, 11, "关键实现：断网也能用的语音问数", "Offline Voice")
    textbox(slide, 0.55, 1.4, 6.0, 0.4, "问题", size=15, bold=True, color=RED)
    textbox(slide, 0.55, 1.85, 5.95, 1.2,
            "浏览器自带的语音识别依赖外网，教室里一断网就报 network 错误，演示时语音功能等于不可用。",
            size=12, color=GREY, spacing=1.35)
    textbox(slide, 0.55, 3.15, 6.0, 0.4, "做法", size=15, bold=True, color=NAVY)
    chain = ["前端采集 16k 单声道 PCM", "切片上传", "Vosk 本地模型识别", "中文数字归一化", "自动提交问数"]
    for index, name in enumerate(chain):
        y = 3.62 + index * 0.62
        chip = rect(slide, 0.55, y, 5.9, 0.5, fill=PAPER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
        shape_text(chip, f"{index + 1}. {name}", size=11.5, color=NAVY, align=PP_ALIGN.LEFT)
    textbox(slide, 6.95, 1.4, 5.9, 0.4, "降级顺序", size=15, bold=True, color=NAVY)
    layers = [("本地 Vosk 识别", "默认路径，断网可用", BLUE),
              ("浏览器识别", "本地模型缺失时回退", RGBColor(0x8F, 0xAA, 0xDC)),
              ("提示改用文字", "两者都不可用时给出明确引导", RGBColor(0xBF, 0xBF, 0xBF))]
    for index, (name, desc, color) in enumerate(layers):
        y = 1.95 + index * 1.30
        tag = rect(slide, 6.95, y, 2.2, 0.7, fill=color)
        shape_text(tag, name, size=12, bold=True)
        textbox(slide, 9.32, y + 0.12, 3.55, 0.55, desc, size=11, color=GREY, spacing=1.2)
        if index < len(layers) - 1:
            rect(slide, 7.95, y + 0.72, 0.22, 0.55, fill=RGBColor(0xD0, 0xD6, 0xE0),
                 shape=MSO_SHAPE.DOWN_ARROW)
    textbox(slide, 6.95, 5.45, 5.9, 0.7,
            "模型文件约 65MB，随源码包一起交付，不进版本库；漏带模型是现场最容易踩的坑，已写进启动说明。",
            size=10.5, color=GREY, spacing=1.2)

    # 12 数据库
    slide = content_slide(prs, 12, "数据库设计与双库验证", "Database")
    groups = [
        ("组织与权限", "enterprise、department、user"),
        ("业务数据", "sales_order、sales_target、datasource"),
        ("知识库", "metric、data_dictionary、faq、knowledge_rule"),
        ("报告与日志", "report、report_revision、query_log、audit_log"),
    ]
    for index, (name, tables) in enumerate(groups):
        y = 1.55 + index * 1.15
        tag = rect(slide, 0.55, y, 2.1, 0.9, fill=NAVY if index % 2 == 0 else BLUE)
        shape_text(tag, name, size=13, bold=True)
        body = rect(slide, 2.65, y, 5.55, 0.9, fill=PAPER)
        shape_text(body, tables, size=10.5, color=INK, align=PP_ALIGN.LEFT)
    textbox(slide, 8.55, 1.5, 4.3, 0.4, "双库回归结果", size=14, bold=True, color=NAVY)
    stats = [("144", "SQLite 全量用例通过"), ("136", "MySQL 通过，1 条页面用例跳过"), ("19988", "演示销售明细数据")]
    for index, (num, label) in enumerate(stats):
        y = 2.05 + index * 1.35
        textbox(slide, 8.55, y, 1.5, 0.6, num, size=28, bold=True, color=BLUE)
        textbox(slide, 10.0, y + 0.12, 2.9, 0.7, label, size=11, color=GREY, spacing=1.2)
    textbox(slide, 8.55, 6.05, 4.3, 0.7,
            "同一套 DAO 层，改一个环境变量即可在 SQLite 与 MySQL 之间切换",
            size=10.5, color=GREY, spacing=1.2)

    # 13 测试
    kpi(prs, 13, "测试与质量", "Quality", [
        ("144", "SQLite 全量通过", "接口、查询、权限、加固、语音与页面端到端"),
        ("136 / 1", "MySQL 通过 / 跳过", "跳过的 1 条是需要浏览器驱动的端到端用例，非功能问题"),
        ("9", "冒烟检查全过", "数据库、知识库、语音模型、问数主链路一键检查"),
        ("12", "缺陷全部关闭", "越权、会话失效、大小写绕过、超时卡死等均有回测"),
    ])

    # 14 难点
    slide = content_slide(prs, 14, "三个难点与应对", "Challenges")
    items = [
        ("模型写的 SQL 不能直接执行", "在模型和数据库之间加两道闸门：只允许单条 SELECT，表字段必须命中白名单，通过后自动注入企业条件。校验失败返回明确错误，不执行。"),
        ("流式推送容易停在“正在分析”", "工具抛异常时如果只写日志不推事件，前端会一直等。加了 180 秒超时，超时推 error 事件并断开，页面立刻给出可操作提示。"),
        ("演示环境不可控", "大模型 key 可能不可用、教室可能断网。问数默认走规则解析，语音默认走本地 Vosk，两条主链路都不依赖外网。"),
    ]
    for index, (head, body) in enumerate(items):
        y = 1.5 + index * 1.72
        num = rect(slide, 0.55, y, 0.85, 0.85, fill=NAVY)
        shape_text(num, f"0{index + 1}", size=18, bold=True)
        textbox(slide, 1.65, y + 0.02, 10.9, 0.4, head, size=16, bold=True, color=NAVY)
        textbox(slide, 1.65, y + 0.45, 10.9, 0.95, body, size=11.5, color=GREY, spacing=1.3)

    # 15 团队分工
    slide = content_slide(prs, 15, "团队分工", "Team")
    members = [
        ("刘泽廷", "组长 兼 配置管理", "架构与接口定义；问数主链路与双闸门校验；Agent 编排与流式；三层归因；集成联调；Git 与打包；文档统稿（14 人日）"),
        ("李东哲", "开发（后端）", "登录鉴权与权限边界；指标/字典/FAQ/口径知识库；语音识别接口；后台九类对象与审计；MySQL 适配（9 人日）"),
        ("彭刘哲", "开发（前端）", "看板与图表联动/详情；问数页执行过程渲染；语音采集；报告编辑/版本/导出；后台页面与样式（9 人日）"),
        ("杨馨博", "测试", "测试计划/用例/日志；接口与安全回归；双库回归；端到端；缺陷跟踪与回测；冒烟彩排与文档校对（9 人日）"),
    ]
    for index, (name, role, work) in enumerate(members):
        col = index % 2
        row = index // 2
        left = 0.55 + col * 6.25
        top = 1.55 + row * 2.55
        card = rect(slide, left, top, 5.95, 2.25, fill=PAPER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06)
        rect(slide, left, top, 0.1, 2.25, fill=BLUE)
        textbox(slide, left + 0.3, top + 0.2, 5.4, 0.5, name, size=19, bold=True, color=NAVY)
        textbox(slide, left + 0.3, top + 0.72, 5.4, 0.35, role, size=12, color=BLUE, bold=True)
        textbox(slide, left + 0.3, top + 1.12, 5.4, 1.0, work, size=11, color=GREY, spacing=1.25)

    # 16 结束
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect(slide, 0, 0, W, H, fill=NAVY)
    rect(slide, 0, 0, 0.28, H, fill=RGBColor(0xC9, 0xA2, 0x27))
    textbox(slide, 1.05, 2.55, 11.0, 0.9, "感谢老师指导", size=40, bold=True, color=WHITE)
    textbox(slide, 1.05, 3.55, 11.0, 0.45, "Thanks for your attention", size=14, color=RGBColor(0xB4, 0xC6, 0xE7))
    rect(slide, 1.05, 4.25, 2.4, 0.05, fill=RGBColor(0xC9, 0xA2, 0x27))
    textbox(slide, 1.05, 4.65, 6.0, 0.9, [
        ("智能BI数据洞察与报告生成平台", {"size": 14, "color": WHITE}),
        ("山西大学　软件工程综合实践　第十五组", {"size": 12, "color": RGBColor(0xB4, 0xC6, 0xE7)}),
    ], spacing=1.5)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT))
    print("saved", OUT, "slides", len(prs.slides))


if __name__ == "__main__":
    build()
