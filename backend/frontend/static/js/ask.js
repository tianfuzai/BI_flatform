/* 智能问数：流式 SSE 渲染、语音输入、报告片段和三层归因展示 */

window.__charts = [];
let lastSnippet = "";

function metricValueText(value, unit) {
  if (value === null || value === undefined) return "—";
  const num = Number(value);
  if (!isFinite(num)) return "—";
  if (unit === "%") return (num * 100).toFixed(2) + "%";
  if (unit === "元") return num >= 100000 ? (num / 10000).toFixed(2) + " 万元" : fmtNumber(num) + " 元";
  return fmtNumber(num, 0);
}

function fillQuestion(text) {
  const box = document.getElementById("question");
  box.value = text;
  box.focus();
}

async function loadSuggestions() {
  try {
    const data = await api("/api/suggestions");
    const box = document.getElementById("chips");
    box.innerHTML = data.items.map(q => `<span class="chip">${escapeHtml(q)}</span>`).join("");
    box.querySelectorAll(".chip").forEach(chip => {
      chip.onclick = () => fillQuestion(chip.textContent);
    });
  } catch (error) { /* 推荐问题加载失败不影响主流程 */ }
}

function traceRow(step) {
  return `
    <div class="trace-row">
      <span class="dot ${step.ok ? "" : "bad"}"></span>
      <b>${escapeHtml(step.tool)}</b>
      <span>${step.ok ? "成功" : "失败：" + escapeHtml(step.error || "")}</span>
      <span class="hint">${step.elapsed_ms} ms</span>
    </div>`;
}

function renderClarify(data) {
  const chips = (data.suggestions || []).map(q => `<span class="chip">${escapeHtml(q)}</span>`).join("");
  document.getElementById("result").innerHTML = `
    <div class="panel">
      <div class="answer">${escapeHtml(data.answer)}</div>
      <div class="chips">${chips}</div>
    </div>`;
  document.querySelectorAll("#result .chip").forEach(chip => {
    chip.onclick = () => fillQuestion(chip.textContent);
  });
}

function attributionHtml(items) {
  if (!items || !items.length) return "";
  return `<div class="chips" style="margin-top:8px;">${items.map(a =>
    `<span class="tag gray">${escapeHtml(a.dimension_label)} ${escapeHtml(a.name)} ${a.delta >= 0 ? "+" : ""}${fmtNumber(a.delta, 0)}（${a.share}%）</span>`
  ).join("")}</div>`;
}

function renderAnswer(data) {
  const intent = data.intent || {};
  const metric = data.metric || {};
  const meta = [
    `指标：${metric.name || ""}`,
    `期间：${intent.period ? intent.period.label : ""}`,
    intent.dimension_label ? `维度：${intent.dimension_label}` : "",
    (intent.filters || []).map(f => `${f.value}`).join(" / "),
  ].filter(Boolean).join(" · ");

  let rowsHtml = "";
  if (data.rows && data.rows.length) {
    const hasDim = data.rows[0].dim_value !== undefined;
    rowsHtml = `
      <table>
        <thead><tr><th>${hasDim ? (intent.dimension_label || "维度") : "指标"}</th><th>数值</th></tr></thead>
        <tbody>
          ${data.rows.map(r => `<tr>
            <td>${escapeHtml(hasDim ? r.dim_value : metric.name)}</td>
            <td>${metricValueText(r.metric_value, metric.unit)}</td>
          </tr>`).join("")}
        </tbody>
      </table>`;
  }

  let anomalyHtml = "";
  if (data.anomalies && data.anomalies.length) {
    anomalyHtml = `
      <div class="panel">
        <div class="panel-head"><h2>异常与归因</h2><span class="hint">近 12 个月 · 区域/渠道/品类</span></div>
        ${data.anomalies.map(item => `
          <div class="anomaly-item">
            <div class="top"><span class="tag warn">${escapeHtml(item.month)}</span>
            <span class="hint">环比 ${(item.mom * 100).toFixed(1)}%</span></div>
            <p>${escapeHtml(item.text)}</p>
            ${attributionHtml(item.attribution)}
          </div>`).join("")}
      </div>`;
  }

  const traceHtml = (data.trace || []).map(traceRow).join("");
  lastSnippet = data.snippet || "";
  const sqlSource = data.sql_source === "llm" ? "大模型生成 SQL" : "模板生成 SQL";

  document.getElementById("result").innerHTML = `
    <div class="panel">
      <div class="panel-head">
        <h2>分析结论</h2>
        <div class="panel-actions">
          <span class="tag">${escapeHtml(data.answer_source || "")}</span>
          <span class="tag gray">${escapeHtml(sqlSource)}</span>
        </div>
      </div>
      <div class="answer">${escapeHtml(data.answer)}</div>
      <div class="snippet-box">
        <div class="panel-head" style="margin-bottom:6px;">
          <b>报告片段</b>
          <button class="btn small secondary" onclick="copySnippet()">复制</button>
        </div>
        <div id="snippetText">${escapeHtml(data.snippet || "")}</div>
      </div>
      <div class="hint" style="margin-top:10px;">${escapeHtml(meta)} · 耗时 ${data.elapsed_ms} ms</div>
    </div>

    <div class="grid-2">
      <div class="panel">
        <div class="panel-head"><h2>结果图表</h2><span class="hint">${escapeHtml((data.chart || {}).unit || "")}</span></div>
        <div class="chart" id="answerChart"></div>
      </div>
      <div class="panel">
        <div class="panel-head"><h2>查询明细</h2><span class="hint">最多展示 200 行</span></div>
        <div style="max-height:300px;overflow:auto;">${rowsHtml || '<div class="empty">没有查到数据</div>'}</div>
      </div>
    </div>

    ${anomalyHtml}

    <div class="panel">
      <div class="panel-head"><h2>执行过程</h2><span class="hint">工具链 ${(data.trace || []).length} 步</span></div>
      <div class="trace">${traceHtml}</div>
      <details style="margin-top:14px;">
        <summary style="cursor:pointer;color:#2f6bff;font-size:13px;">查看生成的 SQL</summary>
        <div class="sql-box" style="margin-top:10px;">${escapeHtml(data.sql || "")}</div>
      </details>
    </div>`;

  window.__charts = [];
  const chartEl = document.getElementById("answerChart");
  if (chartEl && data.chart) {
    renderChart(chartEl, data.chart);
    window.__charts.push({ el: chartEl, spec: data.chart, options: {} });
  }
}

function copySnippet() {
  if (!lastSnippet) return;
  navigator.clipboard.writeText(lastSnippet)
    .then(() => toast("报告片段已复制"))
    .catch(() => toast("复制失败，请手动选中文字", true));
}

function appendLiveStep(step) {
  const box = document.getElementById("liveTrace");
  if (!box) return;
  box.insertAdjacentHTML("beforeend", traceRow(step));
}

function showStreamPanel(question) {
  document.getElementById("result").innerHTML = `
    <div class="panel">
      <div class="panel-head">
        <h2>正在分析</h2>
        <span class="hint">流式返回，工具完成一步显示一步</span>
      </div>
      <div class="answer">问题：${escapeHtml(question)}</div>
      <div class="trace" id="liveTrace"></div>
    </div>`;
}

async function submitQuestion(event) {
  event.preventDefault();
  const box = document.getElementById("question");
  const question = box.value.trim();
  if (!question) {
    toast("先说一句要查什么", true);
    return;
  }

  const button = document.getElementById("askBtn");
  button.disabled = true;
  button.textContent = "分析中 ...";
  showStreamPanel(question);

  let finalData = null;
  let streamError = "";
  try {
    const res = await fetch("/api/ask/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (res.status === 401) {
      location.href = "/login";
      return;
    }
    if (!res.ok) {
      let message = `请求失败(${res.status})`;
      try { message = (await res.json()).detail || message; } catch (e) { /* 忽略 */ }
      throw new Error(message);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index;
      while ((index = buffer.indexOf("\n\n")) >= 0) {
        const chunk = buffer.slice(0, index);
        buffer = buffer.slice(index + 2);
        const line = chunk.split("\n").find(item => item.startsWith("data: "));
        if (!line) continue;
        let payload;
        try { payload = JSON.parse(line.slice(6)); } catch (e) { continue; }
        if (payload.type === "step") appendLiveStep(payload.step);
        else if (payload.type === "result") finalData = payload.data;
        else if (payload.type === "error") streamError = payload.message;
      }
    }

    if (streamError) {
      document.getElementById("result").innerHTML =
        `<div class="panel"><div class="answer">${escapeHtml(streamError)}</div></div>`;
      return;
    }
    if (!finalData) {
      document.getElementById("result").innerHTML =
        '<div class="panel"><div class="answer">没有收到分析结果，请重试</div></div>';
      return;
    }
    if (finalData.status === "ok") {
      renderAnswer(finalData);
    } else if (finalData.status === "clarify") {
      renderClarify(finalData);
    } else {
      document.getElementById("result").innerHTML =
        `<div class="panel"><div class="answer">${escapeHtml(finalData.answer || "查询失败")}</div></div>`;
    }
  } catch (error) {
    document.getElementById("result").innerHTML =
      `<div class="panel"><div class="answer">请求失败：${escapeHtml(error.message)}</div></div>`;
  } finally {
    button.disabled = false;
    button.textContent = "开始分析";
  }
}

/* ---------------- 语音提问：本地识别优先，浏览器识别兜底 ----------------
   浏览器自带的 Web Speech 要把音频发到云端，答辩现场网络不通就直接报 network。
   所以先录 16k 单声道 PCM 交给本地 Vosk，本地不可用（503）再回退到浏览器识别。 */

function mergeFloat32(chunks) {
  let length = 0;
  chunks.forEach(chunk => { length += chunk.length; });
  const merged = new Float32Array(length);
  let offset = 0;
  chunks.forEach(chunk => { merged.set(chunk, offset); offset += chunk.length; });
  return merged;
}

function resampleLinear(input, from, to) {
  if (from === to) return input;
  const ratio = from / to;
  const out = new Float32Array(Math.round(input.length / ratio));
  for (let i = 0; i < out.length; i += 1) {
    const pos = i * ratio;
    const base = Math.floor(pos);
    const frac = pos - base;
    out[i] = input[base] * (1 - frac) + (input[base + 1] || 0) * frac;
  }
  return out;
}

function toPcm16(samples) {
  const buffer = new ArrayBuffer(samples.length * 2);
  const view = new DataView(buffer);
  for (let i = 0; i < samples.length; i += 1) {
    const value = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(i * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true);
  }
  return buffer;
}

function setupVoice() {
  const button = document.getElementById("voiceBtn");
  const hint = document.getElementById("voiceHint");
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const MAX_SECONDS = 15;

  let localReady = null;      // null 表示状态还没查回来，先按本地试
  let recording = null;       // 本地录音的上下文
  let recognition = null;     // 浏览器识别
  let listening = false;

  // base64 编码 ArrayBuffer，用于把 PCM 分片POST给流式识别接口
  function toBase64(buffer) {
    const bytes = new Uint8Array(buffer);
    let binary = "";
    for (let i = 0; i < bytes.length; i += 1) binary += String.fromCharCode(bytes[i]);
    return btoa(binary);
  }

  fetch("/api/ask/voice/status")
    .then(res => (res.ok ? res.json() : null))
    .then(data => {
      if (!data) return;
      localReady = !!data.available;
      if (!localReady && data.reason) hint.dataset.reason = data.reason;
    })
    .catch(() => { localReady = false; });

  const resetButton = () => {
    button.textContent = "语音提问";
    button.classList.remove("recording");
    button.disabled = false;
  };

  const fail = message => {
    hint.textContent = message;
    resetButton();
  };

  async function uploadPcm(buffer) {
    button.disabled = true;
    hint.textContent = "本地识别中 ...";
    try {
      const res = await fetch("/api/ask/voice", {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: buffer,
      });
      if (res.status === 401) { location.href = "/login"; return; }
      let data = {};
      try { data = await res.json(); } catch (e) { /* 忽略 */ }
      if (res.status === 503) {
        localReady = false;
        hint.textContent = "本地识别暂时不可用，改用浏览器识别 ...";
        startBrowser();
        return;
      }
      if (!res.ok) throw new Error(data.detail || `识别失败(${res.status})`);
      const text = (data.text || "").trim();
      if (!text) throw new Error("没有听清，请靠近麦克风再说一遍");
      document.getElementById("question").value = text;
      hint.textContent = `识别结果：${text}`;
      document.getElementById("askForm").requestSubmit();
    } catch (error) {
      fail(error.message);
    } finally {
      button.disabled = false;
      button.textContent = "语音提问";
      button.classList.remove("recording");
    }
  }

  // 流式识别：录音过程中把每个分片送到后端，实时把中间结果显示在提示区
  function startStream() {
    return fetch("/api/ask/voice/stream/start", { method: "POST" })
      .then(res => (res.ok ? res.json() : Promise.reject(new Error(res.status))))
      .then(data => data.session);
  }

  function feedStream(session, pcmChunk) {
    return fetch("/api/ask/voice/stream/feed", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session, chunk: toBase64(pcmChunk) }),
    }).then(res => (res.ok ? res.json() : { partial: "" }));
  }

  function finishStream(session) {
    return fetch("/api/ask/voice/stream/finish", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session, chunk: "" }),
    }).then(res => (res.ok ? res.json() : Promise.reject(new Error(res.status))));
  }

  function submitText(text) {
    document.getElementById("question").value = text;
    hint.textContent = `识别结果：${text}`;
    document.getElementById("askForm").requestSubmit();
  }

  function stopLocal() {
    if (!recording) return;
    const { ctx, source, processor, mute, stream, chunks, timer, session, rate, pending } = recording;
    clearInterval(timer);
    recording = null;
    // 断开采集后不再产生新分片；等最后一个在途分片落地再 finish，避免尾部文字丢失
    const waitFeed = () => new Promise(resolve => {
      if (!pending.count) return resolve();
      const check = setInterval(() => {
        if (!pending.count) { clearInterval(check); resolve(); }
      }, 30);
    });
    processor.disconnect();
    source.disconnect();
    mute.disconnect();
    stream.getTracks().forEach(track => track.stop());
    ctx.close();

    const merged = mergeFloat32(chunks);
    const samples = resampleLinear(merged, rate, 16000);
    if (samples.length < 4000) {
      fail("录音太短，请说完一句完整的问题");
      return;
    }

    // 有流式会话就走增量结果；失败则回退一次性接口
    if (session) {
      button.disabled = true;
      hint.textContent = "识别中 ...";
      waitFeed().then(() => finishStream(session))
        .then(data => {
          const text = (data.text || "").trim();
          if (!text) throw new Error("没有听清，请靠近麦克风再说一遍");
          submitText(text);
        })
        .catch(error => fail(error.message))
        .finally(() => {
          button.disabled = false;
          resetButton();
        });
    } else {
      uploadPcm(toPcm16(samples));
    }
  }

  async function startLocal() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      hint.textContent = "当前浏览器拿不到麦克风，请直接打字提问";
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
    } catch (error) {
      hint.textContent = error.name === "NotAllowedError"
        ? "麦克风权限被拒绝，请点地址栏的摄像头图标允许麦克风"
        : `麦克风不可用：${error.message}`;
      resetButton();
      return;
    }
    // 先开流式会话；开不了（模型缺失/限流）就用一次性接口兜底
    let session = null;
    if (localReady !== false) {
      try { session = await startStream(); }
      catch (e) { session = null; }
    }

    const Ctx = window.AudioContext || window.webkitAudioContext;
    let ctx;
    try { ctx = new Ctx({ sampleRate: 16000 }); } catch (e) { ctx = new Ctx(); }
    if (ctx.state === "suspended") await ctx.resume();
    const rate = ctx.sampleRate;
    const source = ctx.createMediaStreamSource(stream);
    const processor = ctx.createScriptProcessor(4096, 1, 1);
    const mute = ctx.createGain();
    mute.gain.value = 0;
    const chunks = [];
    // 串行发送，pending.count 记录在途分片数；stopLocal 会等它归零再 finish
    const pending = { count: 0 };
    let feeding = false;
    processor.onaudioprocess = event => {
      const frame = new Float32Array(event.inputBuffer.getChannelData(0));
      chunks.push(frame);
      if (!session || feeding) return;
      feeding = true;
      pending.count += 1;
      const samples = resampleLinear(frame, rate, 16000);
      feedStream(session, toPcm16(samples))
        .then(data => {
          const partial = (data.partial || "").trim();
          if (partial && recording) hint.textContent = `正在听：${partial}`;
        })
        .catch(() => { session = null; })
        .finally(() => { feeding = false; pending.count -= 1; });
    };
    source.connect(processor);
    processor.connect(mute);
    mute.connect(ctx.destination);

    let seconds = 0;
    const timer = setInterval(() => {
      seconds += 1;
      if (!session || !recording || !hint.textContent.startsWith("正在听")) {
        hint.textContent = `正在录音 ${seconds} 秒，说完再点一次结束`;
      }
      if (seconds >= MAX_SECONDS) stopLocal();
    }, 1000);

    recording = { ctx, source, processor, mute, stream, chunks, timer, session, rate, pending };
    button.textContent = "结束录音";
    button.classList.add("recording");
    hint.textContent = session ? "正在录音，边说边出字，说完再点一次结束" : "正在录音，说完再点一次结束";
  }

  function startBrowser() {
    if (!SpeechRecognition) {
      hint.textContent = "当前浏览器不支持语音识别，本地模型也不可用，请直接打字提问";
      resetButton();
      return;
    }
    recognition = new SpeechRecognition();
    recognition.lang = "zh-CN";
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognition.continuous = false;

    recognition.onstart = () => {
      listening = true;
      button.textContent = "停止识别";
      button.classList.add("recording");
      hint.textContent = "正在听，请说出要分析的问题 ...";
    };
    recognition.onresult = event => {
      let text = "";
      let isFinal = false;
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        text += event.results[i][0].transcript;
        if (event.results[i].isFinal) isFinal = true;
      }
      document.getElementById("question").value = text;
      if (isFinal) {
        hint.textContent = `识别结果：${text}`;
        document.getElementById("askForm").requestSubmit();
      }
    };
    recognition.onerror = event => {
      const messages = {
        "not-allowed": "麦克风权限被拒绝，请在浏览器地址栏允许麦克风后重试",
        "no-speech": "没有听到声音，请靠近麦克风再说一次",
        "network": "云端语音识别不可用，请改用文字提问",
      };
      hint.textContent = messages[event.error] || `语音识别失败：${event.error}`;
      listening = false;
      resetButton();
    };
    recognition.onend = () => {
      listening = false;
      resetButton();
    };
    button.textContent = "停止识别";
    button.classList.add("recording");
    recognition.start();
  }

  button.onclick = () => {
    if (recording) { stopLocal(); return; }
    if (listening && recognition) { recognition.stop(); return; }
    if (localReady === false) startBrowser();
    else startLocal();
  };
}

document.addEventListener("DOMContentLoaded", () => {
  loadSuggestions();
  setupVoice();
  document.getElementById("askForm").onsubmit = submitQuestion;
  document.getElementById("question").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      document.getElementById("askForm").requestSubmit();
    }
  });

  // 从问数历史“再问一次”跳过来时，自动填问题并提交
  const preset = new URLSearchParams(location.search).get("q");
  if (preset) {
    fillQuestion(preset);
    document.getElementById("askForm").requestSubmit();
  }
});
