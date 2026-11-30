/* 通用请求封装：统一处理 401 跳转、错误提示、超时和 JSON 解析 */
const API_TIMEOUT_MS = 30000;

async function api(path, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), API_TIMEOUT_MS);
  const settings = Object.assign(
    { headers: { "Content-Type": "application/json" } },
    options,
    { signal: controller.signal }
  );

  let res;
  try {
    res = await fetch(path, settings);
  } catch (error) {
    if (error.name === "AbortError") {
      throw new Error("请求超时（30 秒），请检查网络或模型配置");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }

  if (res.status === 401) {
    location.href = "/login";
    throw new Error("登录已过期");
  }
  if (!res.ok) {
    let message = `请求失败(${res.status})`;
    try {
      const data = await res.json();
      message = data.detail || message;
    } catch (e) { /* 忽略非 JSON 响应 */ }
    throw new Error(message);
  }
  const type = res.headers.get("content-type") || "";
  return type.includes("application/json") ? res.json() : res.text();
}

function toast(message, bad = false) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    el.className = "toast";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = "toast show" + (bad ? " bad" : "");
  clearTimeout(window.__toastTimer);
  window.__toastTimer = setTimeout(() => { el.className = "toast"; }, 2600);
}

function fmtNumber(value, digits = 2) {
  const num = Number(value);
  if (!isFinite(num)) return "—";
  return num.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function escapeHtml(text) {
  return String(text == null ? "" : text)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

document.addEventListener("DOMContentLoaded", () => {
  const logout = document.getElementById("logoutBtn");
  if (logout) {
    logout.onclick = async () => {
      await api("/api/auth/logout", { method: "POST" });
      location.href = "/login";
    };
  }
});
