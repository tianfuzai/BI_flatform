/* 报告页：生成、列表、预览、正文编辑、版本回溯、导出 */

let currentReport = null;
let editing = false;

function mdToHtml(markdown) {
  const lines = String(markdown || "").split("\n");
  let html = "";
  let tableRows = [];

  const flushTable = () => {
    if (!tableRows.length) return;
    const head = tableRows[0];
    const body = tableRows.slice(1);
    html += "<table><thead><tr>" + head.map(c => `<th>${escapeHtml(c)}</th>`).join("") + "</tr></thead><tbody>";
    body.forEach(row => {
      html += "<tr>" + row.map(c => `<td>${escapeHtml(c)}</td>`).join("") + "</tr>";
    });
    html += "</tbody></table>";
    tableRows = [];
  };

  lines.forEach(raw => {
    const line = raw.trim();
    if (line.startsWith("|")) {
      const cells = line.replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
      if (cells.every(c => /^[-: ]+$/.test(c))) return;
      tableRows.push(cells);
      return;
    }
    flushTable();

    if (line.startsWith("# ")) {
      // 页面标题区已经显示过报告标题，正文里的一级标题不再重复渲染
      return;
    } else if (line.startsWith("## ")) {
      html += `<h3 style="margin:18px 0 8px;">${escapeHtml(line.slice(3))}</h3>`;
    } else if (line.startsWith("- ")) {
      html += `<div style="padding-left:12px;">- ${escapeHtml(line.slice(2))}</div>`;
    } else if (/^\d+\.\s/.test(line)) {
      html += `<div style="padding-left:12px;">${escapeHtml(line)}</div>`;
    } else if (line) {
      html += `<p style="margin:8px 0;line-height:1.9;">${escapeHtml(line)}</p>`;
    }
  });
  flushTable();
  return html;
}

function statusTag(status) {
  return status === "published"
    ? '<span class="tag">已发布</span>'
    : '<span class="tag gray">草稿</span>';
}

async function loadReports() {
  const box = document.getElementById("reportList");
  try {
    const rows = await api("/api/reports");
    if (!rows.length) {
      box.innerHTML = '<div class="empty">还没有报告，先在上面的表单生成一份</div>';
      return;
    }
    box.innerHTML = `
      <table>
        <thead><tr><th>标题</th><th>期间</th><th>状态</th><th>作者</th><th>生成时间</th><th>更新时间</th><th>操作</th></tr></thead>
        <tbody>
          ${rows.map(r => `<tr>
            <td>${escapeHtml(r.title)}</td>
            <td>${escapeHtml(r.period || "")}</td>
            <td>${statusTag(r.status)}</td>
            <td>${escapeHtml(r.author || "")}</td>
            <td>${escapeHtml(r.created_at || "")}</td>
            <td>${escapeHtml(r.updated_at || "")}</td>
            <td>
              <button class="btn small secondary" onclick="preview(${r.id})">预览</button>
              ${r.can_edit ? `<button class="btn small secondary" onclick="preview(${r.id}, true)">编辑</button>` : ""}
              <a class="btn small secondary" href="/api/reports/${r.id}/export">导出</a>
              <button class="btn small danger" onclick="removeReport(${r.id})">删除</button>
            </td>
          </tr>`).join("")}
        </tbody>
      </table>`;
  } catch (error) {
    box.innerHTML = `<div class="empty">加载失败：${escapeHtml(error.message)}</div>`;
  }
}

async function preview(id, startEditAfter = false) {
  try {
    const data = await api(`/api/reports/${id}`);
    currentReport = data;
    document.getElementById("previewPanel").style.display = "block";
    document.getElementById("previewTitle").textContent = data.title;
    document.getElementById("previewMeta").textContent =
      `${data.period || ""} · ${statusText(data.status)} · 作者 ${data.author || ""} · 更新 ${data.updated_at || data.created_at || ""}`;
    document.getElementById("previewBody").innerHTML = mdToHtml(data.content_md);
    const editBtn = document.getElementById("editBtn");
    editBtn.disabled = !data.can_edit;
    editBtn.textContent = data.can_edit ? "编辑正文" : "只读（非作者）";
    document.getElementById("previewPanel").scrollIntoView({ behavior: "smooth" });
    if (startEditAfter && data.can_edit) startEdit();
  } catch (error) {
    toast(error.message, true);
  }
}

function statusText(status) {
  return status === "published" ? "已发布" : "草稿";
}

function startEdit() {
  if (!currentReport) return;
  if (!currentReport.can_edit) {
    toast("只能编辑自己生成的报告", true);
    return;
  }
  editing = true;
  document.getElementById("editorTitle").value = currentReport.title || "";
  document.getElementById("editorStatus").value = currentReport.status || "draft";
  document.getElementById("editorContent").value = currentReport.content_md || "";
  document.getElementById("editorMeta").textContent = `报告 #${currentReport.id}`;
  document.getElementById("editorPanel").style.display = "block";
  document.getElementById("editorPanel").scrollIntoView({ behavior: "smooth" });
}

function cancelEdit() {
  editing = false;
  document.getElementById("editorPanel").style.display = "none";
}

async function saveReport(extra = {}) {
  if (!currentReport) return;
  const title = document.getElementById("editorTitle").value.trim();
  const content = document.getElementById("editorContent").value;
  const status = document.getElementById("editorStatus").value;
  if (!title) return toast("标题不能为空", true);
  if (!content.trim()) return toast("正文不能为空", true);
  if (content.length > 100000) return toast("正文超过 10 万字符", true);

  try {
    const data = await api(`/api/reports/${currentReport.id}`, {
      method: "PUT",
      body: JSON.stringify(Object.assign({ title, content_md: content, status }, extra)),
    });
    currentReport = data;
    editing = false;
    document.getElementById("editorPanel").style.display = "none";
    toast("已保存，旧版本已留档");
    await loadReports();
    await preview(currentReport.id);
  } catch (error) {
    toast(error.message, true);
  }
}

async function togglePublish() {
  if (!currentReport) return;
  if (document.getElementById("editorPanel").style.display === "none") startEdit();
  const next = currentReport.status === "published" ? "draft" : "published";
  const label = next === "published" ? "发布" : "撤回为草稿";
  if (!confirm(`确认${label}这份报告吗?`)) return;
  document.getElementById("editorStatus").value = next;
  await saveReport({ status: next });
}

/* ---------------- 版本历史 ---------------- */
async function loadRevisions() {
  if (!currentReport) return;
  try {
    const rows = await api(`/api/reports/${currentReport.id}/revisions`);
    const body = document.getElementById("revisionBody");
    if (!rows.length) {
      body.innerHTML = '<div class="empty">还没有历史版本，第一次保存修改后才会产生</div>';
    } else {
      body.innerHTML = `
        <table>
          <thead><tr><th>版本</th><th>保存人</th><th>保存时间</th><th>正文字数</th><th>操作</th></tr></thead>
          <tbody>
            ${rows.map(r => `<tr>
              <td>#${r.id}</td>
              <td>${escapeHtml(r.editor || "")}</td>
              <td>${escapeHtml(r.created_at || "")}</td>
              <td>${r.content_length || 0}</td>
              <td>
                <button class="btn small secondary" onclick="viewRevision(${r.id})">查看</button>
                <button class="btn small secondary" onclick="restoreRevision(${r.id})">恢复到编辑器</button>
              </td>
            </tr>`).join("")}
          </tbody>
        </table>`;
    }
    document.getElementById("revisionModal").classList.add("show");
    document.getElementById("revisionModal").setAttribute("aria-hidden", "false");
  } catch (error) {
    toast(error.message, true);
  }
}

function closeRevisions() {
  document.getElementById("revisionModal").classList.remove("show");
  document.getElementById("revisionModal").setAttribute("aria-hidden", "true");
}

async function viewRevision(revisionId) {
  if (!currentReport) return;
  try {
    const data = await api(`/api/reports/${currentReport.id}/revisions/${revisionId}`);
    closeRevisions();
    document.getElementById("previewPanel").style.display = "block";
    document.getElementById("previewTitle").textContent = `${currentReport.title}（历史版本 #${revisionId}）`;
    document.getElementById("previewMeta").textContent = `保存人 ${data.editor || ""} · ${data.created_at || ""}`;
    document.getElementById("previewBody").innerHTML = mdToHtml(data.content_md);
    document.getElementById("previewPanel").scrollIntoView({ behavior: "smooth" });
  } catch (error) {
    toast(error.message, true);
  }
}

async function restoreRevision(revisionId) {
  if (!currentReport) return;
  try {
    const data = await api(`/api/reports/${currentReport.id}/revisions/${revisionId}`);
    closeRevisions();
    startEdit();
    document.getElementById("editorContent").value = data.content_md || "";
    toast("已加载历史正文，点保存才会覆盖当前版本");
  } catch (error) {
    toast(error.message, true);
  }
}

async function removeReport(id) {
  if (!confirm("确认删除这份报告吗?删除后导出的 Word 也会删掉。")) return;
  try {
    await api(`/api/reports/${id}`, { method: "DELETE" });
    toast("已删除");
    document.getElementById("previewPanel").style.display = "none";
    document.getElementById("editorPanel").style.display = "none";
    if (currentReport && currentReport.id === id) currentReport = null;
    loadReports();
  } catch (error) {
    toast(error.message, true);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  loadReports();

  // 编辑中切走页面时提示未保存，避免手滑丢掉正文
  window.addEventListener("beforeunload", (event) => {
    if (editing) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  document.getElementById("reportForm").onsubmit = async (event) => {
    event.preventDefault();
    const title = document.getElementById("title").value.trim();
    const question = document.getElementById("question").value.trim();
    if (!title) return toast("标题不能为空", true);
    try {
      const data = await api("/api/reports", {
        method: "POST",
        body: JSON.stringify({ title, question }),
      });
      toast("报告已生成");
      await loadReports();
      if (data && data.id) preview(data.id);
    } catch (error) {
      toast(error.message, true);
    }
  };
});
