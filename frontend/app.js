/* ================================================================
   GitHub 仓库体检工具 — 前端交互 & SSE 流式接收
   ================================================================ */

const API_BASE = "http://localhost:8000";

// DOM 引用
const repoUrl = document.getElementById("repoUrl");
const analyzeBtn = document.getElementById("analyzeBtn");
const progressSection = document.getElementById("progressSection");
const progressFill = document.querySelector(".progress-fill");
const phaseLabel = document.getElementById("phaseLabel");
const metaSection = document.getElementById("metaSection");
const metaContent = document.getElementById("metaContent");
const reportSection = document.getElementById("reportSection");
const reportContent = document.getElementById("reportContent");

// Agent 流式面板
const streamA = document.getElementById("streamA");
const streamB = document.getElementById("streamB");
const streamC = document.getElementById("streamC");
const statusA = document.getElementById("statusA");
const statusB = document.getElementById("statusB");
const statusC = document.getElementById("statusC");

const cancelBtn = document.getElementById("cancelBtn");
const historySection = document.getElementById("historySection");
const historyPanel = document.getElementById("historyPanel");
const historyList = document.getElementById("historyList");
const toggleHistoryBtn = document.getElementById("toggleHistoryBtn");

const HISTORY_KEY = "repo-health-checker-history";
let analysisHistory = [];
let currentRepoName = "";
let currentEventSource = null;
let progress = 0;
let activeHistoryId = null;

function initHistory() {
  const raw = localStorage.getItem(HISTORY_KEY);
  if (raw) {
    try {
      analysisHistory = JSON.parse(raw) || [];
    } catch (err) {
      analysisHistory = [];
    }
  }
  renderHistory();
}

function saveHistoryRecord(repo, data) {
  if (!repo) return;
  const score = data.final_score ?? data.score ?? data.level ?? "未知";
  const record = {
    id: Date.now(),
    repo,
    score: String(score),
    timestamp: new Date().toISOString(),
    report: data,
  };
  analysisHistory = [record, ...analysisHistory].slice(0, 10);
  localStorage.setItem(HISTORY_KEY, JSON.stringify(analysisHistory));
  renderHistory();
}

function renderHistory() {
  if (!analysisHistory.length) {
    historySection.classList.add("hidden");
    return;
  }

  historySection.classList.remove("hidden");
  historyList.innerHTML = analysisHistory
    .map((item) => {
      const selected = item.id === activeHistoryId;
      return `<div class="history-entry">
        <button type="button" class="history-item${selected ? " selected" : ""}" data-id="${item.id}">
          <div class="history-item-main">
            <div class="history-item-title">${escapeHtml(item.repo)}</div>
            <div class="history-item-score">${escapeHtml(item.score)}</div>
          </div>
          <div class="history-item-meta">${escapeHtml(formatTimestamp(item.timestamp))}</div>
        </button>
        <div class="history-detail-row${selected ? "" : " hidden"}">
          <pre class="history-detail-content">${escapeHtml(JSON.stringify(item.report, null, 2))}</pre>
        </div>
      </div>`;
    })
    .join("");

  document.querySelectorAll(".history-item").forEach((button) => {
    button.addEventListener("click", () => {
      const id = Number(button.dataset.id);
      if (activeHistoryId === id) {
        activeHistoryId = null;
      } else {
        activeHistoryId = id;
      }
      renderHistory();
    });
  });
}

function formatTimestamp(isoString) {
  return new Date(isoString).toLocaleString();
}

function toggleHistory() {
  historyPanel.classList.toggle("collapsed");
}

toggleHistoryBtn.addEventListener("click", toggleHistory);

// ---- 入口 ----
function startAnalysis() {
  const url = repoUrl.value.trim();
  if (!url) { alert("请输入 GitHub 仓库 URL"); return; }
  if (!url.includes("github.com")) { alert("请输入有效的 GitHub URL"); return; }

  // 重置 UI
  resetUI();
  progressSection.classList.remove("hidden");

  // 连接 SSE
  const sseUrl = `${API_BASE}/api/analyze?url=${encodeURIComponent(url)}`;
  currentEventSource = new EventSource(sseUrl);

  currentEventSource.onmessage = (e) => {
    if (e.data === "[DONE]") {
      currentEventSource.close();
      currentEventSource = null;
      setProgress(100);
      return;
    }

    try {
      const event = JSON.parse(e.data);
      handleEvent(event);
    } catch (err) {
      console.warn("解析事件失败:", e.data);
    }
  };

  currentEventSource.onerror = (e) => {
    console.error("SSE 连接错误:", e);
    closeCurrentSource();
    phaseLabel.textContent = "⚠️ 连接中断，请重试";
    cancelBtn.classList.add("hidden");
    analyzeBtn.disabled = false;
    repoUrl.disabled = false;
  };

  analyzeBtn.disabled = true;
  cancelBtn.classList.remove("hidden");
  repoUrl.disabled = true;
}

function closeCurrentSource() {
  if (currentEventSource) {
    currentEventSource.close();
    currentEventSource = null;
  }
}

function cancelAnalysis() {
  closeCurrentSource();
  cancelBtn.classList.add("hidden");
  analyzeBtn.disabled = false;
  repoUrl.disabled = false;
  resetUI();
  phaseLabel.textContent = "✋ 已取消分析";
}

// ---- 事件处理 ----
function handleEvent(event) {
  switch (event.type) {
    case "phase":
      onPhase(event);
      break;
    case "fetch_done":
      onFetchDone(event.content);
      break;
    case "agent_start":
      onAgentStart(event.agent);
      break;
    case "token":
      onToken(event.agent, event.content);
      break;
    case "agent_done":
      onAgentDone(event.agent);
      break;
    case "result":
      onResult(event.content);
      break;
    case "error":
      onError(event.content);
      break;
  }
}

function onPhase(event) {
  phaseLabel.textContent = event.content;
  if (event.phase === "fetch") setProgress(10);
  else if (event.phase === "analysis") setProgress(25);
  else if (event.phase === "judge") setProgress(70);
  else if (event.phase === "done") setProgress(95);
}

function onFetchDone(meta) {
  currentRepoName = meta.full_name || currentRepoName;
  metaSection.classList.remove("hidden");
  renderMeta(meta);
  setProgress(20);
}

function onAgentStart(agent) {
  const agentMap = {
    "代码审计 Agent": { el: streamA, status: statusA },
    "产品价值 Agent": { el: streamB, status: statusB },
    "总分裁判 Agent": { el: streamC, status: statusC },
  };
  const target = agentMap[agent];
  if (target) {
    target.status.classList.add("active");
    target.status.classList.remove("done");
  }
}

function onToken(agent, text) {
  const agentMap = {
    "代码审计 Agent": streamA,
    "产品价值 Agent": streamB,
    "总分裁判 Agent": streamC,
  };
  const el = agentMap[agent];
  if (el) {
    el.textContent += text;
    el.scrollTop = el.scrollHeight;
  }

  // 动态推进进度
  if (progress < 65 && (agent === "代码审计 Agent" || agent === "产品价值 Agent")) {
    setProgress(progress + 0.15);
  } else if (progress < 90 && agent === "总分裁判 Agent") {
    setProgress(progress + 0.2);
  }
}

function onAgentDone(agent) {
  const agentMap = {
    "代码审计 Agent": { status: statusA },
    "产品价值 Agent": { status: statusB },
    "总分裁判 Agent": { status: statusC },
  };
  const target = agentMap[agent];
  if (target) {
    target.status.classList.remove("active");
    target.status.classList.add("done");
  }
}

function onResult(data) {
  reportSection.classList.remove("hidden");
  renderReport(data);
  saveHistoryRecord(currentRepoName, data);
  cancelBtn.classList.add("hidden");
  analyzeBtn.disabled = false;
  repoUrl.disabled = false;
}

function onError(msg) {
  const div = document.createElement("div");
  div.className = "error-msg";
  div.textContent = "❌ " + msg;
  div.style.cssText = "color:var(--red);padding:12px;background:var(--bg-tertiary);border-radius:8px;margin-bottom:12px;";
  phaseLabel.insertAdjacentElement("afterend", div);
}

// ---- 渲染 ----
function renderMeta(meta) {
  const languages = meta.languages || {};
  const totalBytes = Object.values(languages).reduce((a, b) => a + b, 0);
  const langColors = {
    Python: "#3572A5", JavaScript: "#f1e05a", TypeScript: "#3178c6", Go: "#00ADD8",
    Rust: "#dea584", Java: "#b07219", "C++": "#f34b7d", C: "#555555",
    Ruby: "#701516", PHP: "#4F5D95", Swift: "#F05138", Kotlin: "#A97BFF",
    Shell: "#89e051", HTML: "#e34c26", CSS: "#563d7c", Vue: "#41b883",
  };

  let langBars = "";
  for (const [lang, bytes] of Object.entries(languages).sort((a, b) => b[1] - a[1]).slice(0, 4)) {
    const pct = ((bytes / totalBytes) * 100).toFixed(1);
    const color = langColors[lang] || "#8b949e";
    langBars += `<div style="width:${pct}%;background:${color};" title="${lang} ${pct}%"></div>`;
  }

  metaContent.innerHTML = `
    <div class="meta-card">
      <div class="label">仓库</div>
      <div class="value" style="font-size:0.9rem;">${escapeHtml(meta.full_name)}</div>
    </div>
    <div class="meta-card">
      <div class="label">⭐ Stars</div>
      <div class="value">${meta.stars.toLocaleString()}</div>
    </div>
    <div class="meta-card">
      <div class="label">🍴 Forks</div>
      <div class="value">${meta.forks.toLocaleString()}</div>
    </div>
    <div class="meta-card">
      <div class="label">主语言</div>
      <div class="value">${escapeHtml(meta.language || "N/A")}</div>
    </div>
    <div class="meta-card">
      <div class="label">语言分布</div>
      <div class="lang-bar">${langBars}</div>
      <div style="font-size:0.75rem;margin-top:6px;color:var(--text-muted);">
        ${Object.entries(languages).slice(0,3).map(([l,b]) => `${l} ${((b/totalBytes)*100).toFixed(0)}%`).join(" · ")}
      </div>
    </div>
    <div class="meta-card">
      <div class="label">文件数</div>
      <div class="value">${meta.file_count || "N/A"}</div>
    </div>
    ${meta.description ? `
    <div class="meta-card" style="grid-column:span 2;">
      <div class="label">简介</div>
      <div style="margin-top:4px;color:var(--text-muted);">${escapeHtml(meta.description)}</div>
    </div>` : ""}
  `;
}

function renderReport(data) {
  if (data.raw) {
    // 解析失败的降级展示
    reportContent.innerHTML = `<div class="info-card"><pre style="white-space:pre-wrap;font-size:0.85rem;">${escapeHtml(data.raw)}</pre></div>`;
    return;
  }

  const grade = data.level || "B";
  const gradeMap = { S: "卓越", A: "优秀", B: "良好", C: "一般", D: "较差" };

  // 雷达图颜色
  const dimColors = ["#58a6ff", "#3fb950", "#d2991d", "#f0883e", "#a371f7", "#f85149"];

  let html = "";

  // 总分 Hero
  html += `<div class="score-hero">
    <div class="score-circle score-grade-${grade}">
      <span>${data.final_score}</span>
      <span class="score-level">${grade} · ${gradeMap[grade] || grade}</span>
    </div>
    <div class="score-summary">${escapeHtml(data.summary || "")}</div>
  </div>`;

  // 雷达图（水平条形替代）
  if (data.radar) {
    html += `<div class="radar-section"><h3>🎯 各维度评分</h3><div class="radar-grid">`;
    data.radar.forEach((d, i) => {
      const pct = Math.min(100, (d.score / 10) * 100);
      html += `<div class="radar-item">
        <div class="dim-name">${escapeHtml(d.dimension)}</div>
        <div class="dim-bar-bg"><div class="dim-bar-fill" style="width:${pct}%;background:${dimColors[i]};"></div></div>
        <div class="dim-score" style="color:${dimColors[i]}">${d.score}<span style="font-size:0.7rem;">/10</span></div>
      </div>`;
    });
    html += `</div></div>`;
  }

  // 优势 & 风险
  html += `<div class="card-grid">`;

  if (data.strengths?.length) {
    html += `<div class="info-card"><h3>✅ 核心优势</h3><ul>`;
    data.strengths.forEach(s => html += `<li>${escapeHtml(s)}</li>`);
    html += `</ul></div>`;
  }

  if (data.risks?.length) {
    html += `<div class="info-card"><h3>⚠️ 关键风险</h3><ul>`;
    data.risks.forEach(r => html += `<li>${escapeHtml(r)}</li>`);
    html += `</ul></div>`;
  }

  html += `</div>`;

  // 优化建议
  if (data.suggestions?.length) {
    html += `<div class="suggestions-card"><h3>💡 优化建议</h3>`;
    data.suggestions.forEach((sug, i) => {
      const diffClass = sug.difficulty === "低" ? "difficulty-low" : sug.difficulty === "中" ? "difficulty-mid" : "difficulty-high";
      html += `<div class="suggestion-item">
        <div class="sug-title">${i + 1}. ${escapeHtml(sug.title)}</div>
        <div class="sug-meta">
          <span>📈 预期收益：${escapeHtml(sug.benefit || "—")}</span>
          <span class="${diffClass}">🔧 难度：${escapeHtml(sug.difficulty || "—")}</span>
        </div>
      </div>`;
    });
    html += `</div>`;
  }

  reportContent.innerHTML = html;
}

// ---- 工具函数 ----
function resetUI() {
  progress = 0;
  setProgress(0);
  phaseLabel.textContent = "准备中…";
  streamA.textContent = "";
  streamB.textContent = "";
  streamC.textContent = "";
  statusA.className = "status-dot";
  statusB.className = "status-dot";
  statusC.className = "status-dot";
  metaSection.classList.add("hidden");
  metaContent.innerHTML = "";
  reportSection.classList.add("hidden");
  reportContent.innerHTML = "";
  cancelBtn.classList.add("hidden");

  // 清除错误信息
  document.querySelectorAll(".error-msg").forEach(el => el.remove());
}

function setProgress(pct) {
  progress = Math.min(100, Math.max(0, pct));
  progressFill.style.width = progress + "%";
}

function fillExample(url) {
  repoUrl.value = url;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

// 回车键触发分析
repoUrl.addEventListener("keydown", (e) => {
  if (e.key === "Enter") startAnalysis();
});

initHistory();
