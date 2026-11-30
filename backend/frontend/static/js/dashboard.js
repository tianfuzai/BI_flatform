/* 数据看板：筛选、图表联动、图表详情、异常归因和最近问数 */

window.__charts = [];
const dashState = {
  period: "current_month",
  filters: { region: "", channel: "", category: "" },
  data: null,
};

function drawChart(elId, spec, onSelect) {
  const el = document.getElementById(elId);
  if (!el || !spec) return;
  const options = { onSelect };
  renderChart(el, spec, options);
  window.__charts.push({ el, spec, options });
}

function changeBadge(value, label, invert = false) {
  if (value === null || value === undefined) {
    return `<span>${label} <b style="color:#98a2b3;">—</b></span>`;
  }
  const positive = invert ? value < 0 : value >= 0;
  const cls = positive ? "badge-up" : "badge-down";
  const text = (value >= 0 ? "+" : "") + Number(value).toFixed(1) + "%";
  return `<span>${label} <b class="${cls}">${text}</b></span>`;
}

function renderCards(data) {
  const box = document.getElementById("cards");
  const cards = data.overview.cards || [];
  let html = "";

  cards.forEach(card => {
    const parts = String(card.display || "").split(" ");
    const number = parts[0] || "—";
    const unit = parts.slice(1).join(" ") || "";
    const invert = card.code === "refund_rate";
    html += `
      <div class="card">
        <div class="label">${escapeHtml(card.name)}</div>
        <div class="value">${escapeHtml(number)}<small>${escapeHtml(unit)}</small></div>
        <div class="trend">
          ${changeBadge(card.mom, "环比", invert)}
          ${changeBadge(card.yoy, "同比", invert)}
        </div>
      </div>`;
  });

  const target = data.overview.target || {};
  if (target.completion !== null && target.completion !== undefined) {
    html += `
      <div class="card">
        <div class="label">月度目标完成率</div>
        <div class="value">${target.completion}<small>%</small></div>
        <div class="trend"><span>目标 ${fmtNumber((target.amount || 0) / 10000, 1)} 万元</span></div>
      </div>`;
  }

  box.innerHTML = html || '<div class="empty">暂无数据</div>';
}

function fillSelect(id, values, current, placeholder) {
  const select = document.getElementById(id);
  if (!select) return;
  const options = [`<option value="">${placeholder}</option>`].concat(
    values.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`)
  );
  if (current && !values.includes(current)) {
    options.push(`<option value="${escapeHtml(current)}">${escapeHtml(current)}</option>`);
  }
  select.innerHTML = options.join("");
  select.value = current || "";
}

function renderFilterBar(data) {
  const options = data.filter_options || {};
  fillSelect("regionSelect", options.region || [], dashState.filters.region, "全部区域");
  fillSelect("channelSelect", options.channel || [], dashState.filters.channel, "全部渠道");
  fillSelect("categorySelect", options.category || [], dashState.filters.category, "全部品类");
  document.getElementById("periodSelect").value = dashState.period;

  const labels = { region: "区域", channel: "渠道", category: "品类" };
  const active = Object.entries(dashState.filters).filter(([, v]) => v);
  const box = document.getElementById("activeFilters");
  box.innerHTML = active.map(([key, value]) => `
    <span class="chip active" data-clear="${key}">${labels[key]}：${escapeHtml(value)} ×</span>
  `).join("");
  box.querySelectorAll("[data-clear]").forEach(chip => {
    chip.onclick = () => toggleFilter(chip.dataset.clear, dashState.filters[chip.dataset.clear]);
  });

  const regionHint = document.getElementById("regionHint");
  if (regionHint) regionHint.textContent = dashState.filters.region ? `仅看 ${dashState.filters.region}` : "销售额";
  const channelHint = document.getElementById("channelHint");
  if (channelHint) {
    const where = dashState.filters.region ? `${dashState.filters.region} · ` : "";
    channelHint.textContent = `${where}销售额占比`;
  }
}

function toggleFilter(dimension, value) {
  if (!dimension) return;
  dashState.filters[dimension] = dashState.filters[dimension] === value ? "" : value;
  const label = { region: "区域", channel: "渠道", category: "品类" }[dimension];
  if (dashState.filters[dimension]) {
    toast(`已按${label}筛选：${value}`);
  }
  loadDashboard();
}

function clearFilters() {
  dashState.filters = { region: "", channel: "", category: "" };
  dashState.period = "current_month";
  loadDashboard();
}

function renderAnomalies(items) {
  const box = document.getElementById("anomalyList");
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty">近 12 个月没有检测到明显异常波动</div>';
    return;
  }
  box.innerHTML = items.map(item => {
    const chain = (item.attribution || []).map(a =>
      `<span class="tag gray">${escapeHtml(a.dimension_label)} ${escapeHtml(a.name)} ${a.delta >= 0 ? "+" : ""}${fmtNumber(a.delta, 0)}（${a.share}%）</span>`
    ).join(" ");
    return `
      <div class="anomaly-item">
        <div class="top">
          <span class="tag ${item.level === '偏高' ? 'warn' : 'bad'}">${escapeHtml(item.month)} · ${escapeHtml(item.level)}</span>
          <span class="hint">环比 ${(item.mom * 100).toFixed(1)}%</span>
        </div>
        <p>${escapeHtml(item.text)}</p>
        <div class="chips" style="margin-top:8px;">${chain}</div>
      </div>`;
  }).join("");
}

function renderRecent(rows) {
  const box = document.getElementById("recentTable");
  if (!rows || !rows.length) {
    box.innerHTML = '<div class="empty">还没有问数记录，去“智能问数”问一句试试</div>';
    return;
  }
  box.innerHTML = `
    <table>
      <thead><tr><th>问题</th><th>指标</th><th>行数</th><th>耗时(ms)</th><th>时间</th></tr></thead>
      <tbody>
        ${rows.map(r => `<tr>
          <td>${escapeHtml(r.question)}</td>
          <td>${escapeHtml(r.metric_code || "—")}</td>
          <td>${r.row_count ?? "—"}</td>
          <td>${r.elapsed_ms ?? "—"}</td>
          <td>${escapeHtml(r.created_at || "")}</td>
        </tr>`).join("")}
      </tbody>
    </table>`;
}

async function loadDashboard() {
  try {
    const params = new URLSearchParams({ period: dashState.period });
    Object.entries(dashState.filters).forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    const data = await api(`/api/dashboard?${params.toString()}`);
    dashState.data = data;
    dashState.period = data.period || dashState.period;

    const filterText = Object.entries(dashState.filters)
      .filter(([, v]) => v).map(([k, v]) => `${k}=${v}`).join("，");
    document.getElementById("periodLabel").textContent =
      `${data.overview.period_label} 经营概况${filterText ? "（" + filterText + "）" : ""} · 数据源：本地分析库`;

    window.__charts = [];
    renderFilterBar(data);
    renderCards(data);
    drawChart("trendChart", data.trend, () => openChartDetail("trend"));
    drawChart("regionChart", data.region.chart, name => toggleFilter("region", name));
    drawChart("channelChart", data.channel.chart, name => toggleFilter("channel", name));
    drawChart("categoryChart", data.category.chart, name => toggleFilter("category", name));
    renderAnomalies(data.anomalies);
    renderRecent(data.recent);
  } catch (error) {
    toast(error.message, true);
  }
}

function openChartDetail(kind) {
  const data = dashState.data;
  if (!data) return;
  const titles = { trend: "销售额趋势", region: "区域分布", channel: "渠道结构", category: "品类分布" };
  const configs = {
    trend: { spec: data.trend, rows: (data.trend_rows || []).map(r => ({ name: r.dim_value, value: r.metric_value })) },
    region: { spec: data.region.chart, rows: data.region.rows || [] },
    channel: { spec: data.channel.chart, rows: data.channel.rows || [] },
    category: { spec: data.category.chart, rows: data.category.rows || [] },
  };
  const conf = configs[kind];
  const sql = (data.sqls || {})[kind] || "";
  if (!conf) return;

  const rowsHtml = conf.rows.length ? `
    <table>
      <thead><tr><th>${kind === "trend" ? "月份" : "类目"}</th><th>数值</th>${kind === "trend" ? "" : "<th>占比</th>"}</tr></thead>
      <tbody>
        ${conf.rows.map(r => `<tr>
          <td>${escapeHtml(r.name)}</td>
          <td>${escapeHtml(fmtNumber(r.value, 2))} ${escapeHtml(conf.spec.unit || "")}</td>
          ${kind === "trend" ? "" : `<td>${r.share ?? "—"}%</td>`}
        </tr>`).join("")}
      </tbody>
    </table>` : '<div class="empty">当前筛选下没有数据</div>';

  document.getElementById("chartModalTitle").textContent = titles[kind] || "图表详情";
  document.getElementById("chartModalBody").innerHTML = `
    <div class="hint" style="margin-bottom:10px;">${escapeHtml(conf.spec.title || "")} · 单位 ${escapeHtml(conf.spec.unit || "")}</div>
    ${rowsHtml}
    <details style="margin-top:14px;">
      <summary style="cursor:pointer;color:#2f6bff;font-size:13px;">查看图表对应的 SQL</summary>
      <div class="sql-box" style="margin-top:10px;">${escapeHtml(sql)}</div>
    </details>`;
  document.getElementById("chartModal").classList.add("show");
}

function closeChartDetail() {
  document.getElementById("chartModal").classList.remove("show");
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("periodSelect").onchange = event => {
    dashState.period = event.target.value;
    loadDashboard();
  };
  document.getElementById("regionSelect").onchange = event => {
    dashState.filters.region = event.target.value;
    loadDashboard();
  };
  document.getElementById("channelSelect").onchange = event => {
    dashState.filters.channel = event.target.value;
    loadDashboard();
  };
  document.getElementById("categorySelect").onchange = event => {
    dashState.filters.category = event.target.value;
    loadDashboard();
  };
  document.getElementById("chartModal").onclick = event => {
    if (event.target.id === "chartModal") closeChartDetail();
  };
  loadDashboard();
});
