"""报告接口：生成、列表、详情、导出 Word。"""

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..audit import record as audit_record
from ..deps import bind_enterprise, current_user
from ..services import report_service

router = APIRouter(prefix="/api/reports", tags=["分析报告"])


class GenerateBody(BaseModel):
    title: str
    question: str = ""


class UpdateBody(BaseModel):
    title: str | None = None
    content_md: str | None = None
    status: str | None = None


VALID_STATUS = {"draft", "published"}
MAX_CONTENT = 100000


def _can_edit(report: dict, user: dict) -> bool:
    """作者本人或管理员可以编辑；其他同事只读。"""
    return user["role"] == "admin" or int(report.get("author_id") or 0) == int(user["id"])


def _visible(report: dict, user: dict) -> None:
    """报告按企业可见，跨企业的报告一律当不存在处理，不暴露别人家的内容。"""
    enterprise_id = user.get("enterprise_id")
    if not enterprise_id:
        raise HTTPException(status_code=403, detail="账号未分配企业，无法查看报告")
    owner_enterprise = report.get("enterprise_id")
    # 旧数据或后台异常写入可能留下 enterprise_id 为空的报告；这种报告没有合法数据范围，
    # 不能因为 NULL 为假就放行，否则按 id 就能跨企业读到。
    if not owner_enterprise or int(enterprise_id) != int(owner_enterprise):
        raise HTTPException(status_code=404, detail="报告不存在")


@router.get("")
def list_reports(user: dict = Depends(current_user)):
    rows = report_service.list_reports(enterprise_id=user.get("enterprise_id"))
    for row in rows:
        row["can_edit"] = _can_edit(row, user)
    return rows


@router.post("")
def create_report(body: GenerateBody, request: Request, user: dict = Depends(current_user)):
    title = body.title.strip()
    question = body.question.strip()
    if not title:
        raise HTTPException(status_code=400, detail="报告标题不能为空")
    if len(title) > 60:
        raise HTTPException(status_code=400, detail="标题过长")
    if len(question) > 200:
        raise HTTPException(status_code=400, detail="关联问题请控制在 200 字以内")
    bind_enterprise(user)
    result = report_service.generate(
        title, question, author=user.get("display_name") or "系统", author_id=user["id"]
    )
    audit_record("create", user, "reports", result.get("id"), detail=title,
                 ip=request.client.host if request.client else "")
    return result


@router.get("/{report_id}")
def detail(report_id: int, user: dict = Depends(current_user)):
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    report["can_edit"] = _can_edit(report, user)
    return report


@router.put("/{report_id}")
def update_report(report_id: int, body: UpdateBody, request: Request,
                  user: dict = Depends(current_user)):
    """编辑报告标题、正文和发布状态；保存前把旧正文留一份版本快照。"""
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    if not _can_edit(report, user):
        raise HTTPException(status_code=403, detail="只能编辑自己生成的报告")

    title = body.title.strip() if body.title is not None else None
    if title is not None:
        if not title:
            raise HTTPException(status_code=400, detail="报告标题不能为空")
        if len(title) > 60:
            raise HTTPException(status_code=400, detail="标题过长")
    content = body.content_md
    if content is not None:
        if not content.strip():
            raise HTTPException(status_code=400, detail="报告正文不能为空")
        if len(content) > MAX_CONTENT:
            raise HTTPException(status_code=400, detail="报告正文过长")
    status = body.status.strip() if body.status is not None else None
    if status is not None and status not in VALID_STATUS:
        raise HTTPException(status_code=400, detail="报表状态只能是 draft 或 published")

    # 只有标题或正文真的变了才留版本，单纯改发布状态不该刷出一堆空快照
    if ((title is not None and title != (report.get("title") or ""))
            or (content is not None and content != (report.get("content_md") or ""))):
        report_service.save_revision(report, user)
    report_service.update(report_id, title=title, content_md=content, status=status)
    audit_record("update", user, "reports", report_id,
                 detail=f"编辑报告：{report.get('title', '')}",
                 ip=request.client.host if request.client else "")
    return report_service.get(report_id)


@router.get("/{report_id}/revisions")
def revisions(report_id: int, user: dict = Depends(current_user)):
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    return report_service.list_revisions(report_id)


@router.get("/{report_id}/revisions/{revision_id}")
def revision_detail(report_id: int, revision_id: int, user: dict = Depends(current_user)):
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    item = report_service.get_revision(report_id, revision_id)
    if not item:
        raise HTTPException(status_code=404, detail="版本不存在")
    return item


@router.delete("/{report_id}")
def delete(report_id: int, request: Request, user: dict = Depends(current_user)):
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    # 报告是全公司共享的，但删除只允许作者本人或管理员；作者按不可变的 user id 判断，
    # 不能按显示名，否则同名或改过显示名就能删别人的报告。
    if user["role"] != "admin" and int(report.get("author_id") or 0) != int(user["id"]):
        raise HTTPException(status_code=403, detail="只能删除自己生成的报告")
    report_service.delete(report_id)
    audit_record("delete", user, "reports", report_id, detail=report.get("title", ""),
                 ip=request.client.host if request.client else "")
    return {"ok": True}


@router.get("/{report_id}/export")
def export(report_id: int, request: Request, user: dict = Depends(current_user)):
    report = report_service.get(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="报告不存在")
    _visible(report, user)
    path = report_service.export_docx(report)
    audit_record("export", user, "reports", report_id, detail=report.get("title", ""),
                 ip=request.client.host if request.client else "")
    safe_title = re.sub(r'[\\/:*?"<>|\r\n]+', "_", report["title"]).strip() or f"report_{report_id}"
    filename = f"{safe_title}.docx"
    return FileResponse(path, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=filename)
