"""按山西大学《本科实习报告》模板生成《软件工程综合实践实习报告》。

模板结构：封面（2 段信息）＋ 正文 1x1 表格（一、实习目的/要求 固定文字，
二、实习主要内容，三、实习总结，最后是成绩评定）。
这里保留一的固定文字和成绩评定，重写二和三。
"""

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph

TPL = Path(r"C:\Users\Lenovo\AppData\Local\Temp\sx_report_tpl.docx")
OUT = Path(r"D:\PythonProject2\BI_flatform\docs\提交材料\13.软件工程综合实践实习报告.docx")
SHOT = Path(r"D:\PythonProject2\BI_flatform\docs\screenshots")

BODY_PT = Pt(10.5)
TITLE_PT = Pt(14)


def set_text(p, text):
    if not p.runs:
        p.add_run(text)
        return
    p.runs[0].text = text
    for r in p.runs[1:]:
        r._element.getparent().remove(r._element)


def _set_borders(table):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def style_run(run, size=BODY_PT, bold=False, font="宋体"):
    run.font.size = size
    run.font.bold = bold
    run.font.name = font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}rFonts")
    if rfonts is None:
        from docx.oxml import OxmlElement
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", font)


class Writer:
    def __init__(self, cell):
        self.cell = cell
        self.counter_img = 0
        self.counter_tbl = 0

    def _new(self, text, size=BODY_PT, bold=False, align=None, indent=Pt(21),
             font="宋体", before=None, after=None):
        p = self.cell.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.5
        pf.first_line_indent = indent
        if align is not None:
            p.alignment = align
        if before is not None:
            pf.space_before = before
        if after is not None:
            pf.space_after = after
        run = p.add_run(text)
        style_run(run, size=size, bold=bold, font=font)
        return p

    def h1(self, text):
        p = self._new(text, size=TITLE_PT, bold=True, indent=None, font="黑体",
                      before=Pt(12), after=Pt(6))
        p.paragraph_format.keep_with_next = True

    def h2(self, text):
        p = self._new(text, size=Pt(12), bold=True, indent=None, font="宋体",
                      before=Pt(8), after=Pt(3))
        p.paragraph_format.keep_with_next = True

    def h3(self, text):
        p = self._new(text, size=BODY_PT, bold=True, indent=None, before=Pt(4))
        p.paragraph_format.keep_with_next = True

    def p(self, text):
        self._new(text)

    def center(self, text, size=Pt(15), bold=True, font="黑体"):
        self._new(text, size=size, bold=bold, align=WD_ALIGN_PARAGRAPH.CENTER,
                  indent=None, font=font, before=Pt(6), after=Pt(10))

    def img(self, filename, caption):
        self.counter_img += 1
        p = self.cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.first_line_indent = None
        p.add_run().add_picture(str(SHOT / filename), width=Cm(13.6))
        c = self.cell.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.first_line_indent = None
        r = c.add_run(f"图 {self.counter_img} {caption}")
        style_run(r, size=Pt(9))

    def tbl(self, caption, header, rows, widths=None):
        self.counter_tbl += 1
        c = self.cell.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.first_line_indent = None
        c.paragraph_format.space_before = Pt(6)
        r = c.add_run(f"表 {self.counter_tbl} {caption}")
        style_run(r, size=Pt(10.5))
        table = self.cell.add_table(rows=1, cols=len(header))
        _set_borders(table)
        for index, name in enumerate(header):
            cell = table.rows[0].cells[index]
            cell.text = ""
            run = cell.paragraphs[0].add_run(name)
            style_run(run, size=Pt(9), bold=True)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        for row in rows:
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cells[index].text = ""
                run = cells[index].paragraphs[0].add_run(str(value))
                style_run(run, size=Pt(9))
        if widths:
            for row in table.rows:
                for index, width in enumerate(widths):
                    row.cells[index].width = Cm(width)
        return table


def build():
    doc = Document(str(TPL))

    # 封面
    set_text(doc.paragraphs[10], "学    院          软件学院")
    set_text(doc.paragraphs[11], "学生姓名          刘泽廷")
    set_text(doc.paragraphs[12], "专　　业          软件工程")
    set_text(doc.paragraphs[13], "学　　号          ")
    set_text(doc.paragraphs[14], "年　　级          2023级")
    set_text(doc.paragraphs[15], "指导教师          【待填：指导教师】")
    set_text(doc.paragraphs[20], "二Ο二六年十一月三十日")
    set_text(doc.paragraphs[28],
             "实习周数：　　 4 周　           实习时间：  2026.11.02—2026.11.30")
    unit_p = doc.paragraphs[30]
    set_text(unit_p, "实习单位：四川华迪信息技术有限公司")
    site_el = deepcopy(unit_p._p)
    unit_p._p.addnext(site_el)
    set_text(Paragraph(site_el, unit_p._parent), "实习地点：四川省成都市郫都区")

    cell = doc.tables[0].rows[0].cells[0]
    # 模板里“一、实习目的、要求”之后还嵌着一张往届的系统模块划分表，一并清掉
    for nested in list(cell.tables):
        nested._element.getparent().remove(nested._element)
    keep = 8  # 0-7 是一、实习目的、要求的固定文字，保留
    for p in cell.paragraphs[keep:]:
        p._element.getparent().remove(p._element)

    w = Writer(cell)

    w.h1("二、实习主要内容：")
    w.center("智能BI数据洞察与报告生成平台的设计与实现")

    w.h2("1 绪论")
    w.h3("1.1 项目背景与意义")
    w.p("在多数中小企业里，业务人员想看一组数据，通常要走“提需求—等人写SQL—导出表格—再做图”的流程。"
        "中间每一次口径调整都要重来一遍，分析师被大量重复取数占住时间，业务侧又嫌慢。"
        "这次实习要做的平台就是把这套流程收进一个网页：指标看板自己看，问题用一句话问，结论直接落成报告。")
    w.p("对我个人来说，这个题目刚好把课上分散学的数据库、软件工程、前后端开发和测试串起来了。"
        "以前做课程作业，功能写完就算结束；这次要求按照软件工程的流程走完整轮，"
        "从需求规约、设计文档一直到测试记录和配置管理，中间每一份材料都要能对得上代码。")

    w.h3("1.2 主要工作与目标")
    w.p("任务书给出了五个任务，我按这五条来定目标：")
    w.p("（1）建一套指标与字段字典知识库，把指标口径、字段含义、常见问法和口径规则落到数据库里，"
        "让后面的问数和报告都有统一的说法。")
    w.p("（2）实现自然语言问数，用户输入“上个月华东的销售额是多少”这类问题，系统能解析出时间、地区、指标，"
        "生成SQL并执行，返回数值、图表和一段解释。")
    w.p("（3）做一个分析Agent，把取数、计算、画图、异常检测、归因分析和报告片段串成一条工具链，"
        "过程用流式方式实时推到页面上。")
    w.p("（4）完成BI前端，包括数据看板、图表联动、筛选、问数页、报告预览与导出。")
    w.p("（5）完成后台管理，企业、部门、用户、数据源、指标、字段字典、常见问题、知识规则、报告、审计日志都要能维护。")
    w.p("除功能之外还有一条硬约束：答辩现场要能在一台普通笔记本上跑起来，断网也不能崩。"
        "这条约束直接决定了后面大模型和语音识别的技术选型。")

    w.h2("2 相关技术概述")
    w.h3("2.1 Python 3.11 与 FastAPI")
    w.p("后端用Python 3.11加FastAPI。选FastAPI主要因为三点：一是自带请求参数校验，"
        "接口参数类型写错会直接返回422，不用在每个函数里手写判断；二是原生支持异步，"
        "问数接口要等SQL执行和模型调用，异步写法不会把整个服务卡住；三是自动生成接口文档，"
        "前后端联调时直接看/docs，省掉大量口头对接口的时间。")
    w.h3("2.2 SQLite 与 MySQL")
    w.p("演示库用SQLite，一个文件放在db目录下，拷走就能用，答辩现场不用装数据库服务。"
        "但只测SQLite是不够的，真实部署大概率是MySQL，两种库在字段类型、函数、大小写敏感性上都有差别，"
        "所以我同时准备了MySQL 8.0的建表脚本，回归测试在两个库上各跑一遍，"
        "把“换个库就出错”的问题提前暴露出来。")
    w.h3("2.3 大语言模型与规则兜底")
    w.p("问数部分设计成两条路：配置了模型key就走大模型，把问题、指标口径、字段说明一起拼进提示词，"
        "让模型输出结构化的查询意图；没有key或者调用失败，就退回到自己写的规则解析。"
        "规则解析用正则加词典，把时间词、地区词、指标别名先识别出来，剩下的做模糊匹配。"
        "这样即使教室里没有网络，问数功能也不会变成一个点不动的按钮。")
    w.p("模型生成的SQL不能直接执行。我在中间加了两道闸门：第一道只允许SELECT，"
        "出现INSERT、UPDATE、DELETE、DROP、ATTACH这类关键字直接拒绝；第二道用白名单校验涉及的表名和字段名，"
        "必须是知识库里登记过的，并且自动补上企业ID条件，防止越权读到别家企业的数据。")
    w.h3("2.4 前端原生 JavaScript 与自绘 SVG 图表")
    w.p("前端没有上框架，用的是Jinja2模板加原生JavaScript，图表也没引ECharts这类库，"
        "折线、柱状、饼图和环形图都是用SVG自己画的。这样做的原因有三个：一是整个前端就是静态文件，"
        "后端起来直接访问，不用装Node、不用跑构建，交付时少一个失败点；二是不依赖外网CDN，"
        "教室断网图表照样能出；三是体积小，页面加载快。代价是图表交互要自己写，"
        "比如点在柱子上取扇区、点折线取最近的一个点，都是手写的命中判断，调试花了不少时间。")
    w.h3("2.5 Vosk 离线语音识别")
    w.p("最初的语音问数用的是浏览器自带的Web Speech API，本地开发时能用，但一断网就报network错误。"
        "考虑到教室网络不可控，改成前端采集16k单声道PCM，传给后端用Vosk的中文小模型做本地识别，"
        "识别出来的文本再走问数接口。浏览器识别保留作为兜底，本地识别失败时自动切回去。")

    w.h2("3 需求分析")
    w.h3("3.1 功能需求")
    w.p("按角色把功能分成三类。业务人员关心看板和问数：看板要能一屏看清核心指标，"
        "点图能联动筛选，时间、地区、渠道可以组合筛；问数要能用自然语言提问，"
        "结果要有数值、图表和一段能看懂的说明。")
    w.p("分析师关心报告：能把一次分析过程生成报告，报告正文可以改，改完能存草稿、发布、看历史版本，"
        "最后导出成Word交给主管。")
    w.p("管理员关心后台：企业、部门、用户三样是权限的基础，数据源、指标、字段字典、常见问题、知识规则"
        "决定了问数能不能答对，审计日志用来回溯谁在什么时候查了什么。")
    w.tbl("主要功能清单", ["模块", "主要功能", "对应任务"], [
        ["数据看板", "核心指标卡、趋势图、渠道构成、地区分布、归因、最近问数", "任务4"],
        ["自然语言问数", "意图解析、SQL生成与校验、结果图表、口径解释", "任务2、任务3"],
        ["分析Agent", "工具链编排、异常检测、三层归因、流式输出、报告片段", "任务3"],
        ["语音问数", "本地录音、离线识别、自动提交", "任务3"],
        ["分析报告", "生成、编辑、发布、历史版本、Word导出", "任务4"],
        ["后台管理", "十类资源维护、权限控制、审计日志", "任务5"],
    ], widths=[2.8, 8.4, 2.8])

    w.h3("3.2 非功能需求")
    w.p("性能方面，看板首屏要在两秒内出来，问数从提交到出结果控制在五秒以内，"
        "报告导出不超过三秒。安全方面，所有查询强制带企业条件，密码加盐存储，"
        "登录失败连续五次锁定，管理员不能停用最后一个管理员账号。")
    w.p("可用性方面，外部依赖（大模型、云端语音）挂掉时功能要降级而不是报错页。"
        "可移植方面，整个项目拷到另一台Windows机器上，装完依赖、初始化数据库就能跑，不依赖我本机的任何缓存。")

    w.h3("3.3 可行性分析")
    w.p("技术上，用到的都是成熟的开源组件，文档齐全，遇到问题能查到。"
        "经济上，全部软件免费，模型key可以不用，语音模型是离线的，没有额外成本。"
        "操作上，界面就是网页，业务人员不需要培训，管理员的后台也是表单操作。")

    w.h2("4 系统总体设计")
    w.h3("4.1 分层架构")
    w.p("系统分四层。表现层是浏览器里的页面，负责展示和交互；接口层是FastAPI的路由，"
        "负责参数校验、鉴权和响应组装；服务层放业务逻辑，问数解析、SQL校验、Agent工具链、报告生成都在这一层；"
        "数据层是SQLite或MySQL，加上初始化脚本和知识库的种子数据。")
    w.p("层与层之间只通过函数调用和数据结构传递，页面不直接拼SQL，服务层不直接操作DOM。"
        "这样换数据库只改数据层，换界面只改表现层，改动范围可控。")
    w.h3("4.2 模块划分")
    w.tbl("系统模块划分", ["模块", "主要文件", "职责"], [
        ["接口路由", "backend/app/routers/", "登录、看板、问数、报告、后台、审计"],
        ["业务服务", "backend/app/services/", "问数解析、SQL校验、Agent工具链、报告生成、语音识别"],
        ["数据模型", "backend/app/models.py", "十四张表的ORM定义"],
        ["页面模板", "backend/frontend/templates/", "登录、看板、问数、报告、历史、后台"],
        ["前端脚本", "backend/frontend/static/js/", "图表渲染、联动、录音、流式接收"],
        ["初始化脚本", "backend/scripts/", "建表、造演示数据、冒烟检查"],
        ["测试", "tests/", "接口用例、权限用例、页面端到端用例"],
    ], widths=[2.8, 5.6, 5.6])
    w.h3("4.3 核心业务流程")
    w.p("以一次问数为例，链路是这样的：用户在输入框提问，前端把问题提交给问数接口；"
        "接口先做时间解析和实体识别，拿到指标、时间范围、地区等条件；然后生成查询意图，"
        "走大模型或规则解析得到SQL；SQL经过两道闸门校验，补上企业条件；执行查询拿到结果集；"
        "服务层根据结果算同比环比、做异常判断和归因；最后把数值、图表配置、解释文本和工具调用过程"
        "一起返回，前端边收边渲染，用户能看到“解析问题—生成SQL—执行查询—计算结果—生成解释”的逐步过程。")
    w.p("这条链路是项目的核心，也是答辩时最值得演示的一段，因为它同时体现了Agent的工具编排、"
        "SQL安全校验和流式输出三件事。")

    w.h2("5 系统详细设计与实现")
    w.h3("5.1 指标与字段字典知识库")
    w.p("知识库是问数准确率的基础。指标表里登记了指标名称、别名、口径说明、计算公式、单位、"
        "对应的表和字段；字段字典表里登记了每张表的字段名、类型和中文注释，现在一共一百零五条，"
        "覆盖销售明细、销售目标、客户、订单等主要表。")
    w.p("另外还有常见问题表和知识规则表。常见问题存的是业务人员常问的典型问法，"
        "规则表存的是口径约束，比如“销售额默认按订单金额汇总，剔除已取消订单”。"
        "问数时先把问题拿去和常见问题做相似匹配，命中就直接用预置的查询模板，准确率比让模型自由发挥高很多。")
    w.h3("5.2 自然语言问数：解析、生成与校验")
    w.p("时间解析是问数里最容易出错的地方。“上个月”“上季度”“近三个月”“去年同期”这些说法都要落到具体的起止日期，"
        "而且要按自然月处理，不能简单减三十天。我写了一个时间解析函数，覆盖了本月、上月、本季度、上季度、"
        "本年、去年、近N天、近N月、指定月份这几种说法，解析不出来就返回明确的错误，不让它带着空条件去查全表。")
    w.p("SQL校验分两步。第一步是关键字和语法检查，只允许单条SELECT，禁止分号拼接多语句，"
        "禁止注释符，禁止UNION之外的多表拼接；第二步是白名单校验，把SQL里的表名、字段名抽出来，"
        "和知识库登记的内容比对，不认识的直接拒绝。校验通过后再自动注入企业ID条件，"
        "管理员可以跨企业看，普通用户只能看自己企业的。")
    w.img("ask.png", "问数结果页：工具调用过程、图表与口径解释")
    w.p("上图是一次真实问数的结果。左侧能看到六个步骤的执行过程，中间是趋势图，"
        "下面是明细数据和三层归因，右侧是自动生成的口径解释。这些内容都是一次请求里流式推过来的，"
        "用户不用等整段算完才看到东西。")
    w.h3("5.3 分析 Agent：工具链与流式返回")
    w.p("Agent部分没有引入外部框架，自己实现了一个轻量的工具链调度。可用的工具包括：查指标口径、"
        "查字段含义、执行SQL、计算同比环比、做异常检测、做归因分析、生成报告片段。"
        "调度器按问题类型决定调用顺序，每一步的输入输出都记录下来，前端能看到完整的调用轨迹。")
    w.p("流式返回用SSE实现。服务端把每一步的结果写进一个内存队列，接口以事件流的形式推给浏览器，"
        "事件类型有步骤开始、步骤结果、文本增量、错误和结束五种。这里踩过一个坑：工具抛异常时如果只记录日志不推事件，"
        "前端会一直停在“正在分析”，所以加了一个一百八十秒的超时，超时就推一个error事件并断开连接。")
    w.h3("5.4 本地语音问数")
    w.p("语音部分前端用浏览器的AudioContext采集，重采样到16k、单声道、16位PCM，"
        "按固定长度切片后POST给识别接口。后端用Vosk加载中文小模型，把音频喂进去做识别，"
        "识别结果再做一次归一化，把“三千五百”这种中文数字转成阿拉伯数字，然后直接调用问数接口。")
    w.p("模型文件有四十多兆，不进版本库，放在models目录下单独拷贝。这一点在交付时专门写进了说明，"
        "因为漏带模型的话，语音功能现场就是一个报错按钮。")
    w.h3("5.5 分析报告：生成、编辑与版本")
    w.p("报告有三种来源：看板一键生成、问数结果生成、手工新建。生成时把选中的指标、时间范围、"
        "图表和结论拼成一份带章节的初稿，用户可以逐段修改。保存时先存草稿，确认无误再发布，"
        "每次发布生成一个版本记录，历史版本可以随时回看和对比。")
    w.p("导出走的是Word模板，把标题、章节、表格、图表按模板占位符填进去，导出文件名带报告标题和日期。"
        "删除报告时会同步清理导出目录里的文件，避免出现“报告删了但文件夹里还有”的情况。")
    w.img("report_editor.png", "报告预览与正文编辑")
    w.h3("5.6 数据看板与图表联动")
    w.p("看板是用户打开系统后停留时间最长的页面，所以做得比较细。顶部是七张指标卡，"
        "每张卡带同比、环比和目标完成率；中间是趋势、渠道构成、地区分布三张图；"
        "下面是三层归因，从整体差异拆到地区，再拆到渠道；右侧是最近五条问数记录，点一下能直接跳到问数页。")
    w.p("联动是通过一个全局筛选状态实现的。点饼图的某个扇区，会把地区条件写进状态，"
        "所有图表和指标卡同时刷新；点折线图的某个点，会把月份条件写进去。"
        "筛选条件以chip的形式显示在顶部，可以单个删掉，也可以一键清空。")
    w.img("dashboard.png", "数据看板：指标卡、图表联动与归因")
    w.p("演示数据是按2026年的销售场景造的，一共一万九千九百八十八条销售明细和一百一十五条月度目标，"
        "十一个月的销售额、订单量、客单价、毛利率都是按设定的趋势生成的。"
        "答辩时我会说明这是模拟数据，不是真实业务数据。")
    w.h3("5.7 后台管理与审计")
    w.p("后台用左侧页签切换，一共十类对象：企业、部门、用户、数据源、指标、字段字典、常见问题、"
        "知识规则、报告、审计日志。前九类都是标准的增删改查加启用停用，审计日志只读。")
    w.p("权限上有两条规则比较关键。一是不能停用或降级最后一个管理员，否则没人能进后台；"
        "二是用户改密码或被停用后，已经登录的浏览器要立刻失效，实现方式是用户表加一个会话版本号，"
        "改密码时版本号加一，接口校验时版本号对不上就要求重新登录。")
    w.img("admin.png", "后台管理：企业与统计概览")

    w.h2("6 测试与质量")
    w.p("测试分三层。接口层用pytest，覆盖登录鉴权、看板接口、问数解析、SQL校验、报告增删改查、"
        "后台资源和越权访问；页面层用Playwright跑端到端，从登录点到问数出结果；"
        "另外写了一个冒烟脚本，一键检查数据库连接、知识库数据、语音模型、问数链路是否正常。")
    w.tbl("测试执行结果", ["轮次", "范围", "用例数", "结果"], [
        ["第一轮", "SQLite全量回归", "118", "全部通过"],
        ["第二轮", "缺陷修复后回归", "7", "全部通过"],
        ["第三轮", "SQLite全量+新增功能", "144", "全部通过"],
        ["第四轮", "MySQL全量回归", "137", "136通过，1跳过"],
        ["冒烟", "环境与主链路检查", "9", "全部通过"],
    ], widths=[2.2, 6.0, 2.2, 3.6])
    w.p("MySQL那一轮跳过的是一条端到端用例，它需要启动浏览器，而当时环境里没有装浏览器驱动，"
        "不是功能问题。整个过程登记了十二个问题，按严重程度分级，全部在本轮内修复并回测关闭，"
        "包括越权查看报告、重置密码后旧会话不失效、MySQL下大小写绕过登录锁定、"
        "问数非法月份返回500、饼图点击不联动等。问题清单在《项目问题跟踪表》里，逐条有发现阶段、"
        "对策、关闭人和验证人。")

    w.h2("7 部署与运行")
    w.p("交付的源码包里带了完整的启动说明，实际是四步：第一步建虚拟环境并安装依赖，"
        "第二步执行初始化脚本建表并写入演示数据，第三步启动服务，第四步浏览器打开本地地址登录。"
        "数据库默认用SQLite，如果需要MySQL，改一个环境变量指向MySQL实例即可，建表脚本是现成的。")
    w.p("为了保证现场不出问题，我在一个全新的空目录里完整演练过一遍：把压缩包解压，照着说明一步步敲，"
        "中间不参考任何本机的旧配置。第一次演练果然发现了问题——语音模型没打进去，"
        "后来把模型目录单独列进了打包清单。这种演练看起来多余，但比在老师面前现场调试要踏实得多。")

    w.h1("三、实习总结（可另附报告）：")
    w.p("这次综合实践从十月下旬开始，前后四周。我们组四个人，我担任组长，同时兼配置管理。"
        "整个项目从需求到交付走完了完整一轮，最后交付了十二份过程文档、一份实习报告、一套源码和答辩材料。"
        "下面从三个方面做个总结。")

    w.h3("专业技能：从会写代码到会用技术解决问题")
    w.p("实习之前我对后端的理解停留在“能跑通接口”，这次真正体会到了接口背后的东西。"
        "比如问数这条链路，看起来只是把问题变成SQL，实际上牵扯到时间解析、实体识别、"
        "提示词组织、SQL安全校验、结果解释五六个环节，任何一个环节松一点，整条链路的可信度就没了。"
        "为了把SQL校验做扎实，我专门去查了SQLite和MySQL在关键字、注释、多语句上的差异，"
        "最后写出来的校验规则比一开始设想的多了将近一倍。")
    w.p("前端也有收获。以前做图表就是调个API把数据塞进去，这次要实现联动、筛选、流式渲染，"
        "才开始理解状态管理和渲染时机的重要性。问数页一开始做完，执行过程一闪就没了，"
        "后来才发现是渲染太快导致用户看不见，改成等结果容器出现再收尾才正常。")
    w.p("语音识别是这次新学的一块。Vosk的接口不复杂，难的是音频格式：浏览器采集的采样率和声道数跟模型要求不一致，"
        "必须在前端做重采样和降采样，否则识别结果全是乱码。这个问题调了整整一个下午。")

    w.h3("工程能力：把流程走完整")
    w.p("四周里我最大的感受是，把功能做出来只是工作量的一半，另一半是把功能说清楚、测明白、交得出去。"
        "需求规约写的时候觉得繁琐，但后面开发时每次有分歧，翻回去看条款都能很快定下来；"
        "测试用例写的时候觉得重复，但正是那三十四条用例，让最后两天改代码时敢动手。")
    w.p("配置管理这块我是边学边做。项目一开始没有版本库，所有改动靠压缩包传递，很快就出现了"
        "“两个人都改了同一个文件，合起来谁也不知道丢了什么”的情况。后来统一到Git，"
        "按模块开功能分支，合并前跑全量测试，主干上打标签，才把节奏稳住。"
        "这个过程让我理解了为什么配置管理计划书里要把基线、变更控制写那么细——都是被坑过才总结出来的。")

    w.h3("团队协作：分工、沟通和兜底")
    w.p("四个人分工是：我负责整体进度和配置管理，同时写后端主链路；两位同学分别负责后端其余模块和前端页面；"
        "一位同学负责测试。因为人少，边界不可能切得特别干净，所以每周一晚上固定开一次例会，"
        "会上过一遍上周完成情况、本周任务和卡住的地方，会后当天发纪要，待办写到人。")
    w.p("协作里最难的是接口约定。前后端并行开发时，字段名、返回结构、错误码只要有一处没对齐，"
        "联调就要耗掉半天。后来我们定了个规矩：接口先写文档再写代码，字段改动必须当天同步到文档和群消息里，"
        "谁改谁负责通知。这条规矩执行之后，联调返工明显少了。")

    w.h3("存在不足与改进方向")
    w.p("第一，问数的准确率还有提升空间。现在是规则加大模型两条路，规则的覆盖面有限，"
        "大模型在复杂多条件的问题上偶尔会漏条件。后面想引入查询日志的回溯机制，"
        "把答错的问题收集起来，定期补充到常见问题库里。")
    w.p("第二，性能上没有做压测。现在的响应时间是在演示数据量下测的，数据量涨十倍之后会怎样，我没有把握。"
        "索引和查询计划这块还需要补。")
    w.p("第三，文档和代码的一致性靠人工检查。这次是靠最后两天逐份对照，费时且容易漏。"
        "如果再来一次，我会把接口文档和设计文档的更新纳入提交检查，改代码必须同步改文档。")
    w.p("第四，前端代码组织偏散。页面多了之后，公共的图表配置和请求封装重复了不少，"
        "下次会先抽一个公共脚本再动手写页面。")

    w.h3("收获与展望")
    w.p("四周时间不长，但这是我第一次完整地按工程流程做完一个能交付的项目。"
        "最大的收获不是学会了某个框架，而是知道了做一件事要留痕：需求有文档、设计有图、"
        "测试有用例、问题有记录、版本有标签。这些东西在开发时看起来是负担，"
        "但在需要向别人解释“为什么这么做”的时候，它们就是底气。")
    w.p("从职业方向上看，这次实习让我更确定想往数据应用和AI应用开发这个方向走。"
        "问数这块的经历让我意识到，大模型真正落地时，难点往往不在模型本身，"
        "而在怎么把模型的能力约束在业务能接受的范围内——SQL不能乱执行、口径不能乱解释、"
        "答不出来要老实说答不出来。这个认识对我后面的学习和求职影响很大。")
    w.p("接下来我打算继续完善这个平台：补上查询日志的复盘机制，把知识库做成可配置的而不是写死在初始化脚本里，"
        "再补一轮性能测试。同时把这次踩过的坑整理成一份笔记，既是给自己留档，也方便以后带新同学。")

    # 末尾的成绩评定和指导教师签名，模板原来就有，删段时一并被清掉，这里补回来
    w._new("实习成绩评定：", size=Pt(12), indent=None, before=Pt(30))
    w._new("　　　　　　指导教师签名：　　　　年　　月　　日",
           size=Pt(12), indent=None, before=Pt(40))

    doc.save(str(OUT))
    print("saved", OUT)
    print("images", w.counter_img, "tables", w.counter_tbl)


if __name__ == "__main__":
    build()
