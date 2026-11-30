/* 一个很小的 SVG 图表渲染器：柱状、折线、饼图。
   不引 ECharts，是因为答辩机可能连不上外网 CDN，自己画反而稳。 */

const PALETTE = ["#2f6bff", "#12b886", "#f59f00", "#845ef7", "#f05252", "#20c997", "#adb5bd"];

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
  return el;
}

function chartFrame(container, padding = { l: 48, r: 16, t: 20, b: 34 }) {
  container.innerHTML = "";
  const width = container.clientWidth || 640;
  const height = container.clientHeight || 300;
  const svg = svgEl("svg", { viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: "none" });
  container.appendChild(svg);
  return { svg, width, height, padding };
}

function niceMax(values) {
  const max = Math.max(...values, 1);
  const rawStep = max / 4;
  const power = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const step = [1, 2, 2.5, 5, 10].map(c => c * power).find(c => c >= rawStep) || max;
  return step * 4;
}

function renderValue(container, spec) {
  container.innerHTML = `
    <div style="display:flex;flex-direction:column;justify-content:center;height:100%;">
      <div style="color:#7a869c;font-size:12px;">${escapeHtml(spec.title || "")}</div>
      <div style="font-size:34px;font-weight:700;margin-top:10px;">${fmtNumber(spec.value)}<span style="font-size:13px;color:#7a869c;margin-left:6px;">${escapeHtml(spec.unit || "")}</span></div>
    </div>`;
}

function renderBar(container, spec, options = {}) {
  const { svg, width, height, padding } = chartFrame(container);
  const categories = spec.categories || [];
  const values = spec.series[0].data || [];
  const max = niceMax(values);
  const plotW = width - padding.l - padding.r;
  const plotH = height - padding.t - padding.b;
  const barW = Math.min(46, plotW / Math.max(categories.length, 1) * 0.6);
  const step = plotW / Math.max(categories.length, 1);

  for (let i = 0; i <= 4; i++) {
    const y = padding.t + plotH - plotH * i / 4;
    svg.appendChild(svgEl("line", { x1: padding.l, y1: y, x2: width - padding.r, y2: y, stroke: "#eef1f6" }));
    const label = svgEl("text", { x: padding.l - 8, y: y + 4, "text-anchor": "end", "font-size": 10, fill: "#98a2b3" });
    label.textContent = fmtNumber(max * i / 4, max * i / 4 >= 100 ? 0 : 1);
    svg.appendChild(label);
  }

  categories.forEach((cat, i) => {
    const value = Number(values[i] || 0);
    const h = plotH * value / max;
    const x = padding.l + step * i + (step - barW) / 2;
    const y = padding.t + plotH - h;
    const rect = svgEl("rect", { x, y, width: barW, height: Math.max(h, 1), rx: 4, fill: PALETTE[i % PALETTE.length], opacity: 0.9 });
    rect.appendChild(svgEl("title"));
    rect.firstChild.textContent = `${cat}：${fmtNumber(value)} ${spec.unit || ""}`;
    if (options.onSelect) {
      rect.style.cursor = "pointer";
      rect.addEventListener("click", () => options.onSelect(cat));
    }
    svg.appendChild(rect);

    const valueText = svgEl("text", { x: x + barW / 2, y: y - 6, "text-anchor": "middle", "font-size": 10, fill: "#475269" });
    valueText.textContent = value >= 100 ? fmtNumber(value, 0) : fmtNumber(value, 1);
    svg.appendChild(valueText);

    const label = svgEl("text", { x: x + barW / 2, y: height - 12, "text-anchor": "middle", "font-size": 11, fill: "#7a869c" });
    label.textContent = cat.length > 6 ? cat.slice(0, 6) + "…" : cat;
    svg.appendChild(label);
  });
}

function renderLine(container, spec, options = {}) {
  const { svg, width, height, padding } = chartFrame(container);
  const categories = spec.categories || [];
  const values = (spec.series[0].data || []).map(Number);
  const max = niceMax(values);
  const plotW = width - padding.l - padding.r;
  const plotH = height - padding.t - padding.b;
  const step = plotW / Math.max(categories.length - 1, 1);

  for (let i = 0; i <= 4; i++) {
    const y = padding.t + plotH - plotH * i / 4;
    svg.appendChild(svgEl("line", { x1: padding.l, y1: y, x2: width - padding.r, y2: y, stroke: "#eef1f6" }));
    const label = svgEl("text", { x: padding.l - 8, y: y + 4, "text-anchor": "end", "font-size": 10, fill: "#98a2b3" });
    label.textContent = fmtNumber(max * i / 4, 0);
    svg.appendChild(label);
  }

  const points = values.map((v, i) => [padding.l + step * i, padding.t + plotH - plotH * v / max]);
  svg.appendChild(svgEl("polyline", {
    points: points.map(p => p.join(",")).join(" "),
    fill: "none", stroke: PALETTE[0], "stroke-width": 2.5, "stroke-linejoin": "round",
  }));

  points.forEach((point, i) => {
    const circle = svgEl("circle", { cx: point[0], cy: point[1], r: 4, fill: "#fff", stroke: PALETTE[0], "stroke-width": 2 });
    circle.appendChild(svgEl("title"));
    circle.firstChild.textContent = `${categories[i]}：${fmtNumber(values[i])} ${spec.unit || ""}`;
    if (options.onSelect) {
      circle.style.cursor = "pointer";
      circle.addEventListener("click", () => options.onSelect(categories[i]));
    }
    svg.appendChild(circle);

    if (i % Math.ceil(categories.length / 8) === 0 || i === categories.length - 1) {
      const label = svgEl("text", { x: point[0], y: height - 12, "text-anchor": "middle", "font-size": 10, fill: "#7a869c" });
      label.textContent = String(categories[i]).slice(2);
      svg.appendChild(label);
    }
  });
}

function renderPie(container, spec, options = {}) {
  const { svg, width, height, padding } = chartFrame(container);
  const categories = spec.categories || [];
  const values = (spec.series[0].data || []).map(Number);
  const total = values.reduce((a, b) => a + b, 0) || 1;
  const cx = width * 0.36;
  const cy = height / 2;
  const r = Math.min(width * 0.3, height * 0.42);

  let start = -Math.PI / 2;
  values.forEach((value, i) => {
    const angle = value / total * Math.PI * 2;
    const path = svgEl("path", { d: arcPath(cx, cy, r, start, start + angle), fill: PALETTE[i % PALETTE.length], opacity: 0.9 });
    path.appendChild(svgEl("title"));
    path.firstChild.textContent = `${categories[i]}：${fmtNumber(value)} ${spec.unit || ""}（${(value / total * 100).toFixed(1)}%）`;
    if (options.onSelect && categories[i] !== "其他") {
      path.style.cursor = "pointer";
      path.addEventListener("click", () => options.onSelect(categories[i]));
    }
    svg.appendChild(path);
    start += angle;
  });

  categories.forEach((cat, i) => {
    const y = padding.t + 18 + i * 24;
    const x = width * 0.68;
    svg.appendChild(svgEl("rect", { x, y: y - 9, width: 10, height: 10, rx: 2, fill: PALETTE[i % PALETTE.length] }));
    const label = svgEl("text", { x: x + 16, y: y, "font-size": 11, fill: "#475269" });
    label.textContent = `${cat} ${(values[i] / total * 100).toFixed(1)}%`;
    svg.appendChild(label);
  });
}

function arcPath(cx, cy, r, start, end) {
  const x1 = cx + r * Math.cos(start), y1 = cy + r * Math.sin(start);
  const x2 = cx + r * Math.cos(end), y2 = cy + r * Math.sin(end);
  return `M ${cx} ${cy} L ${x1} ${y1} A ${r} ${r} 0 ${end - start > Math.PI ? 1 : 0} 1 ${x2} ${y2} Z`;
}

function renderChart(container, spec, options = {}) {
  if (!container || !spec) return;
  if (spec.type === "value") return renderValue(container, spec);
  if (spec.type === "line") return renderLine(container, spec, options);
  if (spec.type === "pie") return renderPie(container, spec, options);
  return renderBar(container, spec, options);
}

window.addEventListener("resize", () => {
  // 窗口变化后重画一次，避免宽度变形；点击回调要一起带上
  if (window.__charts) {
    window.__charts.forEach(({ el, spec, options }) => renderChart(el, spec, options || {}));
  }
});
