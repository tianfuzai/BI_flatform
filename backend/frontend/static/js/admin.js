/* 后台管理：多类对象共用一套表格和表单，字段定义集中在这里 */

const ROLE_TEXT = { admin: "管理员", analyst: "数据分析师", manager: "业务管理者" };
const ACTION_TEXT = { login: "登录", login_fail: "登录失败", create: "新增", update: "更新", delete: "删除", export: "导出" };

const RESOURCES = {
  enterprises: {
    label: "企业",
    fields: [
      { k: "name", label: "企业名称", required: true },
      { k: "code", label: "企业编码", required: true },
      { k: "industry", label: "所属行业" },
      { k: "contact", label: "联系人" },
      { k: "status", label: "状态（1 启用 / 0 停用）", type: "number", def: 1 },
    ],
    cols: ["id", "name", "code", "industry", "contact", "status"],
  },
  departments: {
    label: "部门",
    fields: [
      { k: "enterprise_id", label: "所属企业ID", type: "number", def: 1 },
      { k: "name", label: "部门名称", required: true },
      { k: "code", label: "部门编码" },
      { k: "manager", label: "负责人" },
      { k: "parent_id", label: "上级部门ID", type: "number", def: 0 },
      { k: "status", label: "状态", type: "number", def: 1 },
    ],
    cols: ["id", "enterprise_id", "name", "code", "manager", "parent_id", "status"],
  },
  datasources: {
    label: "数据源",
    fields: [
      { k: "enterprise_id", label: "所属企业ID", type: "number", def: 1 },
      { k: "name", label: "数据源名称", required: true },
      { k: "type", label: "类型（sqlite / mysql）", def: "sqlite" },
      { k: "host", label: "主机" },
      { k: "port", label: "端口", type: "number", def: 0 },
      { k: "db_name", label: "库名" },
      { k: "username", label: "账号" },
      { k: "status", label: "状态", type: "number", def: 1 },
      { k: "description", label: "说明", type: "textarea", full: true },
    ],
    cols: ["id", "name", "type", "host", "db_name", "status"],
  },
  metrics: {
    label: "业务指标",
    fields: [
      { k: "code", label: "指标编码", required: true },
      { k: "name", label: "指标名称", required: true },
      { k: "category", label: "分类（交易/盈利/客户/质量）" },
      { k: "expr", label: "聚合表达式（如 SUM(amount)）", required: true, full: true },
      { k: "table_name", label: "来源表", def: "sales_order" },
      { k: "base_where", label: "基础口径（如 status = 'paid'）" },
      { k: "unit", label: "单位（元 / % / 单 / 件 / 人）", def: "元" },
      { k: "aliases", label: "别名（竖线分隔）", full: true },
      { k: "definition", label: "业务定义", type: "textarea", full: true },
      { k: "formula", label: "计算公式", full: true },
      { k: "caliber", label: "统计口径说明", type: "textarea", full: true },
      { k: "dims", label: "可用维度" },
      { k: "status", label: "状态", type: "number", def: 1 },
    ],
    cols: ["id", "code", "name", "category", "unit", "status"],
  },
  dictionary: {
    label: "字段字典",
    fields: [
      { k: "table_name", label: "表名（如 sales_order）", required: true },
      { k: "column_name", label: "字段名", required: true },
      { k: "data_type", label: "字段类型", def: "TEXT" },
      { k: "comment", label: "业务含义（会进检索语料）", type: "textarea", full: true },
    ],
    cols: ["id", "table_name", "column_name", "data_type", "comment"],
  },
  faqs: {
    label: "常见问题",
    fields: [
      { k: "question", label: "问题", required: true, full: true },
      { k: "metric_code", label: "关联指标编码（可不填）" },
      { k: "category", label: "分类", def: "口径" },
      { k: "status", label: "状态", type: "number", def: 1 },
    ],
    cols: ["id", "question", "metric_code", "category", "status"],
  },
  knowledge: {
    label: "口径规则",
    fields: [
      { k: "title", label: "规则标题", required: true },
      { k: "content", label: "规则正文（会进检索语料）", required: true, type: "textarea", full: true },
      { k: "status", label: "状态", type: "number", def: 1 },
    ],
    cols: ["id", "title", "content", "status"],
  },
  reports: {
    label: "报表",
    fields: [
      { k: "title", label: "标题", required: true },
      { k: "period", label: "统计期间" },
      { k: "status", label: "状态（draft / published）", def: "draft" },
      { k: "content_md", label: "报告正文（Markdown，可留空）", type: "textarea", full: true },
    ],
    cols: ["id", "title", "period", "status", "author", "updated_at"],
  },
  users: {
    label: "用户",
    fields: [
      { k: "username", label: "登录账号", required: true },
      { k: "display_name", label: "显示名称" },
      { k: "role", label: "角色（admin / analyst / manager）", def: "analyst" },
      { k: "enterprise_id", label: "企业ID", type: "number", def: 1 },
      { k: "department_id", label: "部门ID", type: "number", def: 1 },
      { k: "status", label: "状态", type: "number", def: 1 },
    ],
    cols: ["id", "username", "display_name", "role", "status"],
  },
  audits: {
    label: "审计日志",
    fields: [],
    cols: ["id", "username", "action", "resource", "item_id", "detail", "ip", "created_at"],
    readonly: true,
  },
};

let currentResource = "enterprises";
let currentPage = 1;
let editingId = null;

function fieldsOf(resource) {
  const fields = RESOURCES[resource].fields.slice();
  if (resource === "users") {
    fields.push(editingId === null
      ? { k: "password", label: "初始密码（至少 6 位，创建后请告知本人）", required: true }
      : { k: "password", label: "重置密码（不填则不改，改了会让对方重新登录）" });
  }
  return fields;
}

function renderTabs() {
  const box = document.getElementById("resourceTabs");
  box.innerHTML = Object.entries(RESOURCES).map(([key, conf]) =>
    `<button class="${key === currentResource ? "active" : ""}" data-key="${key}">${conf.label}</button>`
  ).join("");
  box.querySelectorAll("button").forEach(button => {
    button.onclick = () => {
      currentResource = button.dataset.key;
      currentPage = 1;
      editingId = null;
      document.getElementById("formPanel").style.display = "none";
      renderTabs();
      loadList();
    };
  });
}

function cellHtml(row, col) {
  const value = row[col];
  if (value === null || value === undefined || value === "") return "";
  if (col === "role") return ROLE_TEXT[value] || escapeHtml(String(value));
  if (col === "action") return ACTION_TEXT[value] || escapeHtml(String(value));
  if (col === "status") return value === 1 ? '<span class="tag">启用</span>' : '<span class="tag gray">停用</span>';
  if (col === "content" || col === "comment" || col === "question") {
    const text = String(value);
    const short = text.length > 80 ? text.slice(0, 80) + "…" : text;
    return `<span title="${escapeHtml(text)}">${escapeHtml(short)}</span>`;
  }
  return escapeHtml(String(value));
}

function renderTable(data) {
  const conf = RESOURCES[currentResource];
  const box = document.getElementById("listTable");
  const createBtn = document.getElementById("createBtn");
  if (createBtn) createBtn.style.display = conf.readonly ? "none" : "";
  const actionHead = conf.readonly ? "" : "<th>操作</th>";
  const actionCell = row => conf.readonly ? "" : `<td>
              <button class="btn small secondary" data-edit="${row.id}">编辑</button>
              <button class="btn small danger" data-del="${row.id}">删除</button>
            </td>`;

  if (!data.items.length) {
    box.innerHTML = '<div class="empty">没有匹配的记录</div>';
  } else {
    box.innerHTML = `
      <table>
        <thead><tr>${conf.cols.map(c => `<th>${c}</th>`).join("")}${actionHead}</tr></thead>
        <tbody>
          ${data.items.map(row => `<tr>
            ${conf.cols.map(c => `<td>${cellHtml(row, c)}</td>`).join("")}
            ${actionCell(row)}
          </tr>`).join("")}
        </tbody>
      </table>`;
  }

  box.querySelectorAll("[data-edit]").forEach(button => {
    button.onclick = () => {
      const row = data.items.find(item => String(item.id) === button.dataset.edit);
      openForm(row);
    };
  });
  box.querySelectorAll("[data-del]").forEach(button => {
    button.onclick = () => removeItem(button.dataset.del);
  });

  document.getElementById("pageInfo").textContent =
    `共 ${data.total} 条 · 第 ${data.page} 页 · 每页 ${data.size} 条`;
}

async function loadList() {
  const keyword = document.getElementById("searchInput").value.trim();
  try {
    const data = await api(`/api/admin/${currentResource}?q=${encodeURIComponent(keyword)}&page=${currentPage}&size=10`);
    renderTable(data);
  } catch (error) {
    document.getElementById("listTable").innerHTML = `<div class="empty">加载失败：${escapeHtml(error.message)}</div>`;
  }
}

function changePage(delta) {
  currentPage = Math.max(1, currentPage + delta);
  loadList();
}

function openForm(row = null) {
    editingId = row ? row.id : null;
    const conf = RESOURCES[currentResource];
    const fields = fieldsOf(currentResource);
    document.getElementById("formPanel").style.display = "block";
    document.getElementById("formTitle").textContent = (row ? "编辑" : "新增") + conf.label;

    const form = document.getElementById("editForm");
    form.innerHTML = fields.map(field => {
      const value = row ? (row[field.k] ?? "") : (field.def !== undefined ? field.def : "");
      const cls = field.full ? "full" : "";
      if (field.type === "textarea") {
        return `<label class="${cls}">${field.label}<textarea name="${field.k}">${escapeHtml(value)}</textarea></label>`;
      }
      const type = field.type === "number" ? "number" : "text";
      return `<label class="${cls}">${field.label}<input type="${type}" name="${field.k}" value="${escapeHtml(value)}"></label>`;
    }).join("") + `
      <div class="full" style="display:flex;gap:10px;">
        <button class="btn" type="submit">保存</button>
        <button class="btn secondary" type="button" onclick="closeForm()">取消</button>
      </div>`;
    form.onsubmit = saveItem;
}

function closeForm() {
  document.getElementById("formPanel").style.display = "none";
  editingId = null;
}

async function saveItem(event) {
  event.preventDefault();
  const conf = RESOURCES[currentResource];
  const form = document.getElementById("editForm");
  const payload = {};

  conf.fields.forEach(field => {
    const input = form.querySelector(`[name="${field.k}"]`);
    if (!input) return;
    let value = input.value.trim();
    if (field.type === "number") value = value === "" ? 0 : Number(value);
    payload[field.k] = value;
  });

  const passwordInput = form.querySelector('[name="password"]');
  if (passwordInput && passwordInput.value.trim()) {
    payload.password = passwordInput.value.trim();
  }

  try {
    if (editingId) {
      await api(`/api/admin/${currentResource}/${editingId}`, { method: "PUT", body: JSON.stringify(payload) });
      toast("已更新");
    } else {
      await api(`/api/admin/${currentResource}`, { method: "POST", body: JSON.stringify(payload) });
      toast("已新增");
    }
    closeForm();
    loadList();
    loadStats();
  } catch (error) {
    toast(error.message, true);
  }
}

async function removeItem(id) {
  if (!confirm("确认删除这条记录吗？删除后不可恢复。")) return;
  try {
    await api(`/api/admin/${currentResource}/${id}`, { method: "DELETE" });
    toast("已删除");
    loadList();
    loadStats();
  } catch (error) {
    toast(error.message, true);
  }
}

async function loadStats() {
  try {
    const data = await api("/api/admin/stats");
    const labels = {
      enterprise: "企业", department: "部门", datasource: "数据源", metric: "业务指标",
      report: "报表", user: "用户", order_rows: "销售明细", query_count: "问数次数",
    };
    document.getElementById("statCards").innerHTML = Object.entries(labels).map(([key, label]) =>
      `<div class="card"><div class="label">${label}</div><div class="value">${fmtNumber(data[key] || 0, 0)}</div></div>`
    ).join("");
  } catch (error) { /* 统计失败不影响管理操作 */ }
}

document.addEventListener("DOMContentLoaded", () => {
  renderTabs();
  loadStats();
  loadList();
  document.getElementById("searchInput").addEventListener("keydown", event => {
    if (event.key === "Enter") { currentPage = 1; loadList(); }
  });
});
