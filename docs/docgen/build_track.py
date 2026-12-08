"""生成《11 项目问题跟踪表》和《12 项目组成员分工》。

模板是 Excel 里拼的合并单元格，字段位置随版本变，直接在上面填值排版容易错位，
这里按模板的字段和列顺序重新画一张干净的表格。
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from common import PROJECT, TODAY

OUT_DIR = Path(r"D:\PythonProject2\BI_flatform\docs\提交材料")

WRAP = Alignment(wrap_text=True, vertical="center", horizontal="left")
CENTER = Alignment(wrap_text=True, vertical="center", horizontal="center")
THIN = Side(style="thin", color="808080")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="DCE6F1")

ISSUE_HEADERS = ["问题编号", "问题描述", "严重等级", "发现阶段", "发现者", "发现日期",
                 "对策", "计划关闭日期", "关闭人", "实际关闭日期", "当前状态", "验证人", "备注"]
ISSUE_WIDTHS = [11, 40, 10, 10, 12, 13, 40, 13, 10, 13, 9, 11, 18]

ISSUES = [
    ["G001", "看板指标卡的口径说明未写清统计区间，业务人员误读为累计值", "中", "需求阶段",
     "刘泽廷", "2026-11-04", "指标配置补充统计区间字段，卡片下方统一展示口径", "2026-11-05",
     "刘泽廷", "2026-11-05", "关闭", "杨馨博", "需求规约 3.2 节已同步"],
    ["G002", "报告导出格式未明确，初版按 HTML 输出无法提交", "低", "需求阶段",
     "刘泽廷", "2026-11-04", "统一改为 Word 导出，模板与提交文档一致", "2026-11-06",
     "彭刘哲", "2026-11-06", "关闭", "杨馨博", "导出格式写入需求规约"],
    ["G003", "未分配企业的分析师账号能查看其他企业的报告", "高", "编码阶段",
     "杨馨博", "2026-11-12", "所有报告查询补企业条件，跨企业访问统一返回 404", "2026-11-13",
     "刘泽廷", "2026-11-13", "关闭", "杨馨博", "补充越权用例"],
    ["G004", "工具执行异常时流式连接一直不关闭，页面停在正在分析", "中", "测试阶段",
     "杨馨博", "2026-11-19", "队列读取加 180 秒上限，超时推送 error 事件并断开", "2026-11-20",
     "刘泽廷", "2026-11-20", "关闭", "杨馨博", ""],
    ["G005", "输入不存在的月份时问数接口返回 500", "中", "测试阶段",
     "杨馨博", "2026-11-21", "进入分析流程前先解析时间，非法月份直接返回 400", "2026-11-21",
     "刘泽廷", "2026-11-21", "关闭", "杨馨博", ""],
    ["G006", "点击饼图扇区没有触发看板联动筛选", "低", "测试阶段",
     "彭刘哲", "2026-11-22", "命中测试改为按角度和半径判断，折线点扩大点击半径", "2026-11-23",
     "彭刘哲", "2026-11-23", "关闭", "杨馨博", ""],
    ["G007", "报告编辑时清空正文仍能保存，列表出现空白报告", "低", "测试阶段",
     "杨馨博", "2026-11-23", "后端校验正文去空格后不能为空，否则返回 400", "2026-11-24",
     "彭刘哲", "2026-11-24", "关闭", "杨馨博", "前端同步禁用空正文保存"],
    ["G008", "管理员重置密码后，用户已登录的旧浏览器仍可继续操作", "高", "编码阶段",
     "杨馨博", "2026-11-14", "用户表增加会话版本号，改密和停用时加一，版本不一致即失效", "2026-11-15",
     "李东哲", "2026-11-15", "关闭", "杨馨博", ""],
    ["G009", "后台可以停用唯一的管理员，之后无人能进入后台", "高", "编码阶段",
     "刘泽廷", "2026-11-15", "停用或降级前统计剩余管理员，少于一个直接拒绝", "2026-11-16",
     "李东哲", "2026-11-16", "关闭", "杨馨博", ""],
    ["G010", "MySQL 下把用户名换个大小写就能绕过登录失败锁定", "中", "测试阶段",
     "杨馨博", "2026-11-18", "锁定计数统一做大小写归一，两个库行为保持一致", "2026-11-19",
     "李东哲", "2026-11-19", "关闭", "杨馨博", "双库回归验证"],
    ["G011", "删除报告后导出目录里仍残留同名 Word 文件", "低", "测试阶段",
     "杨馨博", "2026-11-24", "删除报告时同步清理导出文件，后台删除走同一逻辑", "2026-11-25",
     "李东哲", "2026-11-25", "关闭", "杨馨博", ""],
    ["G012", "点击语音按钮浏览器不弹麦克风授权", "中", "测试阶段",
     "彭刘哲", "2026-11-18", "响应头 Permissions-Policy 由 microphone=() 改为 microphone=(self)", "2026-11-19",
     "彭刘哲", "2026-11-19", "关闭", "杨馨博", ""],
    ["G013", "教室断网时浏览器语音识别报网络错误，无法演示", "中", "测试阶段",
     "杨馨博", "2026-11-19", "新增本地 Vosk 识别接口，前端默认走本地，失败再回退浏览器", "2026-11-22",
     "李东哲", "2026-11-22", "关闭", "杨馨博", "用合成音频验证"],
    ["G014", "换机器没带语音模型时点语音，页面只显示请求失败", "低", "测试阶段",
     "杨馨博", "2026-11-22", "模型缺失返回 503，前端提示并切换到浏览器识别", "2026-11-23",
     "李东哲", "2026-11-23", "关闭", "杨馨博", "模型改为随包交付"],
    ["G015", "8000 端口被上一轮进程占用，启动报 address already in use", "低", "交付阶段",
     "刘泽廷", "2026-11-26", "启动说明补充排查命令，冒烟脚本先探活再跑", "2026-11-27",
     "刘泽廷", "2026-11-27", "关闭", "杨馨博", "换机演练复测"],
]

MEMBERS = [
    ["组长(PM)\n兼配置管理(CM)", "刘泽廷",
     "负责全作业主干：架构与接口定义；问数解析、SQL 模板生成与双闸门校验；分析 Agent 工具链、SSE 流式与三层归因；集成联调；Git 仓库、依赖清单与源码包；统稿计划、纪要、总结与答辩材料（14 人日）"],
    ["开发成员(SE)", "李东哲",
     "负责登录鉴权与角色/企业边界；指标、字段字典、FAQ 与口径知识库；语音识别接口；后台九类对象维护与审计；MySQL 适配（9 人日）"],
    ["开发成员(SE)", "彭刘哲",
     "负责看板与图表联动、图表详情；问数页执行过程渲染与语音采集；报告编辑、版本与导出入口；后台页面与样式、前端联调（9 人日）"],
    ["测试工程师(TE)", "杨馨博",
     "负责测试计划、用例与日志；接口与安全回归、双库回归；端到端与冒烟；缺陷登记与回测；文档校对与答辩彩排（9 人日）"],
]


def _style_row(ws, row_index, col_count, font_size=9, align=WRAP, height=None):
    if height:
        ws.row_dimensions[row_index].height = height
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_index, column=col)
        cell.border = BORDER
        cell.font = Font(size=font_size)
        cell.alignment = align


def build_issues():
    wb = Workbook()
    ws = wb.active
    ws.title = "项目问题跟踪表"
    cols = len(ISSUE_HEADERS)

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=cols)
    title = ws.cell(row=1, column=1, value="项目问题跟踪表")
    title.font = Font(size=18, bold=True)
    title.alignment = CENTER
    ws.row_dimensions[1].height = 34

    # 头部信息用整行文本，避免合并单元格错位
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=cols)
    cell = ws.cell(row=2, column=1,
                   value=f"项目名称：{PROJECT}　　项目编号：BI2026SR　　项目经理：刘泽廷")
    cell.font = Font(size=10)
    cell.alignment = Alignment(vertical="center", horizontal="left")
    cell.border = BORDER
    ws.row_dimensions[2].height = 24

    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=cols)
    cell = ws.cell(row=3, column=1,
                   value=f"问题总数：{len(ISSUES)}　　打开数：0　　关闭数：{len(ISSUES)}　　建立日期：{TODAY}")
    cell.font = Font(size=10)
    cell.alignment = Alignment(vertical="center", horizontal="left")
    cell.border = BORDER
    ws.row_dimensions[3].height = 24

    header_row = 4
    for index, name in enumerate(ISSUE_HEADERS, start=1):
        cell = ws.cell(row=header_row, column=index, value=name)
        cell.font = Font(size=9, bold=True)
        cell.alignment = CENTER
        cell.border = BORDER
        cell.fill = HEAD_FILL
    ws.row_dimensions[header_row].height = 28

    for offset, issue in enumerate(ISSUES):
        row_index = header_row + 1 + offset
        for col_index, value in enumerate(issue, start=1):
            ws.cell(row=row_index, column=col_index, value=value)
        _style_row(ws, row_index, cols, height=52)

    for index, width in enumerate(ISSUE_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width

    ws.freeze_panes = "A5"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_DIR / "11.项目问题跟踪表.xlsx")
    print("saved 11")


def build_members():
    wb = Workbook()
    ws = wb.active
    ws.title = "项目组成员分工"

    ws.merge_cells("A1:C1")
    title = ws.cell(row=1, column=1, value="项目组成员分工")
    title.font = Font(size=18, bold=True)
    title.alignment = CENTER
    ws.row_dimensions[1].height = 34

    ws.cell(row=2, column=1, value="项目名称").font = Font(size=10, bold=True)
    ws.cell(row=2, column=1).alignment = CENTER
    ws.cell(row=2, column=1).border = BORDER
    ws.merge_cells("B2:C2")
    cell = ws.cell(row=2, column=2, value=PROJECT)
    cell.font = Font(size=10)
    cell.alignment = WRAP
    cell.border = BORDER
    ws.row_dimensions[2].height = 26

    for index, name in enumerate(["角色", "成员", "职责"], start=1):
        cell = ws.cell(row=3, column=index, value=name)
        cell.font = Font(size=10, bold=True)
        cell.alignment = CENTER
        cell.border = BORDER
        cell.fill = HEAD_FILL
    ws.row_dimensions[3].height = 26

    for offset, member in enumerate(MEMBERS):
        row_index = 4 + offset
        for col_index, value in enumerate(member, start=1):
            ws.cell(row=row_index, column=col_index, value=value)
        _style_row(ws, row_index, 3, font_size=10, height=78)

    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 66
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_DIR / "12.项目组成员分工.xlsx")
    print("saved 12")


if __name__ == "__main__":
    build_issues()
    build_members()
