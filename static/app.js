/* Douyin Butler v6.0 Frontend — Open-Source Modular UI
 * Features: 6-col Video Wall, Hover Preview, Floating Theater, GFM Markdown Chat,
 * Top-Right Notification Bell with Cancellable Tasks, Unified Cloud/Local AI Provider Hub.
 */

const VERDICT_LABEL = {
  try: "值得试",
  reference: "留档参考",
  skip_installed: "已有可跳过",
  entertainment: "娱乐归档",
  pending: "待分析",
};

const STATUS_LABEL = {
  inbox: "待处理",
  try: "值得试",
  done: "已落地",
  ignored: "已忽略",
};

const ABSORB_STAGES = [
  { key: "unseen", label: "未看" },
  { key: "read", label: "了解" },
  { key: "trying", label: "实操中" },
  { key: "mastered", label: "已吸收" },
];

const ICONS = {
  spark: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>',
  bolt: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  folder: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  heart: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>',
  heartSm: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>',
  tag: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20.59 13.41 13.42 20.58a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><circle cx="7" cy="7" r="1.2"/></svg>',
  images: '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="14" height="14" rx="2"/><path d="M7 21h12a2 2 0 0 0 2-2V7"/></svg>',
  videoEmpty: '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="15" height="14" rx="2"/><polygon points="22 7 17 12 22 17 22 7"/></svg>',
  play: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><polygon points="7 5 20 12 7 19 7 5"/></svg>',
  pause: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>',
  left: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 18-6-6 6-6"/></svg>',
  right: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>',
};

const state = {
  overview: null,
  items: [],
  activeItemId: null,
  drawerTab: "ai",
  slideIdx: 0,
  messages: [],
  followups: [],
  cliConvId: "",
  selectedEngine: localStorage.getItem("douyin-butler-engine") || "",
  chatSending: false,
  streamAbort: null,
  playbackRate: 1.0,
  muted: false,
  notifications: { items: [], unread_count: 0, active_task: null },
  draftSettings: null,
  cliModelsCache: null,
  filter: {
    mode: "useful_all",
    value: "",
    status: "",
    q: "",
  },
  pollTimer: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtNum(n) {
  const v = Number(n) || 0;
  if (v >= 10000) return `${(v / 10000).toFixed(1)}万`;
  if (v >= 1000) return `${(v / 1000).toFixed(1)}K`;
  return String(v);
}

function fmtClock(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function showToast(msg) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch {}
    throw new Error(msg);
  }
  return res.json();
}

/* ============================================================================
   GFM Markdown Renderer (Prose, Headings, Tables, Lists, Code Blocks)
   ============================================================================ */

function renderInlineMd(str) {
  const src = String(str ?? "");
  const codeSpans = [];
  const protectedStr = src.replace(/`([^`\n]+)`/g, (_, code) => {
    const idx = codeSpans.length;
    codeSpans.push(`<code>${esc(code)}</code>`);
    return `\u0000IC${idx}\u0000`;
  });

  let html = esc(protectedStr)
    .replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, url) => {
      if (/^https?:\/\//i.test(url)) {
        return `<img class="md-inline-img" src="${url}" alt="${alt}" loading="lazy" />`;
      }
      const base = url.split("/").pop() || alt || "图片";
      return `<span class="md-file-chip">图片 · ${alt || base}</span>`;
    })
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer" class="chat-md-link">$1</a>')
    .replace(/\[([^\]]+)\]\((file:\/\/[^)\s]+)\)/g, '<span class="md-file-chip">$1</span>')
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/~~([^~\n]+)~~/g, "<del>$1</del>");

  codeSpans.forEach((span, idx) => {
    html = html.replace(`\u0000IC${idx}\u0000`, span);
  });
  return html;
}

function splitTableRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|")) s = s.slice(0, -1);
  const cells = [];
  let cur = "";
  let inCode = false;
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (ch === "`") inCode = !inCode;
    if (ch === "|" && !inCode && s[i - 1] !== "\\") {
      cells.push(cur.trim());
      cur = "";
    } else {
      cur += ch;
    }
  }
  cells.push(cur.trim());
  return cells;
}

function isTableSepLine(line) {
  const s = (line || "").trim();
  if (!s.includes("|") || !s.includes("-")) return false;
  const cells = splitTableRow(s);
  return cells.length >= 2 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function parseTableAligns(sepLine) {
  return splitTableRow(sepLine).map((c) => {
    const left = c.startsWith(":");
    const right = c.endsWith(":");
    if (left && right) return "center";
    if (right) return "right";
    return "left";
  });
}

function renderChatMd(str) {
  const raw = String(str ?? "").replace(/\r\n/g, "\n");
  if (!raw.trim()) return "";

  const lines = raw.split("\n");
  const blocks = [];
  let i = 0;

  const isBlockStart = (idx) => {
    if (idx >= lines.length) return true;
    const t = lines[idx].trim();
    if (!t) return true;
    if (/^```/.test(t) || /^#{1,6}\s+/.test(t) || /^(-{3,}|\*{3,}|_{3,})$/.test(t)) return true;
    if (/^>\s?/.test(t) || /^[-*+•]\s+/.test(t) || /^\d+\.\s+/.test(t)) return true;
    if (t.includes("|") && idx + 1 < lines.length && isTableSepLine(lines[idx + 1])) return true;
    return false;
  };

  while (i < lines.length) {
    const trimmed = lines[i].trim();
    if (!trimmed) { i++; continue; }

    const fenceMatch = trimmed.match(/^```([A-Za-z0-9_+-]*)/);
    if (fenceMatch) {
      const lang = fenceMatch[1] || "";
      i++;
      const codeLines = [];
      while (i < lines.length && !/^```/.test(lines[i].trim())) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length && /^```/.test(lines[i].trim())) i++;
      const langHtml = lang ? `<div class="md-code-lang">${esc(lang)}</div>` : "";
      blocks.push(`<div class="md-code-block">${langHtml}<pre><code>${esc(codeLines.join("\n"))}</code></pre></div>`);
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push('<hr class="md-hr" />');
      i++;
      continue;
    }

    const headMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headMatch) {
      const cls = headMatch[1].length <= 2 ? "md-h2" : "md-h3";
      blocks.push(`<div class="${cls}">${renderInlineMd(headMatch[2].trim())}</div>`);
      i++;
      continue;
    }

    if (trimmed.includes("|") && i + 1 < lines.length && isTableSepLine(lines[i + 1])) {
      const headers = splitTableRow(lines[i]);
      const aligns = parseTableAligns(lines[i + 1]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().includes("|") && !/^```/.test(lines[i].trim())) {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      const thead = `<thead><tr>${headers.map((h, ci) => `<th style="text-align:${aligns[ci] || "left"}">${renderInlineMd(h)}</th>`).join("")}</tr></thead>`;
      const tbody = rows.length
        ? `<tbody>${rows.map((r) => `<tr>${headers.map((_, ci) => `<td style="text-align:${aligns[ci] || "left"}">${renderInlineMd(r[ci] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody>`
        : "";
      blocks.push(`<div class="md-table-wrap"><table class="md-table">${thead}${tbody}</table></div>`);
      continue;
    }

    if (/^>\s?/.test(trimmed)) {
      const qLines = [];
      while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
        qLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      blocks.push(`<blockquote class="md-quote">${qLines.map((ql) => renderInlineMd(ql)).join("<br>")}</blockquote>`);
      continue;
    }

    if (/^[-*+•]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*+•]\s+/.test(lines[i].trim())) {
        const itemLines = [lines[i].trim().replace(/^[-*+•]\s+/, "")];
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*+•]|\d+\.)\s+/.test(lines[i])) {
          itemLines.push(lines[i].trim());
          i++;
        }
        items.push(`<li>${itemLines.map((x) => renderInlineMd(x)).join("<br>")}</li>`);
      }
      blocks.push(`<ul class="md-ul">${items.join("")}</ul>`);
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const startMatch = trimmed.match(/^(\d+)\.\s+/);
      const startNum = startMatch ? Number(startMatch[1]) : 1;
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        const itemLines = [lines[i].trim().replace(/^\d+\.\s+/, "")];
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*+•]|\d+\.)\s+/.test(lines[i])) {
          itemLines.push(lines[i].trim());
          i++;
        }
        items.push(`<li>${itemLines.map((x) => renderInlineMd(x)).join("<br>")}</li>`);
      }
      const startAttr = startNum > 1 ? ` start="${startNum}"` : "";
      blocks.push(`<ol class="md-ol"${startAttr}>${items.join("")}</ol>`);
      continue;
    }

    const pLines = [trimmed];
    i++;
    while (!isBlockStart(i)) {
      pLines.push(lines[i].trim());
      i++;
    }
    blocks.push(`<p class="md-p">${pLines.map((x) => renderInlineMd(x)).join("<br>")}</p>`);
  }

  return `<div class="md-prose">${blocks.join("")}</div>`;
}

function getAssistantName() {
  return state.overview?.ai_settings?.assistant_name || "AI 助手";
}

function formatEngineLabel(engine) {
  const e = String(engine || "");
  if (!e) return getAssistantName();
  if (e === "cli:local") return "CLI Agent";
  if (e.startsWith("cli:local:")) return `CLI · ${e.slice(10)}`;
  if (e.includes("::")) {
    const [pid, model] = e.split("::", 2);
    const prov = (state.overview?.ai_settings?.providers || []).find((p) => p.id === pid);
    return `${prov ? prov.name : pid} · ${model}`;
  }
  return e;
}

/* ============================================================================
   Theme
   ============================================================================ */

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("douyin-butler-theme", theme);
}

function initTheme() {
  const urlTheme = new URLSearchParams(window.location.search).get("theme");
  if (urlTheme === "dark" || urlTheme === "light") {
    applyTheme(urlTheme);
    return;
  }
  const saved = localStorage.getItem("douyin-butler-theme");
  if (saved === "dark" || saved === "light") {
    applyTheme(saved);
    return;
  }
  applyTheme("dark");
}

/* ============================================================================
   Top-Right Notification Bell & Active Task Drawer
   ============================================================================ */

async function loadNotifications() {
  try {
    const data = await api("/api/notifications?limit=40");
    state.notifications = data;
    renderNotificationBell();
    renderNotificationDrawer();
    updateTopSyncButton(state.overview, data.active_task);
  } catch {}
}

function renderNotificationBell() {
  const badge = document.getElementById("notifBadge");
  const liveDot = document.getElementById("notifLiveDot");
  const unread = Number(state.notifications.unread_count ?? state.overview?.unread_notifications ?? 0);
  const running = Boolean(state.notifications.active_task?.running || state.overview?.sync_state?.running);

  if (running) {
    liveDot.style.display = "block";
    badge.style.display = "none";
  } else {
    liveDot.style.display = "none";
    if (unread > 0) {
      badge.style.display = "inline-block";
      badge.textContent = unread > 99 ? "99+" : String(unread);
    } else {
      badge.style.display = "none";
    }
  }
}

function renderNotificationDrawer() {
  const activeSlot = document.getElementById("notifActiveTask");
  const listEl = document.getElementById("notifList");
  const task = state.notifications.active_task || state.overview?.sync_state || {};

  if (task.running) {
    const pct = task.total > 0 ? Math.min(100, Math.round((task.current / task.total) * 100)) : 35;
    const elapsed = task.elapsed_sec ? ` · ${task.elapsed_sec}s` : "";
    activeSlot.style.display = "block";
    activeSlot.innerHTML = `
      <div class="notif-active-top">
        <span class="notif-active-title">
          <span class="btn-spinner" style="display:inline-block;"></span>
          <span>${esc(task.title || "任务运行中")}${elapsed}</span>
        </span>
        ${task.can_cancel ? '<button id="btnCancelActiveTask" class="btn-cancel-task">中止任务</button>' : ""}
      </div>
      <div class="notif-active-msg">${esc(task.message || "处理中...")}</div>
      <div class="notif-progress-track"><div class="notif-progress-bar" style="width:${pct}%"></div></div>
    `;
    const cancelBtn = document.getElementById("btnCancelActiveTask");
    if (cancelBtn) {
      cancelBtn.addEventListener("click", cancelActiveTask);
    }
  } else {
    activeSlot.style.display = "none";
    activeSlot.innerHTML = "";
  }

  const items = state.notifications.items || [];
  const headTitle = document.querySelector("#notifPopover .notif-title");
  if (headTitle) {
    const unreadCnt = items.filter((n) => !n.is_read).length;
    headTitle.innerHTML = unreadCnt > 0
      ? `<span>通知中心</span><span class="notif-unread-pill tabular-nums">${unreadCnt} 条未读</span>`
      : `<span>通知中心</span>`;
  }
  if (items.length === 0) {
    listEl.innerHTML = '<div class="notif-empty">暂无通知消息</div>';
    return;
  }

  listEl.innerHTML = items
    .map((n) => {
      const ts = (n.created_at || "").slice(5, 16);
      const actBtn = n.action_type
        ? `<div class="notif-item-foot"><button class="notif-action-btn" data-notif-action="${esc(n.action_type)}">${esc(n.action_label || "前往处理")}</button></div>`
        : "";
      return `<div class="notif-item${n.is_read ? "" : " unread"}">
        <span class="notif-dot-col"><span class="notif-dot ${esc(n.level || "info")}" aria-hidden="true"></span></span>
        <div class="notif-item-body">
          <div class="notif-item-head">
            <span class="notif-item-title">${esc(n.title || "系统消息")}</span>
            <span class="notif-time tabular-nums">${esc(ts)}</span>
          </div>
          <div class="notif-item-msg">${esc(n.message || "")}</div>
          ${actBtn}
        </div>
      </div>`;
    })
    .join("");

  listEl.querySelectorAll("[data-notif-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.dataset.notifAction;
      closeAllPopovers();
      if (act === "login") triggerLogin(false);
      else if (act === "settings") openAiSettingsModal();
    });
  });
}

async function cancelActiveTask() {
  try {
    await api("/api/tasks/cancel", { method: "POST" });
    showToast("已中止当前任务并释放锁");
    await Promise.all([loadNotifications(), loadAll()]);
  } catch (e) {
    showToast(e.message);
  }
}

function closeAllPopovers() {
  document.getElementById("notifPopover")?.classList.remove("open");
  document.getElementById("btnNotifBell")?.setAttribute("aria-expanded", "false");
  document.getElementById("accountMenu")?.classList.remove("open");
}

async function toggleNotificationPopover(forceOpen = null) {
  const pop = document.getElementById("notifPopover");
  const bell = document.getElementById("btnNotifBell");
  const willOpen = forceOpen !== null ? forceOpen : !pop.classList.contains("open");
  closeAllPopovers();
  if (willOpen) {
    pop.classList.add("open");
    bell.setAttribute("aria-expanded", "true");
    await loadNotifications();
    if ((state.notifications.unread_count || 0) > 0) {
      api("/api/notifications/read", { method: "POST", body: JSON.stringify({}) })
        .then(() => {
          state.notifications.unread_count = 0;
          renderNotificationBell();
        })
        .catch(() => {});
    }
  }
}

/* ============================================================================
   Hero Analyze Bar & Main Chrome
   ============================================================================ */

function updateTopSyncButton(ov, stOverride) {
  const btn = document.getElementById("btnSync");
  const txt = document.getElementById("btnSyncText");
  const pctEl = document.getElementById("btnSyncPct");
  const fill = document.getElementById("btnSyncFill");
  const wash = document.getElementById("btnSyncWash");
  if (!btn || !txt || !pctEl || !fill || !wash) return;

  const st = stOverride || state.notifications?.active_task || ov?.sync_state || {};
  if (st.running && st.kind === "sync") {
    const pct = st.total > 0
      ? Math.max(5, Math.min(99, Math.round((Number(st.current || 0) / Number(st.total)) * 100)))
      : Math.min(92, 12 + Number(st.elapsed_sec || 0) * 3);
    const msg = String(st.message || "");
    const shortLabel = msg.includes("AI") || msg.includes("归类") ? "归类中" : "同步中";
    btn.classList.add("is-loading");
    txt.textContent = shortLabel;
    pctEl.textContent = `${pct}%`;
    pctEl.style.display = "inline-block";
    fill.style.width = `${pct}%`;
    wash.style.width = `${pct}%`;
    btn.title = `${msg || "正在增量同步..."}（点击查看详情或中止）`;
    return;
  }

  btn.classList.remove("is-loading");
  txt.textContent = "增量同步";
  pctEl.style.display = "none";
  pctEl.textContent = "0%";
  fill.style.width = "0%";
  wash.style.width = "0%";
  btn.title = "增量同步抖音收藏与喜欢";
}

function updateTopRightAnalyzeButton(ov, stOverride) {
  const statusBtn = document.getElementById("llmStatusBtn");
  const btn = document.getElementById("btnBatchAnalyze");
  const txt = document.getElementById("btnBatchText");
  const fill = document.getElementById("btnBatchFill");
  const st = stOverride || ov?.sync_state || {};

  if (st.running && st.kind === "analyze") {
    const pct = st.total > 0 ? Math.min(100, Math.round((st.current / st.total) * 100)) : 25;
    statusBtn.textContent = st.title || "AI 批量分析中";
    btn.style.display = "inline-flex";
    btn.classList.add("is-loading");
    btn.disabled = true;
    txt.textContent = st.total > 0 ? `分析中 ${st.current}/${st.total}` : (st.message || "分析中...");
    fill.style.width = `${pct}%`;
    return;
  }

  btn.classList.remove("is-loading");
  btn.disabled = false;
  fill.style.width = "0%";
  if (!ov) return;

  const eff = ov.ai_settings?.effective_analysis || {};
  if (eff.configured) {
    let tag = "";
    if (eff.provider_kind === "cli") {
      const cliLabel = eff.provider_name || "本机 CLI";
      tag = eff.model ? `${cliLabel} · ${eff.model}` : cliLabel;
    } else {
      tag = `${eff.provider_kind === "local" ? "本地" : "云端"} · ${eff.model}`;
    }
    if (ov.fallback_count > 0) {
      statusBtn.textContent = `分析模型：${tag}`;
      btn.style.display = "inline-flex";
      txt.textContent = `AI 批量分析 (${ov.fallback_count})`;
    } else {
      statusBtn.textContent = `分析模型：${tag} · 已全部分析`;
      btn.style.display = "none";
    }
  } else {
    statusBtn.textContent = "未配置分析模型 · 点击设置";
    btn.style.display = ov.fallback_count > 0 ? "inline-flex" : "none";
    txt.textContent = `规则预分类 (${ov.fallback_count})`;
  }
}

function renderChromeAndProfile() {
  const ov = state.overview;
  if (!ov) return;
  const prof = ov.profile || {};
  const loggedIn = Boolean(prof.logged_in || (ov.has_chrome_profile && prof.nickname));

  const slot = document.getElementById("accountSlot");
  if (loggedIn) {
    const avHtml = prof.avatar_local
      ? `<img class="account-avatar" src="/media/${esc(prof.avatar_local)}" alt="" />`
      : `<span class="online-dot"></span>`;
    slot.innerHTML = `<button id="btnAccount" class="account-pill" title="管理抖音账号登录态">
      ${avHtml}
      <span>${esc(prof.nickname || "已登录")}</span>
      <span class="online-dot" aria-hidden="true"></span>
    </button>`;
    document.getElementById("btnAccount").addEventListener("click", (e) => {
      e.stopPropagation();
      const menu = document.getElementById("accountMenu");
      const open = !menu.classList.contains("open");
      closeAllPopovers();
      if (open) menu.classList.add("open");
    });
  } else {
    slot.innerHTML = `<button id="btnLogin" class="btn btn-secondary">登录抖音</button>`;
    document.getElementById("btnLogin").addEventListener("click", () => triggerLogin(false));
  }

  const heroAvatar = document.getElementById("heroAvatar");
  if (prof.avatar_local) {
    heroAvatar.innerHTML = `<img src="/media/${esc(prof.avatar_local)}" alt="" />`;
  } else {
    heroAvatar.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="8" r="4"/><path d="M4 20c1.6-4 5-6 8-6s6.4 2 8 6"/></svg>';
  }
  document.getElementById("heroName").textContent = prof.nickname || (loggedIn ? "抖音用户" : "未绑定抖音账号");
  const badge = document.getElementById("heroStatusBadge");
  badge.textContent = loggedIn ? "已登录" : "未登录";
  badge.classList.toggle("connected", loggedIn);

  const statsEl = document.getElementById("heroStats");
  if (loggedIn) {
    const parts = [];
    if (prof.following_count) parts.push(`关注 ${fmtNum(prof.following_count)}`);
    if (prof.follower_count) parts.push(`粉丝 ${fmtNum(prof.follower_count)}`);
    if (prof.total_favorited) parts.push(`获赞 ${fmtNum(prof.total_favorited)}`);
    if (prof.unique_id) parts.push(`抖音号 ${prof.unique_id}`);
    parts.push(`精选干货 ${ov.useful_total} 条`);
    if (ov.entertainment_count > 0) parts.push(`娱乐归档 ${ov.entertainment_count} 条`);
    statsEl.textContent = parts.join(" · ");
  } else {
    statsEl.textContent = "点击右上角「登录抖音」在本机扫码一次，即可按需执行无头增量同步";
  }

  document.getElementById("chatTabLabel").textContent = `${getAssistantName()}对话`;
  updateTopSyncButton(ov);
  updateTopRightAnalyzeButton(ov);
  syncEngineDropdown(ov);
  renderNotificationBell();

  const mainViews = [
    { mode: "useful_all", val: "", label: "精选干货", icon: ICONS.spark, count: ov.useful_total || 0 },
    { mode: "verdict_try", val: "try", label: "值得实操", icon: ICONS.bolt, count: ov.verdicts?.try || 0 },
    { mode: "source_collection", val: "collection", label: "我的收藏", icon: ICONS.folder, count: ov.sources?.collection || 0 },
    { mode: "source_like", val: "like", label: "我的喜欢", icon: ICONS.heart, count: ov.sources?.like || 0 },
  ];
  document.getElementById("railMain").innerHTML = mainViews
    .map((v) => {
      const active = state.filter.mode === v.mode ? " active" : "";
      return `<button class="rail-item${active}" data-nav="${v.mode}" data-val="${esc(v.val)}">
        <span class="rail-ico">${v.icon}</span>
        <span class="rail-label">${v.label}</span>
        <span class="rail-count tabular-nums">${v.count}</span>
      </button>`;
    })
    .join("");

  const usefulCats = (ov.categories || []).filter((c) => c.label !== "生活与娱乐" && c.label !== "待归类");
  document.getElementById("railCats").innerHTML = usefulCats
    .map((c) => {
      const active = state.filter.mode === "category" && state.filter.value === c.label ? " active" : "";
      return `<button class="rail-item${active}" data-nav="category" data-val="${esc(c.label)}">
        <span class="rail-ico">${ICONS.tag}</span>
        <span class="rail-label">${esc(c.label)}</span>
        <span class="rail-count tabular-nums">${c.count}</span>
      </button>`;
    })
    .join("");

  const cols = ov.collections || [];
  const colWrap = document.getElementById("railColWrap");
  if (cols.length > 0) {
    colWrap.style.display = "block";
    document.getElementById("railCols").innerHTML = cols
      .map((c) => {
        const active = state.filter.mode === "collection" && state.filter.value === c.name ? " active" : "";
        return `<button class="rail-item${active}" data-nav="collection" data-val="${esc(c.name)}">
          <span class="rail-ico">${ICONS.folder}</span>
          <span class="rail-label">${esc(c.name)}</span>
          <span class="rail-count tabular-nums">${c.count}</span>
        </button>`;
      })
      .join("");
  } else {
    colWrap.style.display = "none";
  }

  document.getElementById("entCount").textContent = String(ov.entertainment_count || 0);
  document.getElementById("btnArchiveEnt").classList.toggle("active", state.filter.mode === "entertainment");

  const tabs = [
    { mode: "useful_all", val: "", label: "全部干货", count: ov.useful_total || 0 },
    ...usefulCats.filter((c) => c.count > 0 || !c.is_system).map((c) => ({
      mode: "category",
      val: c.label,
      label: c.label,
      count: c.count,
    })),
  ];
  if (state.filter.mode === "entertainment") {
    tabs.push({ mode: "entertainment", val: "生活与娱乐", label: "娱乐归档", count: ov.entertainment_count || 0 });
  }
  document.getElementById("tabStrip").innerHTML = tabs
    .map((t) => {
      const active = state.filter.mode === t.mode && state.filter.value === t.val ? " active" : "";
      return `<button class="utab${active}" role="tab" aria-selected="${active ? "true" : "false"}" data-nav="${t.mode}" data-val="${esc(t.val)}">
        <span>${esc(t.label)}</span>
        <span class="utab-count tabular-nums">${t.count}</span>
      </button>`;
    })
    .join("");

  document.getElementById("btnClearDemo").style.display = ov.demo_count > 0 ? "inline-flex" : "none";
}

/* ============================================================================
   6-Column Poster Wall & Hover Preview
   ============================================================================ */

function attachHoverAutoplay(wrap) {
  wrap.querySelectorAll(".vcard").forEach((card) => {
    const aid = card.dataset.id;
    const it = state.items.find((x) => x.aweme_id === aid);
    if (!it || it.media_type === "images" || (!it.has_video && !it.can_preview)) return;

    const poster = card.querySelector(".vcard-poster");
    let hoverTimer = null;
    let vidEl = null;
    let hovering = false;

    const cleanupVideo = () => {
      if (vidEl) {
        vidEl.classList.remove("playing");
        vidEl.pause();
        vidEl.removeAttribute("src");
        vidEl.load();
        vidEl.remove();
        vidEl = null;
      }
    };

    const mountAndPlay = () => {
      if (!hovering) return;
      const coverImg = poster.querySelector("img");
      if (coverImg && !coverImg.complete) return;
      if (!vidEl) {
        vidEl = document.createElement("video");
        vidEl.className = "vcard-hover-video";
        vidEl.src = `/api/video/${encodeURIComponent(aid)}?preview=1&cache=1`;
        vidEl.muted = true;
        vidEl.loop = true;
        vidEl.playsInline = true;
        vidEl.preload = "auto";
        vidEl.addEventListener("error", () => {
          cleanupVideo();
        }, { once: true });
        poster.appendChild(vidEl);
      }
      vidEl.play().then(() => {
        if (hovering && vidEl) vidEl.classList.add("playing");
      }).catch(() => {});
    };

    card.addEventListener("mouseenter", () => {
      hovering = true;
      hoverTimer = setTimeout(() => { if (hovering) mountAndPlay(); }, 240);
    });

    card.addEventListener("mouseleave", () => {
      hovering = false;
      clearTimeout(hoverTimer);
      cleanupVideo();
    });
  });
}

function renderWall() {
  const wrap = document.getElementById("wallContainer");
  if (state.items.length === 0) {
    wrap.innerHTML = `<div class="empty-state">
      <p>当前分类下暂无内容。</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;">
        <button class="btn btn-primary" onclick="document.getElementById('btnSync').click()">增量同步</button>
        <button class="btn btn-secondary" onclick="document.getElementById('btnOpenImport').click()">粘贴单条链接</button>
      </div>
    </div>`;
    return;
  }

  wrap.innerHTML = `<div class="video-grid">${state.items
    .map((it, idx) => {
      const eager = idx < 12;
      const loadingAttr = eager ? 'loading="eager" fetchpriority="high"' : 'loading="lazy"';
      const coverHtml = it.cover_local
        ? `<img src="/media/${esc(it.cover_local)}" alt="${esc(it.title)}" ${loadingAttr} decoding="async" />`
        : ICONS.videoEmpty;
      const posterCls = it.cover_local ? "vcard-poster is-loading" : "vcard-poster";
      const isImages = it.media_type === "images";
      const slideCount = (it.images_local || []).length;
      const typeTag = isImages
        ? `<span class="vcard-type">${ICONS.images}<span>${slideCount > 1 ? `图文 ${slideCount}P` : "图文"}</span></span>`
        : "";
      const dateStr = (it.published_at || it.synced_at || "").slice(5, 10);

      let rightMeta = state.filter.mode === "category" ? "" : `<span class="vcard-cat">${esc(it.category)}</span>`;
      if (it.absorption_stage === "mastered") {
        rightMeta = `<span class="badge badge-skip_installed">已吸收</span>`;
      } else if (it.msg_count > 0) {
        rightMeta = `<span class="vcard-cat tabular-nums">对话 ${it.msg_count}</span>`;
      }

      return `<article class="vcard" data-id="${esc(it.aweme_id)}" tabindex="0">
        <div class="${posterCls}">
          ${coverHtml}
          ${typeTag}
          <div class="vcard-scrim tabular-nums">
            <span class="scrim-stat">${ICONS.heartSm}${fmtNum(it.like_count)}</span>
            <span class="scrim-date">${esc(dateStr)}</span>
          </div>
        </div>
        <div class="vcard-info">
          <h3 class="vcard-title">${esc(it.title)}</h3>
          <div class="vcard-meta">
            <span class="vcard-author">@${esc(it.author || "未知")}</span>
            ${rightMeta}
          </div>
        </div>
      </article>`;
    })
    .join("")}</div>`;

  wrap.querySelectorAll(".vcard-poster img").forEach((img) => {
    const poster = img.closest(".vcard-poster");
    const markLoaded = () => {
      img.classList.add("is-loaded");
      if (poster) poster.classList.remove("is-loading");
    };
    if (img.complete && img.naturalWidth > 0) {
      markLoaded();
    } else {
      img.addEventListener("load", markLoaded, { once: true });
      img.addEventListener("error", () => {
        if (!img.dataset.retried) {
          img.dataset.retried = "1";
          const sep = img.src.includes("?") ? "&" : "?";
          setTimeout(() => { img.src = `${img.src}${sep}r=1`; }, 400);
          return;
        }
        if (poster) poster.classList.remove("is-loading");
      });
    }
  });

  attachHoverAutoplay(wrap);
}

/* ============================================================================
   Theater & Unified Multi-Provider Chat Drawer
   ============================================================================ */

function syncEngineDropdown(ov) {
  const sel = document.getElementById("selectChatEngine");
  if (!sel || !ov) return;
  const cfg = ov.ai_settings || {};
  const providers = (cfg.providers || []).filter((p) => p.enabled && p.base_url);
  const effChat = cfg.effective_chat || {};

  const opts = [];
  const addedVals = new Set();

  if (effChat.configured) {
    const defVal = effChat.provider_id === "cli:local"
      ? (effChat.model ? `cli:local::${effChat.model}` : "cli:local")
      : `${effChat.provider_id}::${effChat.model}`;
    const defModelLabel = effChat.model || "默认模型";
    opts.push(`<option value="${esc(defVal)}">默认 · ${esc(effChat.provider_name)} / ${esc(defModelLabel)}</option>`);
    addedVals.add(defVal);
  }

  for (const p of providers) {
    const models = p.cached_models || [];
    for (const m of models.slice(0, 12)) {
      const v = `${p.id}::${m}`;
      if (addedVals.has(v)) continue;
      addedVals.add(v);
      opts.push(`<option value="${esc(v)}">${esc(p.name)} · ${esc(m)}</option>`);
    }
  }

  if (cfg.enable_cli_agent && cfg.cli_agent_available) {
    const cliName = cfg.cli_agent_name || "本机 CLI Agent";
    const cliVal = cfg.cli_agent_model ? `cli:local::${cfg.cli_agent_model}` : "cli:local";
    if (!addedVals.has(cliVal)) {
      const cliLabel = cfg.cli_agent_model ? `${cliName} · ${cfg.cli_agent_model}` : cliName;
      opts.push(`<option value="${esc(cliVal)}">${esc(cliLabel)}</option>`);
      addedVals.add(cliVal);
    }
  }

  if (opts.length === 0) {
    opts.push('<option value="__CONFIGURE__">尚未配置模型（点右侧齿轮添加）</option>');
  }

  sel.innerHTML = opts.join("");
  if (state.selectedEngine && addedVals.has(state.selectedEngine)) {
    sel.value = state.selectedEngine;
  } else if (effChat.configured) {
    const defVal = `${effChat.provider_id}::${effChat.model}`;
    sel.value = defVal;
    state.selectedEngine = defVal;
  } else {
    state.selectedEngine = sel.value;
  }
}

function stopTheaterVideo() {
  const v = document.getElementById("theaterVideo");
  if (v) {
    v.pause();
    v.removeAttribute("src");
    v.load();
  }
}

async function openTheater(awemeId, initialTab = null) {
  const idx = state.items.findIndex((x) => x.aweme_id === awemeId);
  if (idx < 0) return;
  if (state.streamAbort) {
    state.streamAbort.abort();
    state.streamAbort = null;
  }
  stopTheaterVideo();
  state.activeItemId = awemeId;
  state.slideIdx = 0;
  if (initialTab) state.drawerTab = initialTab;
  state.messages = [];
  state.followups = [];
  state.cliConvId = "";

  const it = state.items[idx];
  document.getElementById("theaterModal").classList.add("open");
  renderTheaterStage(it, idx);
  renderDrawerTabs();
  renderDrawerBody(it);

  try {
    const res = await api(`/api/items/${encodeURIComponent(awemeId)}/messages`);
    if (state.activeItemId !== awemeId) return;
    state.messages = res.messages || [];
    state.followups = res.followups || [];
    state.cliConvId = res.cli_conv_id || "";
    document.getElementById("chatCountBadge").textContent = String(state.messages.length);
    renderDrawerBody(it);
  } catch {}
}

function closeTheater() {
  if (state.streamAbort) {
    state.streamAbort.abort();
    state.streamAbort = null;
  }
  stopTheaterVideo();
  document.getElementById("theaterMediaHost").innerHTML = "";
  document.getElementById("theaterModal").classList.remove("open");
  state.activeItemId = null;
}

function stepTheater(delta) {
  if (!state.activeItemId || state.items.length === 0) return;
  const idx = state.items.findIndex((x) => x.aweme_id === state.activeItemId);
  if (idx < 0) return;
  const next = state.items[(idx + delta + state.items.length) % state.items.length];
  openTheater(next.aweme_id);
}

function renderTheaterStage(it, idx) {
  const blurBg = document.getElementById("theaterBlurBg");
  blurBg.src = it.cover_local ? `/media/${it.cover_local}` : "";
  document.getElementById("theaterIndexPill").textContent = `${idx + 1} / ${state.items.length}`;

  document.getElementById("railLikeCount").textContent = fmtNum(it.like_count);
  document.getElementById("railCollectCount").textContent = fmtNum(it.collect_count);
  document.getElementById("railOriginLink").href = it.share_url || "https://www.douyin.com/";

  const isMastered = it.absorption_stage === "mastered";
  document.getElementById("btnRailMastered").classList.toggle("mastered", isMastered);
  document.getElementById("railMasteredText").textContent = isMastered ? "已吸收" : "吸收";

  const dateFull = (it.published_at || it.synced_at || "").slice(0, 10);
  document.getElementById("theaterAuthorLine").textContent = `@${it.author || "未知"}${dateFull ? ` · ${dateFull}` : ""}`;
  document.getElementById("theaterTitle").textContent = it.title || it.desc || "";

  const host = document.getElementById("theaterMediaHost");
  const controls = document.getElementById("theaterControls");

  if (it.media_type === "images") {
    controls.style.display = "none";
    const imgs = (it.images_local && it.images_local.length > 0) ? it.images_local : (it.cover_local ? [it.cover_local] : []);
    if (state.slideIdx >= imgs.length) state.slideIdx = 0;
    const navHtml = imgs.length > 1
      ? `<button class="slide-nav-btn slide-prev" id="btnSlidePrev" aria-label="上一张">${ICONS.left}</button>
         <button class="slide-nav-btn slide-next" id="btnSlideNext" aria-label="下一张">${ICONS.right}</button>`
      : "";
    host.innerHTML = imgs.length
      ? `<img class="theater-slide-img" src="/media/${esc(imgs[state.slideIdx])}" alt="${esc(it.title)}" />${navHtml}`
      : `<div style="color:#989CAE;">暂无图片缓存</div>`;
    if (imgs.length > 1) {
      document.getElementById("btnSlidePrev").onclick = (e) => {
        e.stopPropagation();
        state.slideIdx = (state.slideIdx - 1 + imgs.length) % imgs.length;
        renderTheaterStage(it, idx);
      };
      document.getElementById("btnSlideNext").onclick = (e) => {
        e.stopPropagation();
        state.slideIdx = (state.slideIdx + 1) % imgs.length;
        renderTheaterStage(it, idx);
      };
    }
    return;
  }

  controls.style.display = "flex";
  document.getElementById("theaterTime").textContent = "00:00 / 00:00";
  document.getElementById("theaterScrubFill").style.setProperty("--scrub", "0%");
  document.getElementById("btnRate").textContent = `${state.playbackRate.toFixed(1)}x`;

  const loadingHtml = it.has_video
    ? ""
    : `<div id="theaterLoadingPill" class="theater-loading-pill"><span class="btn-spinner" style="display:inline-block;"></span><span>正在缓冲首帧…</span></div>`;
  host.innerHTML = `<video id="theaterVideo" class="theater-video" src="/api/video/${encodeURIComponent(it.aweme_id)}" poster="${it.cover_local ? `/media/${esc(it.cover_local)}` : ""}" preload="auto" playsinline loop></video>
    <div id="theaterPauseBadge" class="theater-pause-badge" style="display:none;">${ICONS.play}</div>
    ${loadingHtml}`;

  const vid = document.getElementById("theaterVideo");
  vid.muted = state.muted;
  vid.playbackRate = state.playbackRate;

  const hideLoading = () => document.getElementById("theaterLoadingPill")?.remove();
  const syncPlayIcon = () => {
    document.getElementById("iconPlayState").innerHTML = vid.paused
      ? '<polygon points="7 5 20 12 7 19 7 5"/>'
      : '<rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/>';
    const pb = document.getElementById("theaterPauseBadge");
    if (pb) pb.style.display = vid.paused ? "grid" : "none";
  };

  vid.addEventListener("loadeddata", hideLoading);
  vid.addEventListener("canplay", hideLoading);
  vid.addEventListener("playing", () => { hideLoading(); syncPlayIcon(); });
  vid.addEventListener("play", syncPlayIcon);
  vid.addEventListener("pause", syncPlayIcon);
  vid.addEventListener("error", () => {
    if (state.activeItemId !== it.aweme_id) return;
    host.innerHTML = `${it.cover_local ? `<img class="theater-slide-img" src="/media/${esc(it.cover_local)}" alt="" />` : ""}
      <div class="theater-loading-pill">暂未获取到播放直链，可点右侧「原链」打开</div>`;
  });
  vid.addEventListener("timeupdate", () => {
    const dur = vid.duration || 0;
    const cur = vid.currentTime || 0;
    document.getElementById("theaterTime").textContent = `${fmtClock(cur)} / ${fmtClock(dur)}`;
    document.getElementById("theaterScrubFill").style.setProperty("--scrub", `${dur > 0 ? (cur / dur) * 100 : 0}%`);
  });
  vid.addEventListener("loadedmetadata", () => {
    document.getElementById("theaterTime").textContent = `00:00 / ${fmtClock(vid.duration)}`;
  });

  vid.play().catch(() => {
    vid.muted = true;
    vid.play().catch(() => syncPlayIcon());
  });
}

function renderDrawerTabs() {
  document.querySelectorAll(".dtab").forEach((btn) => {
    const active = btn.dataset.dtab === state.drawerTab;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
}

function renderDrawerBody(it, opts = {}) {
  const body = document.getElementById("drawerBody");
  if (!it) return;
  const prevScrollTop = body.scrollTop;
  const assistantName = getAssistantName();

  if (state.drawerTab === "ai") {
    const vLabel = VERDICT_LABEL[it.ai_verdict] || "待分析";
    const curStage = it.absorption_stage || (it.status === "done" ? "mastered" : "unseen");
    const projsHtml = (it.ai_projects && it.ai_projects.length > 0)
      ? `<div class="section-block">
          <div class="section-label">提取到的项目 / 工具</div>
          <div class="chip-row">${it.ai_projects.map((p) => `<span class="chip mono">${esc(p)}</span>`).join("")}</div>
        </div>`
      : "";

    const followupsHtml = (state.followups || []).length > 0
      ? `<div class="section-block">
          <div class="section-label">快捷追问</div>
          <div class="followup-list">
            ${state.followups.map((q) => `<button class="followup-chip" data-ask="${esc(q)}">${esc(q)}</button>`).join("")}
          </div>
        </div>`
      : "";

    body.innerHTML = `
      <div class="ai-header-row">
        <div class="ai-tags">
          <span class="badge badge-${esc(it.ai_verdict)}">${esc(vLabel)}</span>
          <span class="chip">${esc(it.category)}</span>
        </div>
        <button id="btnReanalyzeOne" class="btn btn-ghost">重新分析</button>
      </div>

      <div class="ai-title">${esc(it.title)}</div>

      <div class="ai-card">
        <div class="section-label">核心提炼</div>
        <div class="section-text">${esc(it.ai_summary || "尚未生成深度摘要，可在配置分析模型后点右上「重新分析」。")}</div>
      </div>

      <div class="ai-card">
        <div class="section-label">行动建议</div>
        <div class="section-text">${esc(it.ai_advice || "暂无建议")}</div>
      </div>

      ${projsHtml}

      <div class="section-block">
        <div class="section-label">吸收与落地进度</div>
        <div class="absorb-bar">
          ${ABSORB_STAGES.map((s) => `<button class="absorb-step${curStage === s.key ? " active" : ""}" data-stage="${s.key}">${s.label}</button>`).join("")}
        </div>
      </div>

      ${followupsHtml}
    `;

    document.getElementById("btnReanalyzeOne").addEventListener("click", async () => {
      showToast("正在调用已配置的分析模型...");
      try {
        const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}/reanalyze`, { method: "POST" });
        updateItemInState(updated);
        renderDrawerBody(updated);
        showToast("分析结果已更新");
      } catch (e) {
        showToast(e.message);
      }
    });

    body.querySelectorAll("[data-stage]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const nextStage = btn.dataset.stage;
        const payload = { absorption_stage: nextStage };
        if (nextStage === "mastered") payload.status = "done";
        else if (it.status === "done") payload.status = "try";
        const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        updateItemInState(updated);
        const idx = state.items.findIndex((x) => x.aweme_id === updated.aweme_id);
        renderTheaterStage(updated, idx);
        renderDrawerBody(updated);
        showToast(`吸收进度已更新为「${btn.textContent}」`);
      });
    });

    body.querySelectorAll("[data-ask]").forEach((btn) => {
      btn.addEventListener("click", () => sendChatMessage(btn.dataset.ask));
    });
    return;
  }

  if (state.drawerTab === "chat") {
    const cliBanner = state.cliConvId
      ? `<div class="cli-banner">
          <span class="cli-banner-left">已绑定 ${esc(state.overview?.ai_settings?.cli_agent_name || "本机 CLI")} 会话 <span class="mono">${esc(state.cliConvId.slice(0, 8))}</span></span>
          <button id="btnResetCliSession" class="cli-banner-btn">重开</button>
        </div>`
      : "";

    const msgsHtml = (state.messages || []).length === 0
      ? `<div class="chat-empty">这条视频还没有对话记录。你可以直接使用已配置的云端或本地模型围绕内容追问，对话记录会自动保存在本地数据库。</div>
         <div class="followup-list">
           ${(state.followups || []).map((q) => `<button class="followup-chip" data-ask="${esc(q)}">${esc(q)}</button>`).join("")}
         </div>`
      : `<div class="chat-list">${state.messages
          .map((m) => {
            const who = m.role === "user" ? "我" : `${assistantName} · ${formatEngineLabel(m.engine)}`;
            const t = (m.created_at || "").slice(5, 16);
            if (m._streaming) {
              const stepsHtml = (m.steps || [])
                .map((s) => `<div class="stream-step-line${s.state === "ACTIVE" ? " active" : ""}"><span class="stream-step-dot"></span><span>${esc(s.label)}${s.detail ? ` · ${esc(s.detail)}` : ""}</span></div>`)
                .join("");
              return `<div class="chat-msg assistant" id="liveStreamMsg">
                <div class="chat-meta tabular-nums">${esc(who)} · 输出中</div>
                <div class="chat-bubble">
                  <div id="liveStreamSteps" class="stream-steps" style="${stepsHtml ? "" : "display:none;"}">${stepsHtml}</div>
                  <div id="liveStreamContent">${m.content ? renderChatMd(m.content) : '<span style="color:var(--text-secondary);">正在生成回复…</span>'}<span class="stream-cursor"></span></div>
                </div>
              </div>`;
            }
            return `<div class="chat-msg ${m.role}">
              <div class="chat-meta tabular-nums">${esc(who)}${t ? ` · ${esc(t)}` : ""}</div>
              <div class="chat-bubble">${m.role === "user" ? esc(m.content) : renderChatMd(m.content)}</div>
            </div>`;
          })
          .join("")}</div>`;

    const clearBtnHtml = state.messages.length > 0 && !state.chatSending
      ? `<div style="display:flex;justify-content:flex-end;"><button id="btnClearChat" class="btn btn-ghost">清空对话记录</button></div>`
      : "";

    body.innerHTML = `${cliBanner}${msgsHtml}${clearBtnHtml}`;
    body.scrollTop = opts.preserveScroll ? prevScrollTop : body.scrollHeight;

    document.getElementById("btnResetCliSession")?.addEventListener("click", async () => {
      await api(`/api/items/${encodeURIComponent(it.aweme_id)}/reset-session`, { method: "POST" });
      state.cliConvId = "";
      renderDrawerBody(it);
      showToast("已解绑 CLI 会话");
    });

    body.querySelectorAll("[data-ask]").forEach((btn) => {
      btn.addEventListener("click", () => sendChatMessage(btn.dataset.ask));
    });
    document.getElementById("btnClearChat")?.addEventListener("click", async () => {
      await api(`/api/items/${encodeURIComponent(it.aweme_id)}/messages`, { method: "DELETE" });
      state.messages = [];
      it.msg_count = 0;
      document.getElementById("chatCountBadge").textContent = "0";
      renderWall();
      renderDrawerBody(it);
      showToast("已清空本条视频对话记录");
    });
    return;
  }

  // Tab 3: Notes & Archive
  const cats = (state.overview?.categories || []).map((c) => c.label);
  const catOptions = cats.map((c) => `<option value="${esc(c)}"${c === it.category ? " selected" : ""}>${esc(c)}</option>`).join("");
  const statusOptions = Object.entries(STATUS_LABEL).map(([k, v]) => `<option value="${k}"${k === it.status ? " selected" : ""}>${v}</option>`).join("");

  body.innerHTML = `
    <div class="control-grid">
      <div class="section-block">
        <label class="section-label" for="metaCategory">所属分类</label>
        <select id="metaCategory" class="field-select">${catOptions}</select>
      </div>
      <div class="section-block">
        <label class="section-label" for="metaStatus">处理状态</label>
        <select id="metaStatus" class="field-select">${statusOptions}</select>
      </div>
    </div>

    <div class="section-block">
      <label class="section-label" for="metaNote">个人备注（自动同步本地 Markdown）</label>
      <textarea id="metaNote" class="field-textarea" placeholder="记录思考、参数或关联项目...">${esc(it.user_note || "")}</textarea>
    </div>

    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
      <button id="btnSaveMetaNote" class="btn btn-primary">保存备注</button>
      <button id="btnDeleteMetaItem" class="btn btn-ghost">删除条目</button>
    </div>

    <details class="origin-details" open>
      <summary>抖音原帖文案</summary>
      <p>${esc(it.desc || "无文案")}</p>
    </details>
  `;

  document.getElementById("metaCategory").addEventListener("change", async (e) => {
    const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ category: e.target.value }),
    });
    updateItemInState(updated);
    showToast(`已归入「${updated.category}」`);
  });

  document.getElementById("metaStatus").addEventListener("change", async (e) => {
    const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ status: e.target.value }),
    });
    updateItemInState(updated);
    showToast("状态已更新");
  });

  document.getElementById("btnSaveMetaNote").addEventListener("click", async () => {
    const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ user_note: document.getElementById("metaNote").value }),
    });
    updateItemInState(updated);
    showToast("备注已保存并导出 Markdown");
  });

  document.getElementById("btnDeleteMetaItem").addEventListener("click", async () => {
    await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, { method: "DELETE" });
    closeTheater();
    showToast("条目已删除");
    await loadAll();
  });
}

function updateItemInState(updated) {
  const idx = state.items.findIndex((x) => x.aweme_id === updated.aweme_id);
  if (idx >= 0) {
    updated.msg_count = state.messages.length;
    state.items[idx] = updated;
  }
  api("/api/overview").then((ov) => {
    state.overview = ov;
    renderChromeAndProfile();
    renderWall();
  }).catch(() => {});
}

function setComposerStreaming(active) {
  const btn = document.getElementById("btnSendChat");
  const ico = document.getElementById("iconSendChat");
  if (!btn || !ico) return;
  btn.classList.toggle("is-streaming", active);
  btn.title = active ? "停止生成" : "发送 (Enter)";
  ico.innerHTML = active
    ? '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none"/>'
    : '<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>';
}

function updateLiveStepsDom(steps) {
  const box = document.getElementById("liveStreamSteps");
  if (!box) return;
  if (!steps || steps.length === 0) {
    box.style.display = "none";
    return;
  }
  box.style.display = "flex";
  box.innerHTML = steps
    .slice(-8)
    .map((s) => `<div class="stream-step-line${s.state === "ACTIVE" ? " active" : ""}"><span class="stream-step-dot"></span><span>${esc(s.label)}${s.detail ? ` · ${esc(s.detail)}` : ""}</span></div>`)
    .join("");
}

async function sendChatMessage(overrideText = null) {
  if (state.chatSending) {
    if (state.streamAbort) {
      state.streamAbort.abort();
      showToast("已停止本次输出");
    }
    return;
  }
  if (!state.activeItemId) return;
  const input = document.getElementById("chatInput");
  const text = (overrideText !== null ? overrideText : input.value).trim();
  if (!text) return;

  const it = state.items.find((x) => x.aweme_id === state.activeItemId);
  if (!it) return;

  const engine = document.getElementById("selectChatEngine").value || "";
  if (!engine || engine === "__CONFIGURE__") {
    showToast("请先配置至少一个云端或本地对话模型");
    openAiSettingsModal();
    return;
  }

  if (overrideText === null) input.value = "";
  state.drawerTab = "chat";
  renderDrawerTabs();

  state.chatSending = true;
  const controller = new AbortController();
  state.streamAbort = controller;
  setComposerStreaming(true);

  const nowStr = new Date().toISOString().slice(0, 16).replace("T", " ");
  const userDraft = { role: "user", content: text, engine, created_at: nowStr };
  const streamDraft = { role: "assistant", content: "", engine, created_at: nowStr, _streaming: true, steps: [] };
  state.messages.push(userDraft, streamDraft);
  renderDrawerBody(it);

  const bodyEl = document.getElementById("drawerBody");
  let finished = false;

  try {
    const resp = await fetch(`/api/items/${encodeURIComponent(it.aweme_id)}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, engine }),
      signal: controller.signal,
    });
    if (!resp.ok || !resp.body) {
      let msg = `请求失败 (${resp.status})`;
      try { const err = await resp.json(); msg = err.detail || msg; } catch {}
      throw new Error(msg);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    const handleEvent = (evt) => {
      if (!evt || typeof evt !== "object") return;
      if (evt.type === "user" && evt.message) {
        Object.assign(userDraft, evt.message);
      } else if (evt.type === "meta") {
        if (evt.engine) streamDraft.engine = evt.engine;
        if (evt.conversation_id) state.cliConvId = evt.conversation_id;
      } else if (evt.type === "step") {
        const key = `${evt.tool_name || ""}:${evt.detail || ""}`;
        const existing = streamDraft.steps.find((s) => s._k === key && s.state === "ACTIVE");
        if (existing) existing.state = evt.state || "DONE";
        else streamDraft.steps.push({ _k: key, label: evt.label || evt.tool_name || "步骤", detail: evt.detail || "", state: evt.state || "ACTIVE" });
        updateLiveStepsDom(streamDraft.steps);
        bodyEl.scrollTop = bodyEl.scrollHeight;
      } else if (evt.type === "delta" && evt.text) {
        const nearBottom = bodyEl.scrollHeight - bodyEl.scrollTop - bodyEl.clientHeight < 120;
        streamDraft.content += evt.text;
        const contentEl = document.getElementById("liveStreamContent");
        if (contentEl) contentEl.innerHTML = `${renderChatMd(streamDraft.content)}<span class="stream-cursor"></span>`;
        if (nearBottom) bodyEl.scrollTop = bodyEl.scrollHeight;
      } else if (evt.type === "done" && evt.assistant) {
        finished = true;
        state.messages = state.messages.filter((m) => !m._streaming);
        state.messages.push(evt.assistant);
        if (evt.conversation_id) state.cliConvId = evt.conversation_id;
        if (evt.absorption_stage) it.absorption_stage = evt.absorption_stage;
        it.msg_count = state.messages.length;
        document.getElementById("chatCountBadge").textContent = String(state.messages.length);
        renderDrawerBody(it);
        renderWall();
      } else if (evt.type === "error") {
        throw new Error(evt.detail || "流式输出失败");
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() || "";
      for (const frame of frames) {
        for (const line of frame.split("\n")) {
          if (!line.startsWith("data:")) continue;
          const payloadStr = line.slice(5).trim();
          if (!payloadStr) continue;
          try { handleEvent(JSON.parse(payloadStr)); } catch {}
        }
      }
    }
    if (!finished && streamDraft.content) {
      state.messages = state.messages.filter((m) => !m._streaming);
      state.messages.push({ role: "assistant", content: streamDraft.content, engine: streamDraft.engine, created_at: nowStr });
      renderDrawerBody(it);
    }
  } catch (e) {
    state.messages = state.messages.filter((m) => !m._streaming);
    if (e.name === "AbortError") {
      if (streamDraft.content) {
        state.messages.push({ role: "assistant", content: `${streamDraft.content}\n\n（已手动停止）`, engine: streamDraft.engine, created_at: nowStr });
      }
    } else {
      state.messages.push({ role: "assistant", content: `回复失败：${e.message}`, engine: "错误", created_at: nowStr });
    }
    renderDrawerBody(it);
  } finally {
    state.chatSending = false;
    state.streamAbort = null;
    setComposerStreaming(false);
  }
}

/* ============================================================================
   Unified Cloud & Local AI Provider Hub Settings Modal (v6.1: 1. Providers -> 2. Routing -> 3. Persona)
   ============================================================================ */

function isProviderReady(p) {
  return Boolean(p && p.enabled && Array.isArray(p.cached_models) && p.cached_models.length > 0);
}

function validateRoute(ds, routeObj) {
  const pid = (routeObj?.provider_id || "").trim();
  const model = (routeObj?.model || "").trim();
  if (!pid) return { state: "empty", provider: null, model: "", message: "" };
  if (pid === "cli:local") {
    if (!ds.cli_agent_available) {
      return { state: "invalid", provider: null, model, message: "当前环境未配置本机 CLI Agent，请改选其他服务商" };
    }
    const cliName = ds.cli_agent_name || "本机 CLI Agent";
    return {
      state: "valid",
      provider: { id: "cli:local", name: cliName, kind: "cli" },
      model: model || `${cliName}（默认）`,
      rawModel: model,
      message: "",
    };
  }
  const prov = (ds.providers || []).find((p) => p.id === pid);
  if (!prov) return { state: "invalid", provider: null, model, message: "原指定服务商已删除，请重新选择" };
  if (!prov.enabled) return { state: "invalid", provider: prov, model, message: `服务商「${prov.name}」已停用，请先启用或改选其他服务商` };
  const models = prov.cached_models || [];
  if (models.length === 0) {
    return { state: "invalid", provider: prov, model, message: `服务商「${prov.name}」尚未拉取可用模型，请先返回「1. 服务商接入」连接并拉取` };
  }
  if (!model || !models.includes(model)) {
    return { state: "invalid", provider: prov, model, message: `请在「${prov.name}」的已拉取列表中选择一个有效模型` };
  }
  return { state: "valid", provider: prov, model, message: "" };
}

function clearSettingsSaveError() {
  const el = document.getElementById("settingsSaveError");
  if (el) { el.style.display = "none"; el.textContent = ""; }
}

function showSettingsSaveError(msg) {
  const el = document.getElementById("settingsSaveError");
  if (!el) return;
  el.textContent = msg;
  el.style.display = "block";
}

function switchSettingsTab(target) {
  const ds = state.draftSettings;
  const tabName = ["providers", "routing", "persona"].includes(target) ? target : "providers";
  if (ds) ds.activeTab = tabName;
  document.querySelectorAll(".stab").forEach((t) => {
    const on = t.dataset.stab === tabName;
    t.classList.toggle("active", on);
    t.setAttribute("aria-selected", on ? "true" : "false");
  });
  document.getElementById("settingsPaneProviders").style.display = tabName === "providers" ? "flex" : "none";
  document.getElementById("settingsPaneRouting").style.display = tabName === "routing" ? "flex" : "none";
  document.getElementById("settingsPanePersona").style.display = tabName === "persona" ? "flex" : "none";
  clearSettingsSaveError();
}

async function openAiSettingsModal(initialTab = "providers") {
  closeAllPopovers();
  const modal = document.getElementById("aiSettingsModal");
  modal.classList.add("open");
  try {
    const cfg = await api("/api/settings/ai");
    const providers = (cfg.providers || []).map((p) => {
      const count = (p.cached_models || []).length;
      return {
        ...p,
        _apiKeyInput: "",
        _probeState: count > 0 ? "ok" : "idle",
        _statusText: count > 0 ? `已连接，当前缓存 ${count} 个可用模型` : "",
        _manualOpen: false,
        _modelSearch: "",
      };
    });
    const firstReady = providers.find((p) => isProviderReady(p)) || providers[0];
    state.draftSettings = {
      providers,
      presets: cfg.presets || [],
      selectedProviderId: firstReady ? firstReady.id : "",
      activeTab: initialTab || "providers",
      analysis_route: { ...(cfg.analysis_route || { provider_id: "", model: "" }) },
      chat_route: { ...(cfg.chat_route || { provider_id: "", model: "" }) },
      decision_triage: {
        enabled: Boolean(cfg.decision_triage?.enabled),
        skip_low_value_deep: cfg.decision_triage?.skip_low_value_deep !== false,
        use_video: Boolean(cfg.decision_triage?.use_video),
        api_key_set: Boolean(cfg.decision_triage?.api_key_set),
        api_key_masked: cfg.decision_triage?.api_key_masked || "",
        effective_ready: Boolean(cfg.decision_triage?.effective_ready),
        effective_source: cfg.decision_triage?.effective_source || "none",
        effective_source_label: cfg.decision_triage?.effective_source_label || "",
        effective_key_masked: cfg.decision_triage?.effective_key_masked || "",
        _apiKeyInput: "",
        _clearKey: false,
        _probeMsg: "",
        _probeState: "idle",
      },
      assistant_name: cfg.assistant_name || "AI 助手",
      user_profile: cfg.user_profile || "",
      cli_agent_available: Boolean(cfg.cli_agent_available),
      cli_agent_name: cfg.cli_agent_name || "本机 CLI Agent",
      enable_cli_agent: Boolean(cfg.enable_cli_agent),
      cli_agent_model: cfg.cli_agent_model || "",
    };
    renderAiSettingsModal();
    switchSettingsTab(initialTab || "providers");
  } catch (e) {
    showToast(e.message);
  }
}

function renderAiSettingsModal() {
  const ds = state.draftSettings;
  if (!ds) return;

  // Ensure selectedProviderId points to a valid provider
  if (!ds.providers.some((p) => p.id === ds.selectedProviderId)) {
    ds.selectedProviderId = ds.providers[0]?.id || "";
  }

  renderPresetSelect();
  renderProviderSidebar();
  renderProviderDetail();
  renderRoutingPane();
  renderSettingsHeaderAndFooter();

  // Step 3: Persona & optional CLI tab
  document.getElementById("inputAssistantName").value = ds.assistant_name || "AI 助手";
  document.getElementById("inputUserProfile").value = ds.user_profile || "";
  const cliSec = document.getElementById("cliAgentSection");
  if (ds.cli_agent_available) {
    const cliName = ds.cli_agent_name || "本机 CLI Agent";
    cliSec.style.display = "";
    const titleEl = document.getElementById("cliAgentSectionTitle");
    if (titleEl) titleEl.textContent = `${cliName} 集成（可选高级能力）`;
    const lblEl = document.getElementById("cliAgentEnableLabel");
    if (lblEl) lblEl.textContent = `在对话模型下拉框中启用「${cliName}」（也可在「2. 任务分工」直接设为默认分析或对话模型）`;
    document.getElementById("chkEnableCliAgent").checked = Boolean(ds.enable_cli_agent);
    if (!state.cliModelsCache) {
      api("/api/settings/cli/models")
        .then((res) => {
          state.cliModelsCache = res.models || [];
          populateCliModelSelect(ds.cli_agent_model);
          renderRoutingPane();
          renderSettingsHeaderAndFooter();
        })
        .catch(() => populateCliModelSelect(ds.cli_agent_model));
    } else {
      populateCliModelSelect(ds.cli_agent_model);
    }
  } else {
    cliSec.style.display = "none";
  }
}

function renderPresetSelect() {
  const ds = state.draftSettings;
  const presetSel = document.getElementById("selectAddPreset");
  if (!ds || !presetSel) return;
  const prev = presetSel.value;
  const localPresets = (ds.presets || []).filter((p) => p.kind === "local");
  const cloudPresets = (ds.presets || []).filter((p) => p.kind !== "local");
  const optHtml = (list) =>
    list
      .map((p) => {
        const cleanName = String(p.name || "").replace(/（本地）$/, "");
        return `<option value="${esc(p.preset_id)}">${esc(cleanName)}</option>`;
      })
      .join("");
  presetSel.innerHTML =
    `<optgroup label="本地模型服务">${optHtml(localPresets)}</optgroup>` +
    `<optgroup label="云端 API 服务">${optHtml(cloudPresets)}</optgroup>`;
  if (prev && (ds.presets || []).some((p) => p.preset_id === prev)) {
    presetSel.value = prev;
  }
}

function renderSettingsHeaderAndFooter() {
  const ds = state.draftSettings;
  if (!ds) return;
  const readyCount = ds.providers.filter((p) => isProviderReady(p)).length;
  const badgeEl = document.getElementById("tabProvidersBadge");
  if (badgeEl) badgeEl.textContent = `${readyCount}/${ds.providers.length}`;

  const aVal = validateRoute(ds, ds.analysis_route);
  const cVal = validateRoute(ds, ds.chat_route);
  const dotEl = document.getElementById("tabRoutingDot");
  if (dotEl) {
    dotEl.className = "stab-dot";
    if (aVal.state === "invalid" || cVal.state === "invalid") dotEl.classList.add("err");
    else if (aVal.state === "valid" || cVal.state === "valid") dotEl.classList.add("ok");
  }

  const sumEl = document.getElementById("settingsFootSummary");
  if (sumEl) {
    const aText = aVal.state === "valid" ? aVal.model : "规则兜底";
    const cText = cVal.state === "valid" ? cVal.model : "未指定";
    const summaryText = `就绪 ${readyCount} 个服务商 · 分析模型：${aText} · 对话模型：${cText}`;
    sumEl.textContent = summaryText;
    sumEl.title = summaryText;
  }
}

const CHECK_ICON_SM = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>';

function pickDefaultChatModel(models) {
  if (!Array.isArray(models) || models.length === 0) return "";
  const nonChatRe = /(embed|rerank|bge-|tts|whisper|asr|stt|moderation|dall-e|flux|sdxl|向量|重排)/i;
  return models.find((m) => !nonChatRe.test(String(m))) || models[0];
}

function renderProviderSidebar() {
  const ds = state.draftSettings;
  const navEl = document.getElementById("providerNavList");
  if (!ds || !navEl) return;

  const localList = ds.providers.filter((p) => p.kind === "local");
  const cloudList = ds.providers.filter((p) => p.kind !== "local");

  const renderGroup = (title, items) => {
    if (!items.length) return "";
    const rows = items
      .map((p) => {
        const active = p.id === ds.selectedProviderId ? " active" : "";
        const disCls = p.enabled ? "" : " is-disabled";
        const count = (p.cached_models || []).length;
        let dotCls = "";
        let metaCls = "";
        let metaText = "未连";
        if (!p.enabled) {
          dotCls = "off";
          metaText = "已停";
        } else if (p._probeState === "err") {
          dotCls = "err";
          metaCls = "err";
          metaText = "失败";
        } else if (count > 0) {
          dotCls = "ok";
          metaCls = "ok";
          metaText = `${count} 模型`;
        }
        return `<button type="button" class="prov-nav-item${active}${disCls}" data-select-provider="${esc(p.id)}" title="${esc(p.name)}">
          <span class="prov-nav-left">
            <span class="prov-dot ${dotCls}" aria-hidden="true"></span>
            <span class="prov-nav-name">${esc(p.name || "未命名服务商")}</span>
          </span>
          <span class="prov-nav-meta tabular-nums ${metaCls}">${esc(metaText)}</span>
        </button>`;
      })
      .join("");
    return `<div class="prov-group-label">${esc(title)}</div>${rows}`;
  };

  navEl.innerHTML =
    renderGroup("本地模型", localList) +
    renderGroup("云端服务", cloudList);

  navEl.querySelectorAll("[data-select-provider]").forEach((btn) => {
    btn.addEventListener("click", () => {
      ds.selectedProviderId = btn.dataset.selectProvider;
      clearSettingsSaveError();
      renderProviderSidebar();
      renderProviderDetail();
    });
  });
}

function renderProviderModelList(prov) {
  const ds = state.draftSettings;
  const listEl = document.getElementById("provModelsList");
  const countEl = document.getElementById("provModelsCount");
  if (!ds || !prov || !listEl) return;

  const models = prov.cached_models || [];
  const searchTerm = (prov._modelSearch || "").trim().toLowerCase();
  const filteredModels = searchTerm
    ? models.filter((m) => m.toLowerCase().includes(searchTerm))
    : models;

  if (countEl) {
    countEl.textContent = searchTerm
      ? `可用模型列表（匹配 ${filteredModels.length} / ${models.length}）`
      : `可用模型列表（${models.length}）`;
  }

  if (filteredModels.length === 0) {
    listEl.innerHTML = '<div class="role-hint" style="padding:12px 6px;">没有匹配的模型</div>';
    return;
  }

  const prevScrollTop = listEl.scrollTop;
  listEl.innerHTML = filteredModels
    .map((m) => {
      const isA = ds.analysis_route.provider_id === prov.id && ds.analysis_route.model === m;
      const isC = ds.chat_route.provider_id === prov.id && ds.chat_route.model === m;
      return `<div class="prov-model-row${isA || isC ? " is-assigned" : ""}">
        <span class="prov-model-id mono" title="${esc(m)}">${esc(m)}</span>
        <span class="prov-model-actions">
          <button type="button" class="model-assign-btn${isA ? " active" : ""}" data-assign-role="analysis" data-model="${esc(m)}" title="${isA ? "当前默认用于批量分析与总结" : "设为批量分析与总结的默认模型"}">${isA ? `${CHECK_ICON_SM}默认分析` : "设为分析模型"}</button>
          <button type="button" class="model-assign-btn${isC ? " active" : ""}" data-assign-role="chat" data-model="${esc(m)}" title="${isC ? "当前默认用于详情页对话追问" : "设为详情页对话追问的默认模型"}">${isC ? `${CHECK_ICON_SM}默认对话` : "设为对话模型"}</button>
        </span>
      </div>`;
    })
    .join("");
  listEl.scrollTop = prevScrollTop;

  listEl.querySelectorAll("[data-assign-role]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!prov.enabled) {
        prov.enabled = true;
      }
      const role = btn.dataset.assignRole;
      const model = btn.dataset.model;
      if (role === "analysis") {
        ds.analysis_route = { provider_id: prov.id, model };
        showToast(`已将「${model}」设为默认分析模型`);
      } else {
        ds.chat_route = { provider_id: prov.id, model };
        showToast(`已将「${model}」设为默认对话模型`);
      }
      renderProviderSidebar();
      renderProviderModelList(prov);
      renderRoutingPane();
      renderSettingsHeaderAndFooter();
    });
  });
}

function renderProviderDetail() {
  const ds = state.draftSettings;
  const pane = document.getElementById("providerDetailPane");
  if (!ds || !pane) return;

  const prov = ds.providers.find((p) => p.id === ds.selectedProviderId);
  if (!prov) {
    pane.innerHTML = '<div class="chat-empty">请先在左侧添加一个云端或本地服务商。</div>';
    return;
  }

  const isLocal = prov.kind === "local";
  const models = prov.cached_models || [];
  const keyPlaceholder = prov.api_key_set
    ? `已保存 ${prov.api_key_masked}（留空保持不变）`
    : (isLocal ? "本地服务如未启用鉴权可留空" : "填写服务商 API Key");

  let fbCls = "";
  let fbText = prov._statusText || "";
  if (prov._probeState === "err") {
    fbCls = "err";
  } else if (models.length > 0) {
    fbCls = "ok";
    if (!fbText) fbText = `已连接，共获取 ${models.length} 个可用模型。点击模型右侧按钮可快速设为默认分析或默认对话模型。`;
  } else if (!fbText) {
    fbText = "尚未拉取模型。填写接口地址后点击「连接并拉取模型」，成功后再分配到具体任务。";
  }

  pane.innerHTML = `
    <div class="prov-detail-head">
      <input id="detailProvName" class="prov-name-input" value="${esc(prov.name)}" aria-label="服务商名称" placeholder="服务商显示名称" />
      <div class="prov-head-actions">
        <div class="kind-switch" role="group" aria-label="服务类型">
          <button type="button" class="kind-switch-btn${isLocal ? " active" : ""}" data-set-kind="local">本地</button>
          <button type="button" class="kind-switch-btn${!isLocal ? " active" : ""}" data-set-kind="cloud">云端</button>
        </div>
        ${ds.providers.length > 1 ? '<button type="button" id="btnRemoveSelectedProvider" class="btn btn-ghost">删除</button>' : ""}
      </div>
    </div>

    <div class="prov-fields">
      <div class="field-row">
        <label class="field-sub-label" for="detailProvUrl">接口地址（Base URL）</label>
        <input id="detailProvUrl" class="field-input mono" value="${esc(prov.base_url)}" placeholder="${isLocal ? "例如 http://127.0.0.1:11434/v1" : "例如 https://api.openai.com/v1"}" />
      </div>
      <div class="field-row">
        <label class="field-sub-label" for="detailProvKey">API Key <span class="field-sub-opt">${isLocal ? "（可选）" : "（必填）"}</span></label>
        <input id="detailProvKey" class="field-input mono" type="password" value="${esc(prov._apiKeyInput || "")}" placeholder="${esc(keyPlaceholder)}" autocomplete="off" />
      </div>
      <div class="prov-toggles">
        <label class="check-item"><input type="checkbox" id="chkProvEnabled"${prov.enabled ? " checked" : ""} /> 启用此服务商</label>
        <label class="check-item"><input type="checkbox" id="chkProvVision"${prov.supports_vision ? " checked" : ""} /> 支持视觉识图</label>
      </div>
    </div>

    <div class="prov-probe-bar">
      <div class="prov-probe-actions">
        <button type="button" id="btnFetchSelectedModels" class="btn btn-primary">连接并拉取模型</button>
        <button type="button" id="btnToggleManualModel" class="btn btn-ghost">${prov._manualOpen ? "收起手动添加" : "+ 手动添加模型 ID"}</button>
      </div>
      <span class="prov-nav-meta tabular-nums">${models.length > 0 ? `已就绪 ${models.length} 个模型` : "未就绪"}</span>
    </div>

    <div id="provFeedback" class="prov-feedback ${fbCls}">${esc(fbText)}</div>

    ${prov._manualOpen ? `<div class="prov-manual-row">
      <input id="inputManualModelId" class="field-input mono" placeholder="中转站禁用 /models 时，可手填精确模型 ID" />
      <button type="button" id="btnConfirmManualModel" class="btn btn-secondary">添加</button>
    </div>` : ""}

    <div class="prov-models-section">
      <div class="prov-models-head">
        <span id="provModelsCount" class="field-sub-label">可用模型列表（${models.length}）</span>
        ${models.length > 6 ? `<input id="inputModelSearch" class="prov-model-search" value="${esc(prov._modelSearch || "")}" placeholder="搜索模型名称..." />` : ""}
      </div>
      ${models.length > 0
        ? '<div id="provModelsList" class="prov-models-list scroll-always"></div>'
        : '<div class="role-hint">暂无可用模型，请先点击上方「连接并拉取模型」校验接口。</div>'}
    </div>
  `;

  if (models.length > 0) {
    renderProviderModelList(prov);
  }

  // Bind detail inputs
  const nameInp = document.getElementById("detailProvName");
  nameInp.addEventListener("input", () => {
    prov.name = nameInp.value;
    renderProviderSidebar();
    renderRoutingPane();
    renderSettingsHeaderAndFooter();
  });

  const urlInp = document.getElementById("detailProvUrl");
  urlInp.addEventListener("input", () => {
    prov.base_url = urlInp.value;
    urlInp.classList.remove("is-invalid");
  });

  const keyInp = document.getElementById("detailProvKey");
  keyInp.addEventListener("input", () => {
    prov._apiKeyInput = keyInp.value;
    keyInp.classList.remove("is-invalid");
  });

  document.getElementById("chkProvEnabled").addEventListener("change", (e) => {
    prov.enabled = e.target.checked;
    renderProviderSidebar();
    renderRoutingPane();
    renderSettingsHeaderAndFooter();
  });

  document.getElementById("chkProvVision").addEventListener("change", (e) => {
    prov.supports_vision = e.target.checked;
    renderRoutingPane();
  });

  pane.querySelectorAll("[data-set-kind]").forEach((btn) => {
    btn.addEventListener("click", () => {
      prov.kind = btn.dataset.setKind;
      renderProviderSidebar();
      renderProviderDetail();
      renderRoutingPane();
    });
  });

  document.getElementById("btnRemoveSelectedProvider")?.addEventListener("click", () => {
    const idx = ds.providers.findIndex((p) => p.id === prov.id);
    if (idx >= 0) ds.providers.splice(idx, 1);
    if (ds.analysis_route.provider_id === prov.id) ds.analysis_route = { provider_id: "", model: "" };
    if (ds.chat_route.provider_id === prov.id) ds.chat_route = { provider_id: "", model: "" };
    ds.selectedProviderId = ds.providers[0]?.id || "";
    renderProviderSidebar();
    renderProviderDetail();
    renderRoutingPane();
    renderSettingsHeaderAndFooter();
  });

  document.getElementById("btnToggleManualModel").addEventListener("click", () => {
    prov._manualOpen = !prov._manualOpen;
    renderProviderDetail();
    if (prov._manualOpen) document.getElementById("inputManualModelId")?.focus();
  });

  document.getElementById("btnConfirmManualModel")?.addEventListener("click", () => {
    const inp = document.getElementById("inputManualModelId");
    const mid = (inp?.value || "").trim();
    if (!mid) {
      inp?.classList.add("is-invalid");
      return;
    }
    if (!prov.cached_models.includes(mid)) prov.cached_models.unshift(mid);
    prov._probeState = "ok";
    prov._statusText = `已手动加入模型「${mid}」，当前共 ${prov.cached_models.length} 个模型`;
    prov._manualOpen = false;
    renderProviderSidebar();
    renderProviderDetail();
    renderRoutingPane();
    renderSettingsHeaderAndFooter();
  });

  document.getElementById("inputModelSearch")?.addEventListener("input", (e) => {
    prov._modelSearch = e.target.value;
    renderProviderModelList(prov);
  });

  // Fetch /models from target provider with strict feedback
  document.getElementById("btnFetchSelectedModels").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    clearSettingsSaveError();
    if (!prov.base_url.trim()) {
      urlInp.classList.add("is-invalid");
      prov._probeState = "err";
      prov._statusText = "请先填写接口地址（Base URL）再拉取模型";
      renderProviderSidebar();
      renderProviderDetail();
      return;
    }
    if (!isLocal && !prov.api_key_set && !(prov._apiKeyInput || "").trim()) {
      keyInp.classList.add("is-invalid");
      prov._probeState = "err";
      prov._statusText = "云端服务商请先填写 API Key 再连接拉取模型";
      renderProviderSidebar();
      renderProviderDetail();
      return;
    }
    btn.disabled = true;
    btn.textContent = "连接中...";
    const fb = document.getElementById("provFeedback");
    if (fb) {
      fb.className = "prov-feedback";
      fb.textContent = "正在连接服务商并拉取 /models 列表...";
    }
    try {
      const res = await api("/api/settings/providers/models", {
        method: "POST",
        body: JSON.stringify({
          base_url: prov.base_url.trim(),
          api_key: (prov._apiKeyInput || "").trim() || "__KEEP__",
          provider_id: prov.id,
        }),
      });
      if (res.ok === false) {
        throw new Error(res.error || "连接失败，请检查地址与密钥");
      }
      const fetched = res.models || [];
      prov.cached_models = fetched;
      if (fetched.length > 0) {
        prov._probeState = "ok";
        prov._statusText = `连接成功，拉取到 ${fetched.length} 个模型。点模型右侧按钮可快速设为默认分析或默认对话模型，或切到「2. 任务分工」配置。`;
        const preferred = pickDefaultChatModel(fetched);
        if (!ds.analysis_route.provider_id && prov.enabled && preferred) {
          ds.analysis_route = { provider_id: prov.id, model: preferred };
        }
        if (!ds.chat_route.provider_id && prov.enabled && preferred) {
          ds.chat_route = { provider_id: prov.id, model: preferred };
        }
      } else {
        prov._probeState = "err";
        prov._statusText = "接口连通但未返回任何模型，如为自定义中转请点「+ 手动添加模型 ID」。";
      }
    } catch (err) {
      prov._probeState = "err";
      prov._statusText = err.message || "连接失败，请检查地址与密钥";
    } finally {
      renderProviderSidebar();
      renderProviderDetail();
      renderRoutingPane();
      renderSettingsHeaderAndFooter();
    }
  });
}

function populateCliModelSelect(selectedId) {
  const sel = document.getElementById("selectCliAgentModel");
  const list = state.cliModelsCache || [];
  sel.innerHTML = ['<option value="">跟随本机 CLI 默认模型</option>']
    .concat(list.map((m) => `<option value="${esc(m.id)}">${esc(m.label)} (${esc(m.id)})</option>`))
    .join("");
  sel.value = selectedId || "";
}

function renderRoutingPane() {
  const ds = state.draftSettings;
  if (!ds) return;

  const readyProviders = ds.providers.filter((p) => isProviderReady(p));
  const hasAnyReady = readyProviders.length > 0 || ds.cli_agent_available;
  const banner = document.getElementById("routingGuardBanner");
  if (banner) {
    if (!hasAnyReady) {
      banner.style.display = "flex";
      banner.innerHTML = `
        <span>当前还没有拉取到模型的可用服务商，下方任务分工已锁定。请先在「1. 服务商接入」完成连接并拉取模型。</span>
        <button type="button" id="btnGoToProviders" class="btn btn-secondary">去配置服务商</button>
      `;
      document.getElementById("btnGoToProviders")?.addEventListener("click", () => switchSettingsTab("providers"));
    } else {
      banner.style.display = "none";
      banner.innerHTML = "";
    }
  }

  const buildProviderOptions = (emptyLabel) => {
    const locals = ds.providers.filter((p) => p.kind === "local");
    const clouds = ds.providers.filter((p) => p.kind !== "local");
    const cliModels = state.cliModelsCache || [];
    const optHtml = (list) =>
      list
        .map((p) => {
          const count = (p.cached_models || []).length;
          if (!p.enabled) {
            return `<option value="${esc(p.id)}" disabled>${esc(p.name)}（已停用）</option>`;
          }
          if (count === 0) {
            return `<option value="${esc(p.id)}" disabled>${esc(p.name)}（未拉取模型，请先连接）</option>`;
          }
          return `<option value="${esc(p.id)}">${esc(p.name)}（${count} 个模型）</option>`;
        })
        .join("");
    let html = `<option value="">${esc(emptyLabel)}</option>`;
    if (locals.length) html += `<optgroup label="本地模型">${optHtml(locals)}</optgroup>`;
    if (clouds.length) html += `<optgroup label="云端服务">${optHtml(clouds)}</optgroup>`;
    if (ds.cli_agent_available) {
      const cliName = ds.cli_agent_name || "本机 CLI Agent";
      const cliMeta = cliModels.length > 0 ? `${cliModels.length} 个模型` : "本机 CLI";
      html += `<optgroup label="本机 CLI Agent"><option value="cli:local">${esc(cliName)}（${esc(cliMeta)}）</option></optgroup>`;
    }
    return html;
  };

  const renderRole = (provSelId, modelSelId, hintId, routeObj, emptyProvLabel, emptyModelLabel, fallbackHint, roleKind) => {
    const provSel = document.getElementById(provSelId);
    const modelSel = document.getElementById(modelSelId);
    const hintEl = document.getElementById(hintId);
    if (!provSel || !modelSel || !hintEl) return;

    provSel.innerHTML = buildProviderOptions(emptyProvLabel);
    provSel.disabled = !hasAnyReady && !routeObj.provider_id;
    provSel.value = routeObj.provider_id || "";

    const v = validateRoute(ds, routeObj);
    provSel.classList.toggle("is-invalid", v.state === "invalid");
    modelSel.classList.toggle("is-invalid", v.state === "invalid");

    if (!routeObj.provider_id) {
      modelSel.disabled = true;
      modelSel.innerHTML = `<option value="">${esc(emptyModelLabel)}</option>`;
      hintEl.className = "role-hint";
      hintEl.textContent = fallbackHint;
      return;
    }

    if (routeObj.provider_id === "cli:local") {
      if (!ds.cli_agent_available) {
        modelSel.disabled = true;
        modelSel.innerHTML = '<option value="">当前环境未配置本机 CLI Agent</option>';
        hintEl.className = "role-hint err";
        hintEl.textContent = v.message;
        return;
      }
      const cliName = ds.cli_agent_name || "本机 CLI Agent";
      const cliModels = state.cliModelsCache || [];
      const optList = ['<option value="">跟随 CLI 默认模型</option>'].concat(
        cliModels.map((m) => `<option value="${esc(m.id)}">${esc(m.label)} (${esc(m.id)})</option>`)
      );
      if (routeObj.model && !cliModels.some((m) => m.id === routeObj.model)) {
        optList.push(`<option value="${esc(routeObj.model)}">${esc(routeObj.model)}</option>`);
      }
      modelSel.disabled = false;
      modelSel.innerHTML = optList.join("");
      modelSel.value = routeObj.model || "";
      hintEl.className = "role-hint ok";
      const capTxt = roleKind === "chat" ? "支持单视频绑定续聊与工具调用" : "使用本机 CLI 执行批量结构化分析";
      hintEl.textContent = `当前生效：本机 CLI · ${cliName} / ${routeObj.model || "默认模型"} · ${capTxt}`;
      return;
    }

    const curProv = ds.providers.find((p) => p.id === routeObj.provider_id);
    const models = curProv?.cached_models || [];
    if (!curProv || !curProv.enabled || models.length === 0) {
      modelSel.disabled = true;
      modelSel.innerHTML = '<option value="">该服务商未就绪，无法选择模型</option>';
      hintEl.className = "role-hint err";
      hintEl.textContent = v.message;
      return;
    }

    modelSel.disabled = false;
    modelSel.innerHTML = models.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    if (routeObj.model && models.includes(routeObj.model)) {
      modelSel.value = routeObj.model;
    } else {
      const picked = pickDefaultChatModel(models);
      routeObj.model = picked;
      modelSel.value = picked;
    }

    const kindTxt = curProv.kind === "local" ? "本地" : "云端";
    const visTxt = curProv.supports_vision ? " · 支持封面识图" : "";
    hintEl.className = "role-hint ok";
    hintEl.textContent = `当前生效：${kindTxt} · ${curProv.name} / ${routeObj.model}${visTxt}`;
  };

  renderRole(
    "routeAnalysisProvider",
    "routeAnalysisModel",
    "routeAnalysisHint",
    ds.analysis_route,
    "暂不指定（使用离线规则兜底）",
    "无需选择（离线规则兜底）",
    "当前状态：未指定大模型，同步时将使用本地关键词规则分类。",
    "analysis"
  );

  renderRole(
    "routeChatProvider",
    "routeChatModel",
    "routeChatHint",
    ds.chat_route,
    "暂不指定",
    !hasAnyReady ? "请先在「1. 服务商接入」拉取模型" : "请先选择左侧服务商",
    "当前状态：未指定默认对话模型；需配置后才可在视频抽屉发起追问。",
    "chat"
  );

  const syncBtn = document.getElementById("btnSyncChatWithAnalysis");
  if (syncBtn) {
    const aValid = validateRoute(ds, ds.analysis_route).state === "valid";
    syncBtn.disabled = !aValid;
  }

  renderDecisionTriageSection();
}

function renderDecisionTriageSection() {
  const ds = state.draftSettings;
  if (!ds || !ds.decision_triage) return;
  const dt = ds.decision_triage;

  const chkEnabled = document.getElementById("chkDecisionEnabled");
  const chkSkipLow = document.getElementById("chkDecisionSkipLow");
  const chkUseVideo = document.getElementById("chkDecisionUseVideo");
  const keyInput = document.getElementById("inputDecisionApiKey");
  const clearBtn = document.getElementById("btnClearDecisionKey");
  const badge = document.getElementById("decisionStatusBadge");
  const body = document.getElementById("decisionConfigBody");
  const hint = document.getElementById("decisionTriageHint");
  if (!chkEnabled || !keyInput || !badge || !hint) return;

  chkEnabled.checked = Boolean(dt.enabled);
  if (chkSkipLow) chkSkipLow.checked = Boolean(dt.skip_low_value_deep);
  if (chkUseVideo) chkUseVideo.checked = Boolean(dt.use_video);
  if (keyInput.value !== (dt._apiKeyInput || "")) {
    keyInput.value = dt._apiKeyInput || "";
  }

  const hasTypedKey = Boolean((dt._apiKeyInput || "").trim());
  const hasGeminiProvKey = (ds.providers || []).some(
    (p) => p.enabled && (p.base_url || "").toLowerCase().includes("generativelanguage.googleapis.com") && (p.api_key_set || (p._apiKeyInput || "").trim())
  );
  const hasOwnKey = dt.api_key_set && !dt._clearKey;
  const hasFallbackKey =
    hasGeminiProvKey || (dt.effective_ready && dt.effective_source && dt.effective_source !== "settings");
  const keyReady = hasTypedKey || hasOwnKey || hasFallbackKey;

  if (hasOwnKey && dt.api_key_masked) {
    keyInput.placeholder = `已保存专用密钥 ${dt.api_key_masked}（留空保持不变，输入新密钥可覆盖）`;
  } else if (dt.effective_ready && dt.effective_source_label) {
    keyInput.placeholder = `选填：${dt.effective_source_label}（${dt.effective_key_masked || "已就绪"}）`;
  } else {
    keyInput.placeholder = "选填 Google AI Studio API Key（留空自动复用 Gemini 服务商或环境变量）";
  }

  if (clearBtn) {
    clearBtn.style.display = hasOwnKey ? "" : "none";
  }
  if (body) {
    body.classList.toggle("is-muted", !dt.enabled);
  }

  badge.className = "decision-badge";
  if (!dt.enabled) {
    badge.textContent = keyReady ? "未启用 · 密钥就绪" : "未启用";
  } else if (keyReady) {
    badge.classList.add("ready");
    badge.textContent = "已启用 · 就绪";
  } else {
    badge.classList.add("warn");
    badge.textContent = "需填写 Key";
  }

  if (dt._probeMsg) {
    hint.className = dt._probeState === "ok" ? "role-hint ok" : dt._probeState === "err" ? "role-hint err" : "role-hint";
    hint.textContent = dt._probeMsg;
  } else if (!dt.enabled) {
    hint.className = "role-hint";
    hint.textContent = keyReady
      ? `当前未启用（${dt.effective_source_label || "检测到可用密钥"}）。勾选「启用」并保存后即可在增量同步与批量分析中生效。`
      : "当前未启用；没有 Google AI Studio Key 也完全不影响正常同步与模型分析。";
  } else if (keyReady) {
    hint.className = "role-hint ok";
    const srcText = hasTypedKey
      ? "将使用新填写的专用密钥"
      : hasOwnKey
        ? `已使用专用密钥（${dt.api_key_masked}）`
        : hasGeminiProvKey
          ? "自动复用 Google Gemini 服务商密钥"
          : dt.effective_source_label || "已就绪";
    hint.textContent = `当前生效：gemini-decision-1 极速前置分流 · ${srcText}（输出 0 token，仅按输入计费）。`;
  } else {
    hint.className = "role-hint err";
    hint.textContent = "已开启极速分流但未检测到可用 Key；未填 Key 时将自动静默降级为原有分析模型或离线规则，不会报错。";
  }
}

async function saveAiSettingsForm() {
  const ds = state.draftSettings;
  if (!ds) return;
  clearSettingsSaveError();

  // Validate enabled providers have name & base_url
  for (const p of ds.providers) {
    if (!p.enabled) continue;
    if (!(p.name || "").trim()) {
      ds.selectedProviderId = p.id;
      renderProviderSidebar();
      renderProviderDetail();
      switchSettingsTab("providers");
      showSettingsSaveError("存在未填写名称的已启用服务商，请补全名称或将其停用。");
      return;
    }
    if (!(p.base_url || "").trim()) {
      ds.selectedProviderId = p.id;
      renderProviderSidebar();
      renderProviderDetail();
      switchSettingsTab("providers");
      document.getElementById("detailProvUrl")?.classList.add("is-invalid");
      showSettingsSaveError(`服务商「${p.name}」未填写接口地址（Base URL），请补全或先停用。`);
      return;
    }
  }

  // Validate both task routes before saving
  const aCheck = validateRoute(ds, ds.analysis_route);
  if (aCheck.state === "invalid") {
    switchSettingsTab("routing");
    renderRoutingPane();
    showSettingsSaveError(`批量分析模型配置无效：${aCheck.message}`);
    return;
  }
  const cCheck = validateRoute(ds, ds.chat_route);
  if (cCheck.state === "invalid") {
    switchSettingsTab("routing");
    renderRoutingPane();
    showSettingsSaveError(`详情页对话模型配置无效：${cCheck.message}`);
    return;
  }

  ds.assistant_name = document.getElementById("inputAssistantName").value.trim() || "AI 助手";
  ds.user_profile = document.getElementById("inputUserProfile").value.trim();
  if (ds.cli_agent_available) {
    const cliUsed = ds.analysis_route.provider_id === "cli:local" || ds.chat_route.provider_id === "cli:local";
    ds.enable_cli_agent = cliUsed || document.getElementById("chkEnableCliAgent").checked;
    ds.cli_agent_model = document.getElementById("selectCliAgentModel").value;
  }

  const dt = ds.decision_triage || {};
  let dtApiKeyPayload = "__KEEP__";
  if ((dt._apiKeyInput || "").trim()) {
    dtApiKeyPayload = dt._apiKeyInput.trim();
  } else if (dt._clearKey) {
    dtApiKeyPayload = "__CLEAR__";
  }

  const payload = {
    providers: ds.providers.map((p) => ({
      id: p.id,
      name: p.name.trim(),
      kind: p.kind,
      base_url: p.base_url.trim(),
      api_key: (p._apiKeyInput || "").trim() ? p._apiKeyInput.trim() : "__KEEP__",
      supports_vision: Boolean(p.supports_vision),
      enabled: Boolean(p.enabled),
      cached_models: p.cached_models || [],
    })),
    analysis_route: ds.analysis_route,
    chat_route: ds.chat_route,
    decision_triage: {
      enabled: Boolean(dt.enabled),
      api_key: dtApiKeyPayload,
      skip_low_value_deep: dt.skip_low_value_deep !== false,
      use_video: Boolean(dt.use_video),
    },
    assistant_name: ds.assistant_name,
    user_profile: ds.user_profile,
    enable_cli_agent: ds.enable_cli_agent,
    cli_agent_model: ds.cli_agent_model,
  };

  try {
    const saved = await api("/api/settings/ai", { method: "POST", body: JSON.stringify(payload) });
    if (state.overview) {
      state.overview.ai_settings = saved;
      renderChromeAndProfile();
    }
    document.getElementById("aiSettingsModal").classList.remove("open");
    showToast("模型与任务分工已保存");
    loadNotifications();
  } catch (e) {
    showSettingsSaveError(e.message || "保存失败");
  }
}

/* ============================================================================
   Auth, Sync & Polling
   ============================================================================ */

async function triggerLogin(forceRelogin = false) {
  closeAllPopovers();
  try {
    await api("/api/sync/login", {
      method: "POST",
      body: JSON.stringify({ force_relogin: Boolean(forceRelogin) }),
    });
    showToast(forceRelogin ? "已打开浏览器，请扫码切换账号" : "已打开浏览器，请扫码登录抖音");
    startSyncPoll();
    await loadNotifications();
  } catch (e) {
    showToast(e.message);
    toggleNotificationPopover(true);
  }
}

async function triggerProfileRefresh() {
  closeAllPopovers();
  try {
    await api("/api/profile/refresh", { method: "POST" });
    showToast("正在检查登录态与资料，进度可在右上角铃铛查看");
    startSyncPoll();
    await loadNotifications();
  } catch (e) {
    showToast(e.message);
  }
}

async function triggerLogout() {
  closeAllPopovers();
  try {
    await api("/api/sync/logout", { method: "POST" });
    showToast("已退出本地抖音登录态");
    await Promise.all([loadAll(), loadNotifications()]);
  } catch (e) {
    showToast(e.message);
  }
}

async function loadAll() {
  const params = new URLSearchParams();
  if (state.filter.q) params.set("q", state.filter.q);
  if (state.filter.status) params.set("status", state.filter.status);

  if (state.filter.mode === "entertainment") {
    params.set("category", "生活与娱乐");
    params.set("exclude_entertainment", "false");
  } else {
    params.set("exclude_entertainment", "true");
    if (state.filter.mode === "verdict_try") params.set("verdict", "try");
    if (state.filter.mode === "source_collection") params.set("source", "collection");
    if (state.filter.mode === "source_like") params.set("source", "like");
    if (state.filter.mode === "category") params.set("category", state.filter.value);
    if (state.filter.mode === "collection") params.set("collection", state.filter.value);
  }

  const [ov, listResp] = await Promise.all([
    api("/api/overview"),
    api(`/api/items?${params.toString()}`),
  ]);
  state.overview = ov;
  state.items = listResp.items || [];
  renderChromeAndProfile();
  renderWall();

  if (ov.sync_state?.running && !state.pollTimer) {
    startSyncPoll();
  }
}

function startSyncPoll() {
  if (state.pollTimer) return;
  state.pollTimer = setInterval(async () => {
    try {
      const data = await api("/api/notifications?limit=40");
      state.notifications = data;
      const st = data.active_task || {};
      if (state.overview) state.overview.sync_state = st;
      renderNotificationBell();
      updateTopSyncButton(state.overview, st);
      if (document.getElementById("notifPopover").classList.contains("open")) {
        renderNotificationDrawer();
      }
      if (st.kind === "analyze") {
        updateTopRightAnalyzeButton(state.overview, st);
      }
      if (!st.running) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        if (st.message) showToast(st.message);
        await loadAll();
      }
    } catch {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }, 1200);
}

/* ============================================================================
   Event Wiring & Boot
   ============================================================================ */

function handleNavClick(e) {
  const btn = e.target.closest("[data-nav]");
  if (!btn) return;
  state.filter.mode = btn.dataset.nav;
  state.filter.value = btn.dataset.val || "";
  loadAll();
}

function bindEvents() {
  document.getElementById("brandHome").addEventListener("click", (e) => {
    e.preventDefault();
    state.filter = { mode: "useful_all", value: "", status: "", q: "" };
    document.getElementById("searchInput").value = "";
    document.getElementById("selectStatus").value = "";
    loadAll();
  });

  document.getElementById("btnTheme").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "dark" ? "light" : "dark");
  });

  // Topbar Bell & Account Menu
  document.getElementById("btnNotifBell").addEventListener("click", (e) => {
    e.stopPropagation();
    toggleNotificationPopover();
  });
  document.getElementById("notifPopover").addEventListener("click", (e) => e.stopPropagation());
  document.getElementById("accountMenu").addEventListener("click", (e) => e.stopPropagation());
  document.addEventListener("click", () => closeAllPopovers());

  document.getElementById("btnNotifReadAll").addEventListener("click", async () => {
    await api("/api/notifications/read", { method: "POST", body: JSON.stringify({}) });
    await loadNotifications();
  });
  document.getElementById("btnNotifClear").addEventListener("click", async () => {
    await api("/api/notifications", { method: "DELETE" });
    await loadNotifications();
    showToast("已清空通知记录");
  });

  document.getElementById("menuRefreshProfile").addEventListener("click", triggerProfileRefresh);
  document.getElementById("menuRelogin").addEventListener("click", () => triggerLogin(true));
  document.getElementById("menuLogout").addEventListener("click", triggerLogout);

  // Settings Triggers
  document.getElementById("btnTopAiSettings").addEventListener("click", () => openAiSettingsModal("providers"));
  document.getElementById("llmStatusBtn").addEventListener("click", () => openAiSettingsModal("providers"));
  document.getElementById("btnAiSettings").addEventListener("click", () => openAiSettingsModal("providers"));

  // Settings Modal Tabs & Add Provider
  document.querySelectorAll(".stab").forEach((tab) => {
    tab.addEventListener("click", () => switchSettingsTab(tab.dataset.stab));
  });

  document.getElementById("btnAddProvider").addEventListener("click", () => {
    const ds = state.draftSettings;
    if (!ds) return;
    const presetId = document.getElementById("selectAddPreset").value;
    const preset = (ds.presets || []).find((p) => p.preset_id === presetId) || {
      preset_id: "custom",
      name: "自定义服务商",
      kind: "cloud",
      base_url: "",
      supports_vision: true,
    };
    const repeatable = preset.preset_id === "custom" || preset.preset_id === "local-openai";
    if (!repeatable && preset.base_url) {
      const dup = ds.providers.find(
        (p) => (p.base_url || "").trim() === preset.base_url.trim() && (p.cached_models || []).length === 0
      );
      if (dup) {
        ds.selectedProviderId = dup.id;
        renderProviderSidebar();
        renderProviderDetail();
        showToast(`「${dup.name}」已在列表中，请直接填写并拉取模型`);
        return;
      }
    }
    const existing = new Set(ds.providers.map((p) => p.id));
    let newId = preset.preset_id;
    let n = 2;
    while (existing.has(newId)) { newId = `${preset.preset_id}-${n++}`; }
    const cleanName = String(preset.name || "自定义服务商").replace(/（本地）$/, "");
    const finalName = n > 2 ? `${cleanName} ${n - 1}` : cleanName;
    ds.providers.push({
      id: newId,
      name: finalName,
      kind: preset.kind || "cloud",
      base_url: preset.base_url || "",
      api_key_set: false,
      api_key_masked: "",
      _apiKeyInput: "",
      supports_vision: Boolean(preset.supports_vision ?? true),
      enabled: true,
      cached_models: [],
      _probeState: "idle",
      _statusText: "填写接口地址与密钥后，点击「连接并拉取模型」校验并获取可用模型。",
      _manualOpen: false,
      _modelSearch: "",
    });
    ds.selectedProviderId = newId;
    clearSettingsSaveError();
    renderProviderSidebar();
    renderProviderDetail();
    renderRoutingPane();
    renderSettingsHeaderAndFooter();
  });

  document.getElementById("routeAnalysisProvider").addEventListener("change", (e) => {
    const ds = state.draftSettings;
    if (!ds) return;
    clearSettingsSaveError();
    ds.analysis_route.provider_id = e.target.value;
    if (e.target.value === "cli:local") {
      ds.analysis_route.model = ds.cli_agent_model || "";
      ds.enable_cli_agent = true;
      const chk = document.getElementById("chkEnableCliAgent");
      if (chk) chk.checked = true;
    } else {
      const prov = ds.providers.find((p) => p.id === e.target.value);
      ds.analysis_route.model = pickDefaultChatModel(prov?.cached_models || []);
    }
    renderRoutingPane();
    renderProviderDetail();
    renderSettingsHeaderAndFooter();
  });
  document.getElementById("routeAnalysisModel").addEventListener("change", (e) => {
    const ds = state.draftSettings;
    if (!ds) return;
    clearSettingsSaveError();
    ds.analysis_route.model = e.target.value;
    renderRoutingPane();
    renderProviderDetail();
    renderSettingsHeaderAndFooter();
  });
  document.getElementById("routeChatProvider").addEventListener("change", (e) => {
    const ds = state.draftSettings;
    if (!ds) return;
    clearSettingsSaveError();
    ds.chat_route.provider_id = e.target.value;
    if (e.target.value === "cli:local") {
      ds.chat_route.model = ds.cli_agent_model || "";
      ds.enable_cli_agent = true;
      const chk = document.getElementById("chkEnableCliAgent");
      if (chk) chk.checked = true;
    } else {
      const prov = ds.providers.find((p) => p.id === e.target.value);
      ds.chat_route.model = pickDefaultChatModel(prov?.cached_models || []);
    }
    renderRoutingPane();
    renderProviderDetail();
    renderSettingsHeaderAndFooter();
  });
  document.getElementById("routeChatModel").addEventListener("change", (e) => {
    const ds = state.draftSettings;
    if (!ds) return;
    clearSettingsSaveError();
    ds.chat_route.model = e.target.value;
    renderRoutingPane();
    renderProviderDetail();
    renderSettingsHeaderAndFooter();
  });
  document.getElementById("btnSyncChatWithAnalysis").addEventListener("click", () => {
    const ds = state.draftSettings;
    if (!ds) return;
    if (validateRoute(ds, ds.analysis_route).state !== "valid") return;
    ds.chat_route = { ...ds.analysis_route };
    renderRoutingPane();
    renderProviderDetail();
    renderSettingsHeaderAndFooter();
    showToast("已将详情页对话模型同步为分析模型");
  });

  document.getElementById("chkDecisionEnabled")?.addEventListener("change", (e) => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    dt.enabled = Boolean(e.target.checked);
    dt._probeMsg = "";
    dt._probeState = "idle";
    renderDecisionTriageSection();
  });
  document.getElementById("chkDecisionSkipLow")?.addEventListener("change", (e) => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    dt.skip_low_value_deep = Boolean(e.target.checked);
  });
  document.getElementById("chkDecisionUseVideo")?.addEventListener("change", (e) => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    dt.use_video = Boolean(e.target.checked);
  });
  document.getElementById("inputDecisionApiKey")?.addEventListener("input", (e) => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    dt._apiKeyInput = e.target.value;
    if (dt._apiKeyInput.trim()) dt._clearKey = false;
    dt._probeMsg = "";
    dt._probeState = "idle";
    renderDecisionTriageSection();
  });
  document.getElementById("btnClearDecisionKey")?.addEventListener("click", () => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    dt._apiKeyInput = "";
    dt._clearKey = true;
    dt._probeMsg = "已标记清除专用密钥（点击右下角「保存设置」后生效）。";
    dt._probeState = "idle";
    renderDecisionTriageSection();
  });
  document.getElementById("btnProbeDecision")?.addEventListener("click", async () => {
    const dt = state.draftSettings?.decision_triage;
    if (!dt) return;
    const btn = document.getElementById("btnProbeDecision");
    const orig = btn.textContent;
    btn.disabled = true;
    btn.textContent = "测试中...";
    dt._probeMsg = "正在调用 gemini-decision-1 测试连通性...";
    dt._probeState = "idle";
    renderDecisionTriageSection();
    try {
      const overrideKey = (dt._apiKeyInput || "").trim() ? dt._apiKeyInput.trim() : dt._clearKey ? "__CLEAR__" : "__KEEP__";
      const res = await api("/api/settings/decision/probe", {
        method: "POST",
        body: JSON.stringify({ api_key: overrideKey }),
      });
      if (res.ok) {
        dt._probeState = "ok";
        dt._probeMsg = `连通成功（${res.latency_ms}ms · ${res.input_tokens} 输入 / 0 输出 token · ${res.source_label}）`;
      } else {
        dt._probeState = "err";
        dt._probeMsg = `连通失败：${res.error || "请检查 API Key 或网络"}`;
      }
    } catch (e) {
      dt._probeState = "err";
      dt._probeMsg = `测试失败：${e.message || e}`;
    } finally {
      btn.disabled = false;
      btn.textContent = orig;
      renderDecisionTriageSection();
    }
  });

  document.getElementById("btnSaveAiSettings").addEventListener("click", saveAiSettingsForm);

  // Navigation & Filtering
  document.querySelector(".rail").addEventListener("click", handleNavClick);
  document.getElementById("tabStrip").addEventListener("click", handleNavClick);
  document.getElementById("selectStatus").addEventListener("change", (e) => {
    state.filter.status = e.target.value;
    loadAll();
  });

  let searchDebounce = null;
  const searchEl = document.getElementById("searchInput");
  searchEl.addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.filter.q = searchEl.value.trim();
      loadAll();
    }, 180);
  });

  document.getElementById("wallContainer").addEventListener("click", (e) => {
    const card = e.target.closest("[data-id]");
    if (card) openTheater(card.dataset.id);
  });
  document.getElementById("wallContainer").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const card = e.target.closest("[data-id]");
      if (card) openTheater(card.dataset.id);
    }
  });

  // Theater Controls
  document.getElementById("btnCloseTheater").addEventListener("click", closeTheater);
  document.getElementById("btnCloseDrawer").addEventListener("click", closeTheater);
  document.getElementById("theaterModal").addEventListener("click", (e) => {
    if (e.target.id === "theaterModal") closeTheater();
  });
  document.getElementById("btnPrevVideo").addEventListener("click", () => stepTheater(-1));
  document.getElementById("btnNextVideo").addEventListener("click", () => stepTheater(1));
  document.getElementById("theaterMediaHost").addEventListener("click", () => {
    const vid = document.getElementById("theaterVideo");
    if (vid) { if (vid.paused) vid.play().catch(() => {}); else vid.pause(); }
  });
  document.getElementById("btnPlayToggle").addEventListener("click", () => {
    const vid = document.getElementById("theaterVideo");
    if (vid) { if (vid.paused) vid.play().catch(() => {}); else vid.pause(); }
  });
  document.getElementById("theaterScrub").addEventListener("click", (e) => {
    const vid = document.getElementById("theaterVideo");
    if (!vid || !vid.duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    vid.currentTime = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)) * vid.duration;
  });
  document.getElementById("btnRate").addEventListener("click", () => {
    const rates = [1.0, 1.25, 1.5, 2.0];
    const next = rates[(rates.indexOf(state.playbackRate) + 1) % rates.length];
    state.playbackRate = next;
    document.getElementById("btnRate").textContent = `${next.toFixed(next % 1 === 0 ? 1 : 2)}x`;
    const vid = document.getElementById("theaterVideo");
    if (vid) vid.playbackRate = next;
  });
  document.getElementById("btnMuteToggle").addEventListener("click", () => {
    state.muted = !state.muted;
    const vid = document.getElementById("theaterVideo");
    if (vid) vid.muted = state.muted;
    showToast(state.muted ? "已静音" : "已恢复声音");
  });
  document.getElementById("btnRailMastered").addEventListener("click", async () => {
    const it = state.items.find((x) => x.aweme_id === state.activeItemId);
    if (!it) return;
    const nextStage = it.absorption_stage === "mastered" ? "read" : "mastered";
    const updated = await api(`/api/items/${encodeURIComponent(it.aweme_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ absorption_stage: nextStage, status: nextStage === "mastered" ? "done" : "inbox" }),
    });
    updateItemInState(updated);
    renderTheaterStage(updated, state.items.findIndex((x) => x.aweme_id === updated.aweme_id));
    renderDrawerBody(updated);
    showToast(nextStage === "mastered" ? "已标为吸收落地" : "已恢复为已了解");
  });

  document.querySelectorAll(".dtab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.drawerTab = btn.dataset.dtab;
      renderDrawerTabs();
      const it = state.items.find((x) => x.aweme_id === state.activeItemId);
      if (it) renderDrawerBody(it);
    });
  });

  document.getElementById("btnSendChat").addEventListener("click", () => sendChatMessage());
  document.getElementById("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChatMessage(); }
  });
  document.getElementById("selectChatEngine").addEventListener("change", (e) => {
    const val = e.target.value;
    if (val === "__CONFIGURE__") {
      openAiSettingsModal();
      return;
    }
    state.selectedEngine = val;
    localStorage.setItem("douyin-butler-engine", val);
  });

  document.getElementById("btnBatchAnalyze").addEventListener("click", async () => {
    try {
      const res = await api("/api/reanalyze-useful", { method: "POST" });
      showToast(res.ai_configured ? `已启动批量分析（${res.model}）` : "已启动规则预分类");
      startSyncPoll();
      await loadNotifications();
    } catch (e) {
      showToast(e.message);
    }
  });

  // Keyboard shortcuts
  document.addEventListener("keydown", (e) => {
    const theaterOpen = document.getElementById("theaterModal").classList.contains("open");
    const typing = document.activeElement.tagName === "INPUT" || document.activeElement.tagName === "TEXTAREA";

    if (e.key === "/" && !theaterOpen && !typing) {
      e.preventDefault();
      searchEl.focus();
      return;
    }
    if (e.key === "Escape") {
      closeAllPopovers();
      const anyOpen = document.querySelector(".modal-backdrop.open");
      if (anyOpen) { anyOpen.classList.remove("open"); return; }
      if (theaterOpen) { closeTheater(); return; }
      if (document.activeElement === searchEl) {
        searchEl.value = "";
        state.filter.q = "";
        searchEl.blur();
        loadAll();
      }
      return;
    }
    if (theaterOpen && !typing) {
      if (e.key === "ArrowUp" || e.key === "ArrowLeft") { e.preventDefault(); stepTheater(-1); }
      if (e.key === "ArrowDown" || e.key === "ArrowRight") { e.preventDefault(); stepTheater(1); }
      if (e.key === " ") {
        e.preventDefault();
        const vid = document.getElementById("theaterVideo");
        if (vid) { if (vid.paused) vid.play().catch(() => {}); else vid.pause(); }
      }
    }
  });

  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => document.getElementById(btn.dataset.close).classList.remove("open"));
  });
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.classList.remove("open"); });
  });

  document.getElementById("btnSync").addEventListener("click", (e) => {
    const st = state.notifications?.active_task || state.overview?.sync_state || {};
    if (st.running && st.kind === "sync") {
      e.stopPropagation();
      toggleNotificationPopover();
      return;
    }
    closeAllPopovers();
    document.getElementById("syncModal").classList.add("open");
  });

  document.getElementById("btnConfirmSync").addEventListener("click", async () => {
    const sources = [];
    if (document.getElementById("chkCollection").checked) sources.push("collection");
    if (document.getElementById("chkLike").checked) sources.push("like");
    if (sources.length === 0) { showToast("请至少勾选一项"); return; }
    const headless = document.getElementById("chkHeadless").checked;
    const target_collection = document.getElementById("inputTargetCollection").value.trim();
    document.getElementById("syncModal").classList.remove("open");
    try {
      await api("/api/sync/run", {
        method: "POST",
        body: JSON.stringify({ sources, target_collection, max_scrolls: 8, analyze: true, headless }),
      });
      const initSt = { running: true, kind: "sync", current: 5, total: 100, message: "正在启动增量同步..." };
      if (state.overview) state.overview.sync_state = initSt;
      state.notifications.active_task = initSt;
      updateTopSyncButton(state.overview, initSt);
      renderNotificationBell();
      showToast(headless ? "后台无头增量同步已启动" : "可见浏览器增量同步已启动");
      startSyncPoll();
      await loadNotifications();
    } catch (e) {
      showToast(e.message);
      toggleNotificationPopover(true);
    }
  });

  document.getElementById("btnOpenImport").addEventListener("click", () => {
    closeAllPopovers();
    document.getElementById("importModal").classList.add("open");
    document.getElementById("inputImportUrl").focus();
  });

  document.getElementById("btnConfirmImport").addEventListener("click", async () => {
    const url_or_text = document.getElementById("inputImportUrl").value.trim();
    if (!url_or_text) return;
    document.getElementById("importModal").classList.remove("open");
    showToast("正在解析并归类...");
    try {
      const item = await api("/api/import", { method: "POST", body: JSON.stringify({ url_or_text }) });
      document.getElementById("inputImportUrl").value = "";
      showToast(`已入库并归入「${item.category}」`);
      await Promise.all([loadAll(), loadNotifications()]);
      openTheater(item.aweme_id);
    } catch (e) {
      showToast(e.message);
    }
  });

  document.getElementById("btnAddCat").addEventListener("click", () => {
    document.getElementById("catModal").classList.add("open");
    document.getElementById("inputCatName").focus();
  });

  document.getElementById("btnConfirmCat").addEventListener("click", async () => {
    const label = document.getElementById("inputCatName").value.trim();
    if (!label) return;
    try {
      await api("/api/categories", { method: "POST", body: JSON.stringify({ label }) });
      document.getElementById("inputCatName").value = "";
      document.getElementById("catModal").classList.remove("open");
      showToast(`已新增分类「${label}」`);
      await loadAll();
    } catch (e) {
      showToast(e.message);
    }
  });

  document.getElementById("btnClearDemo").addEventListener("click", async () => {
    await api("/api/clear-demo", { method: "POST" });
    showToast("示例数据已清空");
    await loadAll();
  });
}

async function boot() {
  initTheme();
  bindEvents();
  await Promise.all([loadAll(), loadNotifications()]);
  const params = new URLSearchParams(window.location.search);
  const openItem = params.get("item");
  const openModal = params.get("modal");
  const dtab = params.get("dtab");
  if (openItem) {
    openTheater(openItem, dtab || "ai");
  } else if (openModal === "theater" && state.items.length > 0) {
    openTheater(state.items[0].aweme_id, dtab || "ai");
  } else if (openModal === "sync") {
    document.getElementById("syncModal").classList.add("open");
  } else if (openModal === "ai-settings") {
    openAiSettingsModal(params.get("stab") || "providers");
  } else if (openModal === "notifications") {
    toggleNotificationPopover(true);
  }
}

boot();
