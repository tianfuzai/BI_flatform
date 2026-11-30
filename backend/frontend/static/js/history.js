/* 问数历史页：分页列表、全企业范围（管理员）、详情和再问一次 */

let historyState = { page: 1, size: 20, total: 0, scope: "mine" };

function statusText(status) {
  const map = { ok: "成功", clarify: "需要澄清", error: "失败", denied: "被拦截" };
  return map[status] || status || "—";
}

function statusTag(status) {
  if (status === "ok") return '<span class="tag">成功</span>';
  if (status === "clarify") return '<span class="tag gray">澄清</span>';
  return '<span class="tag warn">' + escapeHtml(statusText(status)) + '</span>';
}

async function loadHistory(page = 1) {
  const box = document.getElementById("historyList");
  const meta = document.getElementById("historyMeta");
  historyState.page = page;
  box.innerHTML = '<div class="empty">加载中 ...</div>';
  try {
    const query = new URLSearchParams({
      page: String(page), size: String(historyState.size), scope: historyState.scope,
    });
    const data = await api(`/api/history?${query}`);
    historyState.total = data.total;
    const pages = Math.max(1, Math.ceil(data.total / data.size));
    meta.textContent = `共 ${data.total} 条 · 第 ${data.page}/${pages} 页`;

    if (!data.items.length) {
      box.innerHTML = '<div class="empty">还没有提问记录，去智能问数问一句试试</div>';
      document.getElementById("historyPager").innerHTML = "";
      return;
    }

    box.innerHTML = `
      <table>
        <thead><tr><th>问题</th><th>指标</th><th>行数</th><th>耗时</th><th>状态</th><th>时间</th><th>操作</th></tr></thead>
        <tbody>
          ${data.items.map(item => `<tr>
            <td>${escapeHtml(item.question)}</td>
            <td>${escapeHtml(item.metric_code || "—")}</td>
            <td>${item.row_count == null ? "—" : item.row_count}</td>
            <td>${item.elapsed_ms == null ? "—" : item.elapsed_ms + " ms"}</td>
            <td>${statusTag(item.status)}</td>
            <td>${escapeHtml(item.created_at || "")}</td>
            <td>
              <button class="btn small secondary" onclick="openDetail(${item.id})">详情</button>
              <a class="btn small secondary" href="/ask?q=${encodeURIComponent(item.question)}">再问一次</a>
            </td>
          </tr>`).join("")}
        </tbody>
      </table>`;

    document.getElementById("historyPager").innerHTML = `
      <button class="btn small secondary" ${page <= 1 ? "disabled" : ""} onclick="loadHistory(${page - 1})">上一页</button>
      <span class="hint">第 ${data.page} / ${pages} 页</span>
      <button class="btn small secondary" ${page >= pages ? "disabled" : ""} onclick="loadHistory(${page + 1})">下一页</button>`;
  } catch (error) {
    box.innerHTML = `<div class="empty">加载失败：${escapeHtml(error.message)}</div>`;
  }
}

async function openDetail(itemId) {
  try {
    const row = await api(`/api/history/${itemId}`);
    document.getElementById("detailBody").innerHTML = `
      <div class="answer">${escapeHtml(row.question)}</div>
      <div class="kv">
        <div><span>指标</span><b>${escapeHtml(row.metric_code || "—")}</b></div>
        <div><span>行数</span><b>${row.row_count == null ? "—" : row.row_count}</b></div>
        <div><span>耗时</span><b>${row.elapsed_ms == null ? "—" : row.elapsed_ms + " ms"}</b></div>
        <div><span>状态</span><b>${escapeHtml(statusText(row.status))}</b></div>
        <div><span>时间</span><b>${escapeHtml(row.created_at || "")}</b></div>
      </div>
      <div class="panel-head" style="margin:14px 0 8px;"><b>执行 SQL</b></div>
      <div class="sql-box">${escapeHtml(row.sql_text || "（这次没有生成 SQL）")}</div>
      <div class="panel-actions" style="margin-top:14px;">
        <a class="btn small" href="/ask?q=${encodeURIComponent(row.question)}">再问一次</a>
        <button class="btn small secondary" onclick="closeDetail()">关闭</button>
      </div>`;
    document.getElementById("detailModal").classList.add("show");
    document.getElementById("detailModal").setAttribute("aria-hidden", "false");
  } catch (error) {
    toast(error.message, true);
  }
}

function closeDetail() {
  document.getElementById("detailModal").classList.remove("show");
  document.getElementById("detailModal").setAttribute("aria-hidden", "true");
}

document.addEventListener("DOMContentLoaded", () => {
  loadHistory(1);
  document.getElementById("refreshBtn").onclick = () => loadHistory(historyState.page);
  const scopeAll = document.getElementById("scopeAll");
  if (scopeAll) {
    scopeAll.onchange = () => {
      historyState.scope = scopeAll.checked ? "all" : "mine";
      loadHistory(1);
    };
  }
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeDetail();
  });
});
