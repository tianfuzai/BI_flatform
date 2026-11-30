"""按学校模板生成提交文档的公共渲染器。

模板里是往届项目的完整内容，直接改文字会留下痕迹，所以这里保留
封面、修订记录、目录页和页眉页脚，把正文整体清空后按章节重写。

用法：
    doc = open_template("5.系统构架设计说明书")
    fill_cover(doc, {...})
    reset_body(doc)
    h1(doc, "1 简介")
    p(doc, "……")
    doc.save("...")
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.text.paragraph import Paragraph
from lxml import etree

TEMPLATE_DIR = Path(r"C:\Users\Lenovo\Desktop\综合实训作品模版")
TEMPLATE_CACHE = Path(r"C:\Users\Lenovo\AppData\Local\Temp\bi_tpl")

PROJECT = "智能BI数据洞察与报告生成平台"
DOC_CODE = "BI2026SR"
VERSION = "1.0"
TODAY = "2026-11-30"
DEPT = "第十五组"
AUTHOR = "刘泽廷"
REVIEWER = "李东哲"


def _remove_heading_numbering(doc: Document) -> None:
    """模板的标题样式带自动编号，正文里我们手写编号，避免目录出现“1. 1 简介”。"""
    for name in ("Heading 1", "Heading 2", "Heading 3"):
        try:
            style = doc.styles[name]
        except KeyError:
            continue
        ppr = style.element.pPr
        if ppr is not None and ppr.numPr is not None:
            ppr.remove(ppr.numPr)


def _fix_cover_column(doc: Document, suffix: str) -> None:
    """封面左侧竖条里是 DOCPROPERTY 域，属性丢了会显示“错误！未知的文档属性名称”。"""
    if not doc.tables:
        return
    seen = set()
    for row in doc.tables[0].rows:
        for cell in row.cells:
            if id(cell._tc) in seen:
                continue
            seen.add(id(cell._tc))
            if "DOCPROPERTY" not in cell._tc.xml:
                continue
            for para in cell.paragraphs[1:]:
                para._element.getparent().remove(para._element)
            first = cell.paragraphs[0]
            first.text = "分类：内部资料"
            for line in ["使用者：项目组",
                         f"文档编号：{DOC_CODE}{suffix}",
                         "第十五组"]:
                cell.add_paragraph(line)


LEGACY_PROJECTS = ("虚拟仿真实训教学管理及资源共享云平台",
                   "虚拟仿真实训教学管理及资源共享",
                   "个性化语音聊天助手",
                   "个性化语音助手",
                   "个性化聊天助手",
                   "智能语音聊天助手",
                   "MagicMirror")

DOC_TITLE_PATTERN = re.compile(
    r"(规约|说明书|计划书|计划|用例|日志|报告|纪要|跟踪表|分工|配置管理)")


def _fix_cover_titles(doc: Document, doc_title: str, suffix: str) -> None:
    """封面主标题、文档名、版本号都在第一个表格里，按内容和样式定位后整段替换。"""
    if not doc.tables:
        return
    cover = doc.tables[0]
    for row in cover.rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                if any(old in text for old in LEGACY_PROJECTS) and "项目编号" not in text:
                    _set_para_text(para, PROJECT)
                elif text.startswith("项目编号"):
                    _set_para_text(para, f"项目编号: {DOC_CODE}{suffix}")
                elif text.lower().startswith("version"):
                    _set_para_text(para, f"Version: {VERSION}")
                elif para.style.name == "Title" and DOC_TITLE_PATTERN.search(text):
                    _set_para_text(para, doc_title)


def _fix_cover_people(doc: Document) -> None:
    """撰写人、评审人这两行不同模板填的人不一样，按标签重写值。"""
    if not doc.tables:
        return
    for row in doc.tables[0].rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                compact = para.text.replace(" ", "")
                if "撰写人" in compact and "签名" in compact:
                    label = para.text.split("：")[0] + "："
                    _set_para_text(para, label + "      " + AUTHOR)
                elif "评审负责人" in compact:
                    label = para.text.split("：")[0] + "："
                    _set_para_text(para, label + "      " + REVIEWER)


def _fix_cover_dates(doc: Document) -> None:
    """模板里日期写法不统一，还有被拆成两个 run 的，按整段正则统一。"""
    if not doc.tables:
        return
    pattern = re.compile(r"202[0-5]-\d{1,2}-\d{1,3}")
    for row in doc.tables[0].rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                text = para.text
                if not text or not pattern.search(text):
                    continue
                new = pattern.sub(TODAY, text)
                if new != text:
                    _set_para_text(para, new)


def _set_para_text(para, text: str) -> None:
    """保留第一个 run 的字体格式，其余清空。"""
    if para.runs:
        para.runs[0].text = text
        for run in para.runs[1:]:
            run.text = ""
    else:
        para.add_run(text).font.size = Pt(12)


def _strip_cover_outline(doc: Document) -> None:
    """封面里的“项目承担部门”等段落带大纲级别，会被目录抓进去，清掉。"""
    if not doc.tables:
        return
    for row in doc.tables[0].rows:
        for cell in row.cells:
            for para in cell.paragraphs:
                ppr = para._element.pPr
                if ppr is not None:
                    level = ppr.find(qn("w:outlineLvl"))
                    if level is not None:
                        ppr.remove(level)


def _accept_revisions(doc: Document) -> None:
    """模板里残留了别人的修订标记（页眉里能看到作者名），统一接受插入、丢弃删除。"""
    roots = [doc.element.body]
    for section in doc.sections:
        for part in (section.header, section.footer,
                     section.first_page_header, section.first_page_footer):
            roots.append(part._element)
    for root in roots:
        for ins in list(root.iter(qn("w:ins"))):
            parent = ins.getparent()
            if parent is None:
                continue
            index = parent.index(ins)
            for child in list(ins):
                parent.insert(index, child)
                index += 1
            parent.remove(ins)
        for dele in list(root.iter(qn("w:del"))):
            parent = dele.getparent()
            if parent is not None:
                parent.remove(dele)


def _replace_all_text(doc: Document, old: str, new: str) -> None:
    """正文和页眉页脚一起换，封面竖条里的公司名不是域，单独处理。"""
    roots = [doc.element.body]
    for section in doc.sections:
        for part in (section.header, section.footer,
                     section.first_page_header, section.first_page_footer):
            roots.append(part._element)
    for root in roots:
        for node in root.iter(qn("w:t")):
            if node.text and old in node.text:
                node.text = node.text.replace(old, new)


def _clean_legacy_footer(doc: Document) -> None:
    """页脚里留着往届公司的地址和电话，连带页码一起清空。"""
    for section in doc.sections:
        for part in (section.footer, section.first_page_footer,
                     section.even_page_footer):
            for p_el in list(part._element.iter(qn("w:p"))):
                text = "".join(t.text or "" for t in p_el.iter(qn("w:t")))
                if any(key in text for key in ("Add", "Tel", "四川华迪")):
                    for child in list(p_el):
                        if child.tag != qn("w:pPr"):
                            p_el.remove(child)


def _remove_legacy_logo(doc: Document) -> None:
    """封面右下角是往届公司的标志，有 VML 也有 DrawingML 两种写法，都在文档开头。"""
    from lxml import etree
    for el in list(doc.element.body.iterchildren())[:8]:
        for pict in list(el.iter(qn("w:pict"))):
            xml = etree.tostring(pict, encoding="unicode")
            if "华迪" in xml or "Hwadee" in xml:
                run = pict.getparent()
                run.getparent().remove(run)
        for drawing in list(el.iter(qn("w:drawing"))):
            run = drawing.getparent()
            if run is not None and run.getparent() is not None:
                run.getparent().remove(run)


def _set_core_properties(doc: Document, doc_title: str) -> None:
    """页眉里的标题域取的是文档属性，属性不改，页眉会残留上一份文档的名字。"""
    props = doc.core_properties
    props.title = doc_title
    props.subject = PROJECT
    props.author = AUTHOR
    props.last_modified_by = AUTHOR
    props.comments = f"{PROJECT} 综合实训提交材料"


def open_template(name: str) -> Document:
    """优先用转好的 docx 副本，没有再回退到原 .doc（此时需要先转换）。"""
    path = TEMPLATE_CACHE / f"{name}.docx"
    if not path.exists():
        raise FileNotFoundError(f"模板还没转成 docx：{path}，先用 Word 另存一份")
    return Document(str(path))


def _set_cell_text(cell, text: str) -> None:
    """保留单元格原有段落格式，只换文字。"""
    if not cell.paragraphs:
        cell.text = text
        return
    first = cell.paragraphs[0]
    if first.runs:
        first.runs[0].text = text
        for run in first.runs[1:]:
            run.text = ""
    else:
        first.add_run(text)


def _replace_in_paragraph(para, old: str, new: str) -> bool:
    """优先在单个 run 内替换，实在跨 run 了才整段重写。"""
    for run in para.runs:
        if old in run.text:
            run.text = run.text.replace(old, new)
            return True
    if old in para.text:
        para.text = para.text.replace(old, new)
        return True
    return False


def _replace_in_cell(cell, old: str, new: str) -> None:
    for para in cell.paragraphs:
        _replace_in_paragraph(para, old, new)


def _find_info_table(doc: Document):
    """有的模板这张表在第二个，有的在第三个，按内容找。"""
    for tbl in doc.tables:
        if len(tbl.columns) != 1:
            continue
        first = tbl.rows[0].cells[0].text.strip() if tbl.rows else ""
        if first.startswith("标题"):
            return tbl
    return None


def _find_history_table(doc: Document):
    for tbl in doc.tables:
        if len(tbl.columns) < 4 or not tbl.rows:
            continue
        head = "".join(cell.text for cell in tbl.rows[0].cells)
        if "日期" in head and "版本" in head and "作者" in head:
            return tbl
    return None


def _fix_header_texts(doc: Document, doc_title: str) -> None:
    """模板页眉里有往届项目名和“<项目名称>”占位，统一换成当前项目。"""
    for section in doc.sections:
        for part in (section.header, section.footer,
                     section.first_page_header, section.first_page_footer,
                     section.even_page_header, section.even_page_footer):
            for node in part._element.iter(qn("w:t")):
                if not node.text:
                    continue
                text = node.text
                for old in LEGACY_PROJECTS:
                    text = text.replace(old, PROJECT)
                if "<项目名称>" in text:
                    text = text.replace("<项目名称>", PROJECT)
                node.text = text
            # 页眉常放在无边框表格里，逐段（含表格内）按短文本规则替换
            for p_el in part._element.iter(qn("w:p")):
                para = Paragraph(p_el, part)
                plain = para.text.strip()
                xml_str = etree.tostring(p_el, encoding="unicode")
                # 右侧项目名是 DOCPROPERTY 域，引用的是模板自定义属性，
                # 只改域结果没用，Word 更新域又会覆盖，直接把域整段换成静态文本
                if "DOCPROPERTY" in xml_str:
                    for child in list(p_el):
                        if child.tag != qn("w:pPr"):
                            p_el.remove(child)
                    para.add_run(f"<{PROJECT}>")
                    continue
                if not plain:
                    continue
                if "<项目名称>" in plain:
                    para.text = PROJECT
                    continue
                if len(plain) > 14 or plain == PROJECT:
                    continue
                if re.fullmatch(r"[\d\s第页共/-]+", plain):
                    continue
                if "instrText" in xml_str or "fldChar" in xml_str:
                    continue
                para.text = doc_title


def fill_cover(doc: Document, doc_title: str, doc_code_suffix: str = "") -> None:
    """替换封面表格里的往届信息。"""
    _set_core_properties(doc, doc_title)
    _remove_heading_numbering(doc)
    _fix_cover_column(doc, doc_code_suffix)
    _fix_header_texts(doc, doc_title)
    _fix_cover_titles(doc, doc_title, doc_code_suffix)
    _strip_cover_outline(doc)
    _remove_legacy_logo(doc)
    _accept_revisions(doc)
    _replace_all_text(doc, "四川华迪信息技术有限公司", DEPT)
    _clean_legacy_footer(doc)
    _fix_cover_people(doc)
    if not doc.tables:
        return
    cover = doc.tables[0]
    mapping = {
        "HD20221101SR005": f"{DOC_CODE}{doc_code_suffix}",
        "HD20221101SR0": DOC_CODE,
        "人工智能一班五组": DEPT,
        "张恣豪": AUTHOR,
        "李昆伦": REVIEWER,
        "李昆仑": REVIEWER,
        "王艺杰": AUTHOR,
        "殷恒": REVIEWER,
    }
    for row in cover.rows:
        for cell in row.cells:
            for old in LEGACY_PROJECTS:
                _replace_in_cell(cell, old, PROJECT)
            for old, new in mapping.items():
                _replace_in_cell(cell, old, new)
            # 各份模板的项目编号前缀不一样，统一按 HD 开头的老编号替换
            for para in cell.paragraphs:
                for run in para.runs:
                    if re.search(r"HD[A-Z0-9]{6,}", run.text):
                        run.text = re.sub(r"HD[A-Z0-9]{6,}",
                                          f"{DOC_CODE}{doc_code_suffix}", run.text)

    info = _find_info_table(doc)
    if info is not None:
        for row in info.rows:
            cell = row.cells[0]
            label = cell.text.strip()
            if label.startswith("标题"):
                _set_cell_text(cell, f"标题: {doc_title}")
            elif label.startswith("作者"):
                _set_cell_text(cell, f"作者: {AUTHOR}")
            elif label.startswith("创建日期"):
                _set_cell_text(cell, f"创建日期: {TODAY}")
            elif label.startswith("上次更新日期"):
                _set_cell_text(cell, f"上次更新日期: {TODAY}")
            elif label.startswith("版本"):
                _set_cell_text(cell, f"版本: version {VERSION}")
            elif label.startswith("部门名称"):
                _set_cell_text(cell, f"部门名称: {DEPT}")

    history = _find_history_table(doc)
    if history is not None and len(history.rows) > 1:
        for old_row in list(history.rows)[1:]:
            history._tbl.remove(old_row._tr)
        row = history.add_row()
        values = [TODAY, f"V{VERSION}", "首次编写，按模板章节完成初稿", AUTHOR]
        for index, value in enumerate(values[:len(row.cells)]):
            _set_cell_text(row.cells[index], value)

    # 封面加长后会把“文档信息”表顶到页底，必要时强制另起一页；
    # 有的模板本来就有分页符，再加会多出一张空白页，先探测
    for para in doc.paragraphs:
        if para.text.strip() != "文档信息":
            continue
        # 段落自己就带“段前分页”的，别再叠一层
        own_xml = etree.tostring(para._element, encoding="unicode")
        if "pageBreakBefore" in own_xml or 'w:type="page"' in own_xml:
            break
        prev = para._element.getprevious()
        has_break = False
        for _ in range(4):
            if prev is None:
                break
            xml = etree.tostring(prev, encoding="unicode")
            if 'w:type="page"' in xml or "w:sectPr" in xml:
                has_break = True
                break
            prev = prev.getprevious()
        if not has_break:
            para.paragraph_format.page_break_before = True
        break

    _fix_cover_dates(doc)


def _iter_text(element) -> str:
    return "".join(node.text or "" for node in element.iter(qn("w:t")))


def clear_all(doc: Document) -> None:
    """没有封面的模板（如测试日志）直接把正文全部清空，只保留最后一节的 sectPr。"""
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))
    for element in list(body.iterchildren()):
        if element is sect:
            continue
        body.remove(element)


def reset_body(doc: Document) -> None:
    """删除静态目录项和正文，保留封面表格、目录标题与最后的 sectPr。"""
    body = doc.element.body
    sect = body.find(qn("w:sectPr"))

    # 静态目录项（toc 1 / toc 2）没有域，删掉后换成自动目录
    toc_anchor = None
    for para in list(doc.paragraphs):
        text = para.text.strip().replace(" ", "")
        if text in ("目录", "目 录") and toc_anchor is None:
            toc_anchor = para
    # 有的模板把“目录”两个字放在 1x1 表格里，段落里找不到
    toc_table = None
    if toc_anchor is None:
        for tbl in doc.tables:
            text = "".join(cell.text for row in tbl.rows
                           for cell in row.cells).strip().replace(" ", "")
            if text == "目录":
                toc_table = tbl
                break
    for para in list(doc.paragraphs):
        if para.style.name.lower().startswith("toc"):
            if toc_anchor is not None and para._element is toc_anchor._element:
                continue
            body.remove(para._element)

    start = None
    for para in doc.paragraphs:
        if para.style.name == "Heading 1":
            start = para._element
            break
    if start is not None:
        removing = False
        for element in list(body.iterchildren()):
            if element is sect:
                continue
            if element is start:
                removing = True
            if removing:
                body.remove(element)

    # 删掉正文后可能留下连续空段落，顺手清理目录标题后面的空行
    if toc_anchor is not None:
        add_toc(toc_anchor)
    elif toc_table is not None:
        add_toc(toc_table._tbl)


def add_toc(anchor) -> None:
    """在“目 录”标题后插入 TOC 域，保存时由 Word 更新出页码。

    anchor 可以是段落，也可以是包着“目录”字样的表格。
    """
    para = OxmlElement("w:p")
    run = OxmlElement("w:r")

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-2" \\h \\z \\u '
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "（打开后按 F9 更新目录）"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")

    for node in (begin, instr, separate, text, end):
        run.append(node)
    para.append(run)
    element = getattr(anchor, "_element", anchor)
    element.addnext(para)


def _style_body(doc: Document) -> None:
    """正文统一宋体小四、1.5 倍行距、首行缩进两字符。"""
    if "BI正文" in [style.name for style in doc.styles]:
        return
    from docx.enum.style import WD_STYLE_TYPE

    style = doc.styles.add_style("BI正文", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(12)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
    paragraph = style.paragraph_format
    paragraph.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    paragraph.first_line_indent = Pt(24)
    paragraph.space_after = Pt(0)


def h1(doc: Document, text: str):
    para = doc.add_paragraph(text, style="Heading 1")
    # 第一个标题如果紧跟在目录后面，让正文另起一页；已经分过节的就不重复加
    others = [item for item in doc.paragraphs if item._element is not para._element]
    if all(item.style.name != "Heading 1" for item in others):
        prev = para._element.getprevious()
        has_break = False
        toc_near = False
        for _ in range(4):
            if prev is None:
                break
            xml = etree.tostring(prev, encoding="unicode")
            if "sectPr" in xml or 'w:type="page"' in xml:
                has_break = True
                break
            if "TOC \\o" in xml or "F9 更新目录" in xml:
                toc_near = True
            prev = prev.getprevious()
        if toc_near and not has_break:
            para.paragraph_format.page_break_before = True
    return para


def h2(doc: Document, text: str):
    return doc.add_paragraph(text, style="Heading 2")


def p(doc: Document, text: str, indent: bool = True):
    _style_body(doc)
    para = doc.add_paragraph(text, style="BI正文")
    if not indent:
        para.paragraph_format.first_line_indent = Pt(0)
    return para


def bullets(doc: Document, items: list[str]) -> None:
    _style_body(doc)
    for item in items:
        para = doc.add_paragraph(item, style="BI正文")
        para.paragraph_format.first_line_indent = Pt(0)
        para.paragraph_format.left_indent = Pt(24)
        para.runs[0].text = "· " + item if para.runs else item


def _set_table_borders(tbl) -> None:
    """模板里没有 Table Grid 样式，直接给表格加细边框。"""
    tbl_pr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "808080")
        borders.append(element)
    tbl_pr.append(borders)


def table(doc: Document, header: list[str], rows: list[list[str]],
          widths: list[float] | None = None, font_size: float = 9):
    _style_body(doc)
    tbl = doc.add_table(rows=1, cols=len(header))
    _set_table_borders(tbl)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl._tbl.tblPr.append(layout)
    for index, text in enumerate(header):
        cell = tbl.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
        run.font.size = Pt(font_size)
        run.font.name = "宋体"
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for values in rows:
        cells = tbl.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = ""
            run = cells[index].paragraphs[0].add_run(str(value))
            run.font.size = Pt(font_size)
            run.font.name = "宋体"
            run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
    if widths:
        for row in tbl.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    # 表格后留一点间距，避免和下一段贴在一起
    doc.add_paragraph()
    return tbl


def caption(doc: Document, text: str) -> None:
    para = doc.add_paragraph(text)
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = para.runs[0] if para.runs else para.add_run(text)
    run.font.size = Pt(10.5)
    run.font.name = "宋体"
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")


def code_block(doc: Document, text: str) -> None:
    para = doc.add_paragraph()
    para.paragraph_format.left_indent = Pt(24)
    run = para.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
