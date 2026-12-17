(() => {
  "use strict";

  const DEFAULT_EXTENSIONS =
    ".mp4,.mkv,.avi,.mov,.m4v,.ts,.m2ts,.wmv,.flv,.webm,.rmvb,.rm,.mpg,.mpeg,.3gp,.vob,.iso";
  const P115_PROFILE_VERSION = 2;

  const VIEW_META = {
    dashboard: { title: "概览", subtitle: "媒体库状态、生成任务与影栈运行情况" },
    libraries: { title: "媒体库", subtitle: "管理网盘来源、STRM 输出位置与链接模式" },
    sync: { title: "媒体同步", subtitle: "依托 115 生活日志同步媒体并生成 STRM" },
    p115: { title: "账号登陆", subtitle: "扫码登录 115 网盘，查看会员与存储容量" },
  runs: { title: "任务记录", subtitle: "每一次生成、同步与整理都有迹可循" },
    organizer: { title: "媒体整理", subtitle: "整理目录、重命名、二级分类、洗版策略与 AI 增强" },
  notifications: { title: "消息通知", subtitle: "Telegram、企业微信、QQ 与 Emby 通知" },
    settings: { title: "设置", subtitle: "TMDB、项目代理、STRM 域名与管理员安全" },
  };

  const ICONS = {
    dashboard:
      '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
    bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>',
    film:
      '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    pulse: '<path d="M3 12h4l2.5-7 5 14 2.5-7h4"/>',
    sliders:
      '<path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h7M15 18h5"/><circle cx="16" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="13" cy="18" r="2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    play: '<path d="m8 5 11 7-11 7V5Z" fill="currentColor" stroke="none"/>',
    flask:
      '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3"/><path d="M7.5 15h9"/>',
    pencil: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/>',
    trash:
      '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v5M14 11v5"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    refresh:
      '<path d="M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    logout:
      '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    alert: '<path d="M12 3 2.5 20h19L12 3Z"/><path d="M12 9v5M12 17.5h.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5h.01"/>',
    folder:
      '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
    link:
      '<path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.5 1.5"/><path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7L13 18"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    globe:
      '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    shield:
      '<path d="M12 3 4 6v6c0 4.5 3.4 7.7 8 9 4.6-1.3 8-4.5 8-9V6l-8-3Z"/><path d="m9 12 2 2 4-4"/>',
    database:
      '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/>',
    download: '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>',
    upload: '<path d="M12 16V4M7 9l5-5 5 5M4 21h16"/>',
    image:
      '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5L5 20"/>',
    server:
      '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    eyeOff:
      '<path d="M3 3l18 18M10.6 5.1A10.8 10.8 0 0 1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-3.1 4M6.6 6.6A18 18 0 0 0 2 12s3.5 7 10 7a10 10 0 0 0 4.4-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    layers:
      '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5M3 16l9 5 9-5"/>',
    sparkles:
      '<path d="m12 3 1.7 5.3L19 10l-5.3 1.7L12 17l-1.7-5.3L5 10l5.3-1.7L12 3ZM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/>',
    save:
      '<path d="M5 3h12l4 4v14H3V5a2 2 0 0 1 2-2Z"/><path d="M7 3v6h9V3M7 21v-7h10v7"/>',
    key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M16 7l2 2M19 4l2 2"/>',
    chevronRight: '<path d="m9 6 6 6-6 6"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>',
    moon: '<path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z"/>',
    user: '<path d="M20 21a8 8 0 0 0-16 0"/><circle cx="12" cy="8" r="4"/>',
    devices: '<rect x="2" y="4" width="14" height="10" rx="2"/><path d="M6 18h6M9 14v4"/><rect x="16" y="10" width="6" height="10" rx="1.5"/>',
    qrCode: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v2M14 20h3M20 20h1"/>',
  };

  const state = {
    boot: null,
    bootError: null,
    user: null,
    csrf: null,
    settings: null,
    view: "dashboard",
    loadingView: false,
    loadError: null,
    loadToken: 0,
    dashboard: null,
    libraries: [],
    sync: null,
    syncTab: "full",
    settingsTab: "tmdb",
    notifications: null,
    notificationsTab: "telegram",
    organizer: null,
    organizerTab: "directories",
    runs: [],
    librarySearch: "",
    p115: null,
    p115Qr: null,
    p115QrTimer: null,
    p115QrPolling: false,
    p115LoggedIn: false,
    modal: null,
    lastFocus: null,
    watchedRuns: new Set(),
    pollTimer: null,
    polling: false,
  };

  class ApiError extends Error {
    constructor(message, status = 0, code = "error") {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.code = code;
    }
  }

  // ------------------------------------------------------------------ helpers

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function icon(name, size = 18, cls = "") {
    const body = ICONS[name] || "";
    return `<svg class="icon ${cls}" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function isDarkTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function themeToggleHtml(extraClass = "") {
    const dark = isDarkTheme();
    const label = dark ? "切换到亮色" : "切换到暗色";
    return `<button class="btn btn-icon btn-secondary theme-toggle ${extraClass}" type="button" data-action="toggle-theme" title="${label}" aria-label="${label}" aria-pressed="${dark}">${icon(dark ? "sun" : "moon", 17)}</button>`;
  }

  function syncThemeControls() {
    const dark = isDarkTheme();
    const label = dark ? "切换到亮色" : "切换到暗色";
    document.querySelectorAll(".theme-toggle").forEach((button) => {
      button.innerHTML = icon(dark ? "sun" : "moon", 17);
      button.title = label;
      button.setAttribute("aria-label", label);
      button.setAttribute("aria-pressed", dark ? "true" : "false");
    });
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", dark ? "#0b0c10" : "#f6f2eb");
  }

  function applyTheme(theme) {
    const next = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    try {
      window.localStorage.setItem("strmbank-theme", next);
    } catch (error) {
      /* Theme still applies for this page view. */
    }
    syncThemeControls();
  }

  function logoMark(cls = "") {
    const url = state.settings?.logo_url || state.boot?.logo_url;
    if (url) {
      return `<span class="brand-mark brand-mark-image ${cls}"><img src="${esc(url)}" alt=""></span>`;
    }
    return `<span class="brand-mark ${cls}" aria-hidden="true"><svg viewBox="0 0 32 32" width="24" height="24" fill="none"><path d="M16 4 28 10.5 16 17 4 10.5 16 4Z" fill="currentColor"/><path d="m4 15.5 12 6.5 12-6.5M4 20.5 16 27l12-6.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity=".72"/></svg></span>`;
  }

  function siteName() {
    return state.settings?.site_name || state.boot?.site_name || "影栈";
  }

  function joinPath(base, child) {
    return `${String(base || "").replace(/[\\/]+$/, "")}/${child}`;
  }

  function validDate(iso) {
    if (!iso) return null;
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function formatDateTime(iso, withSeconds = false) {
    const date = validDate(iso);
    if (!date) return "—";
    const options = {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    };
    if (withSeconds) options.second = "2-digit";
    return new Intl.DateTimeFormat("zh-CN", options).format(date).replace(/\//g, "-");
  }

  function formatShort(iso) {
    const date = validDate(iso);
    if (!date) return "—";
    return new Intl.DateTimeFormat("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })
      .format(date)
      .replace(/\//g, "/");
  }

  function relativeTime(iso) {
    const date = validDate(iso);
    if (!date) return "";
    const diff = Date.now() - date.getTime();
    if (diff < 0) return formatDateTime(iso);
    if (diff < 60 * 1000) return "刚刚";
    if (diff < 3600 * 1000) return `${Math.floor(diff / 60000)} 分钟前`;
    if (diff < 86400 * 1000) return `${Math.floor(diff / 3600000)} 小时前`;
    if (diff < 7 * 86400 * 1000) return `${Math.floor(diff / 86400000)} 天前`;
    return formatDateTime(iso);
  }

  function durationLabel(run) {
    const start = validDate(run.started_at);
    const finish = validDate(run.finished_at);
    if (!start || !finish) return run.status === "running" ? "进行中" : "—";
    const seconds = Math.max(0, Math.round((finish.getTime() - start.getTime()) / 1000));
    if (seconds < 1) return "少于 1 秒";
    if (seconds < 60) return `${seconds} 秒`;
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    if (minutes < 60) return rest ? `${minutes} 分 ${rest} 秒` : `${minutes} 分钟`;
    const hours = Math.floor(minutes / 60);
    const restMinutes = minutes % 60;
    return restMinutes ? `${hours} 小时 ${restMinutes} 分` : `${hours} 小时`;
  }

  function intervalLabel(minutes) {
    const value = Number(minutes) || 0;
    if (value <= 0) return "手动";
    if (value % 60 === 0) return `${value / 60} 小时`;
    return `${value} 分钟`;
  }

  function statusMeta(status) {
    switch (status) {
      case "running":
        return { label: "生成中", tone: "info", icon: "refresh" };
      case "success":
        return { label: "已完成", tone: "success", icon: "check" };
      case "partial":
        return { label: "部分完成", tone: "warning", icon: "alert" };
      case "failed":
        return { label: "失败", tone: "danger", icon: "alert" };
      default:
        return { label: "尚未生成", tone: "muted", icon: "clock" };
    }
  }

  function statusBadge(status) {
    const meta = statusMeta(status);
    const mark =
      status === "running"
        ? '<span class="spinner spinner-xs"></span>'
        : icon(meta.icon, 13);
    return `<span class="badge badge-${meta.tone}">${mark}${meta.label}</span>`;
  }

  function runTone(status) {
    return (
      { success: "tone-success", partial: "tone-warning", failed: "tone-danger", running: "tone-info" }[status] ||
      "tone-muted"
    );
  }

  function runStateIcon(status, size = 17) {
    if (status === "running") return '<span class="spinner"></span>';
    const meta = statusMeta(status);
    return icon(meta.icon, size);
  }

  function modeLabel(run) {
    if (run.mode === "sync_full") return "全量同步";
    if (run.mode === "sync_incremental") return "增量同步";
    return "生成任务";
  }

  function modeBadgeLabel(run) {
    if (run.mode === "sync_full") return "全量同步";
    if (run.mode === "sync_incremental") return "增量同步";
    return "生成";
  }

  function triggerLabel(trigger) {
    if (trigger === "schedule") return "定时任务";
    if (trigger === "manual") return "手动触发";
    return trigger || "任务";
  }

  function runSummary(run) {
    if (run.status === "running") return "任务正在执行…";
    return run.message || "暂无结果说明";
  }

  function passwordLooksValid(value) {
    return typeof value === "string" && value.length >= 8 && /[A-Za-z]/.test(value) && /\d/.test(value);
  }

  // ------------------------------------------------------------------ API

  async function api(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    let body;
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
    if (!["GET", "HEAD"].includes(method) && state.csrf) {
      headers["X-CSRF-Token"] = state.csrf;
    }
    let response;
    try {
      response = await fetch(path, { method, headers, body, credentials: "same-origin" });
    } catch (error) {
      throw new ApiError("网络连接异常，请检查服务状态后重试", 0, "network_error");
    }
    const text = await response.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (error) {
        data = null;
      }
    }
    if (!response.ok) {
      if (response.status === 401 && !options.skipAuth) {
        handleAuthLost();
      }
      throw new ApiError(
        (data && data.error) || `请求未完成（HTTP ${response.status}）`,
        response.status,
        (data && data.code) || "error"
      );
    }
    if (data === null) {
      throw new ApiError("服务返回的数据格式有误", response.status, "invalid_response");
    }
    return data;
  }

  function handleAuthLost() {
    stopPolling();
    state.watchedRuns.clear();
    state.user = null;
    state.csrf = null;
    state.loadingView = false;
    state.loadError = null;
    state.watchedRuns = new Set();
    if (state.boot) state.boot.initialized = true;
    closeModal();
    render();
  }

  function applySession(payload) {
    state.user = payload.user;
    state.csrf = payload.csrf;
    if (!state.boot) state.boot = {};
    state.boot.initialized = true;
    setSettings(payload.settings);
  }

  function setSettings(settings) {
    state.settings = settings;
    if (state.boot) {
      state.boot.site_name = settings.site_name;
      state.boot.logo_url = settings.logo_url;
    }
    document.title = `${settings.site_name} · Strmbank｜影栈`;
  }

  // ------------------------------------------------------------------ toasts

  function showToast(message, type = "success") {
    const root = document.getElementById("toast-root");
    if (!root) return;
    const fullText = String(message ?? "").trim();
    if (!fullText) return;
    const signature = `${type}|${fullText}`;
    if ([...root.children].some((item) => item.dataset.signature === signature && !item.classList.contains("is-leaving"))) {
      return;
    }
    while (root.children.length >= 2) root.firstElementChild.remove();
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.dataset.signature = signature;
    toast.title = fullText;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    const iconName = { success: "check", error: "alert", warning: "alert", info: "info" }[type] || "info";
    toast.innerHTML = `<span class="toast-icon">${icon(iconName, 17)}</span><span class="toast-text"></span>`;
    toast.querySelector(".toast-text").textContent = fullText.length > 96 ? `${fullText.slice(0, 95)}…` : fullText;
    root.appendChild(toast);
    const remove = () => {
      if (!toast.isConnected) return;
      toast.classList.add("is-leaving");
      window.setTimeout(() => toast.remove(), 230);
    };
    window.setTimeout(remove, type === "error" ? 5600 : 4200);
    toast.addEventListener("click", remove);
  }

  // ------------------------------------------------------------------ modal

  function openModal(modal) {
    if (!state.modal) state.lastFocus = document.activeElement;
    state.modal = modal;
    renderModal();
  }

  function closeModal() {
    if (!state.modal && !document.getElementById("modal-root")?.innerHTML) return;
    state.modal = null;
    renderModal();
    if (state.lastFocus && document.contains(state.lastFocus)) {
      try {
        state.lastFocus.focus();
      } catch (error) {
        /* ignore */
      }
    }
    state.lastFocus = null;
  }

  function renderModal() {
    const root = document.getElementById("modal-root");
    if (!root) return;
    if (!state.modal) {
      root.innerHTML = "";
      document.body.classList.remove("modal-open");
      return;
    }
    let inner = "";
    if (state.modal.type === "library") inner = libraryModalHtml(state.modal);
    else if (state.modal.type === "run") inner = runModalHtml(state.modal.run);
    else if (state.modal.type === "confirm") inner = confirmModalHtml(state.modal);
    else if (state.modal.type === "p115-devices") inner = p115DevicesModalHtml(state.modal);
    else if (state.modal.type === "directory-browser") inner = directoryBrowserModalHtml(state.modal);
    else if (state.modal.type === "organizer-rules") inner = organizerRulesModalHtml(state.modal);
    else if (state.modal.type === "logs") inner = logsModalHtml(state.modal);
    const backdropClass =
      state.modal.type === "directory-browser"
        ? "modal-backdrop dir-browser-backdrop"
        : "modal-backdrop";
    root.innerHTML = `<div class="${backdropClass}" data-action="backdrop-close">${inner}</div>`;
    document.body.classList.add("modal-open");
    if (state.modal.type === "library") updateLibrarySourceUi();
    const target =
      root.querySelector("[data-autofocus]") ||
      root.querySelector(".modal input:not([type=hidden]):not([type=radio]):not([type=checkbox]), .modal select, .modal textarea") ||
      root.querySelector(".modal button");
    if (target) {
      window.requestAnimationFrame(() => {
        if (document.contains(target)) target.focus();
      });
    }
  }

  function modalHeader(eyebrow, title, subtitle = "") {
    return `<div class="modal-header">
      <div class="modal-heading">
        <span class="eyebrow">${esc(eyebrow)}</span>
        <h2 class="modal-title" id="modal-title">${esc(title)}</h2>
        ${subtitle ? `<p class="modal-subtitle">${esc(subtitle)}</p>` : ""}
      </div>
      <button class="modal-close" type="button" data-action="close-modal" aria-label="关闭对话框">${icon("x", 20)}</button>
    </div>`;
  }

  function openConfirm({ eyebrow = "PLEASE CONFIRM", title, html, confirmLabel = "确认", danger = false, onConfirm }) {
    openModal({
      type: "confirm",
      eyebrow,
      title,
      html,
      confirmLabel,
      danger,
      onConfirm,
    });
  }

  function confirmModalHtml(modal) {
    return `<div class="modal modal-sm" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader(modal.eyebrow || "PLEASE CONFIRM", modal.title)}
      <div class="modal-body">
        <p class="confirm-copy">${modal.html || ""}</p>
        <div class="modal-error" id="confirm-error" role="alert" hidden></div>
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-action="close-modal" data-autofocus>取消</button>
        <button class="btn ${modal.danger ? "btn-danger" : "btn-primary"}" type="button" data-action="confirm-accept">${esc(modal.confirmLabel || "确认")}</button>
      </div>
    </div>`;
  }

  function libraryDefaults() {
    const paths = state.settings?.paths || {};
    return {
      id: null,
      name: "",
      source_type: "p115",
      source_url: "",
      source_path: "",
      source_username: "",
      source_password: "",
      source_password_set: false,
      output_dir: joinPath(paths.media || "/media", "Movies"),
      base_url: "",
      query_string: "",
      url_mode: "direct",
      extensions: DEFAULT_EXTENSIONS,
      exclude_patterns: "",
      overwrite: true,
      delete_orphans: false,
      enabled: true,
      interval_minutes: 0,
    };
  }

  function libraryModalHtml(modal) {
    const editing = modal.mode === "edit";
    const lib = editing && modal.library ? modal.library : libraryDefaults();
    const isGateway = lib.url_mode === "gateway";
    const sourceType = lib.source_type || "openlist";
    const is115 = sourceType === "p115";
    const isWebdav = sourceType === "webdav";
    const gatewayKnown = Boolean(state.settings?.gateway_public_url);
    const p115Ready = Boolean(state.p115LoggedIn);
    const title = editing ? "编辑媒体库" : "新建媒体库";
    const interval = Number(lib.interval_minutes ?? 0);
    return `<div class="modal modal-lg" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader(editing ? "LIBRARY SETTINGS" : "NEW LIBRARY", title)}
      <form id="library-form" novalidate data-source-type="${esc(sourceType)}" data-source-password-set="${lib.source_password_set ? "true" : "false"}">
        <div class="modal-body">
          <div class="form-stack">
            <div class="form-error" id="library-form-error" role="alert" hidden></div>
            <div class="field">
              <label for="lib-name">媒体库名称</label>
              <input id="lib-name" name="name" type="text" maxlength="80" value="${esc(lib.name)}" placeholder="例如：电影 / 剧集 / 动漫" autocomplete="off">
            </div>
            <div class="field">
              <label>网盘来源</label>
              <div class="mode-options three">
                <label class="mode-option">
                  <input type="radio" name="source_type" value="openlist" ${!isWebdav && !is115 ? "checked" : ""}>
                  <span class="mode-card">
                    <span class="mode-icon">${icon("server", 16)}</span>
                    <span><strong>OpenList</strong><small>通过列目录 API 扫描聚合网盘</small></span>
                  </span>
                </label>
                <label class="mode-option">
                  <input type="radio" name="source_type" value="webdav" ${isWebdav ? "checked" : ""}>
                  <span class="mode-card">
                    <span class="mode-icon">${icon("folder", 16)}</span>
                    <span><strong>WebDAV</strong><small>扫描 OpenList、CloudDrive2 等 WebDAV 服务</small></span>
                  </span>
                </label>
                <label class="mode-option">
                  <input type="radio" name="source_type" value="p115" ${is115 ? "checked" : ""}>
                  <span class="mode-card">
                    <span class="mode-icon">${icon("key", 16)}</span>
                    <span><strong>115 网盘</strong><small>账号登录，6086 播放时实时换链</small></span>
                  </span>
                </label>
              </div>
            </div>
            <div class="inline-note spaced" id="lib-p115-note" ${is115 ? "" : "hidden"}>${icon("info", 15)}<span>115 媒体库会自动使用左侧「账号登陆」中的 115 账号，并固定通过 6086 播放网关换链。${p115Ready ? "" : " 当前尚未登录 115 账号，请先到左侧「账号登陆」扫码登录。"}</span></div>
            <div class="field" id="lib-url-mode-field" ${is115 ? "hidden" : ""}>
              <label>链接模式</label>
              <div class="mode-options">
                <label class="mode-option">
                  <input type="radio" name="url_mode" value="direct" ${!isGateway ? "checked" : ""}>
                  <span class="mode-card">
                    <span class="mode-icon">${icon("link", 16)}</span>
                    <span><strong>直链模式</strong><small>.strm 直接写入媒体源地址与相对路径</small></span>
                  </span>
                </label>
                <label class="mode-option">
                  <input type="radio" name="url_mode" value="gateway" ${isGateway ? "checked" : ""}>
                  <span class="mode-card">
                    <span class="mode-icon">${icon("globe", 16)}</span>
                    <span><strong>播放网关</strong><small>经 6086 端口统一跳转，集中管理源地址</small></span>
                  </span>
                </label>
              </div>
              ${
                gatewayKnown
                  ? ""
                  : `<div class="inline-note spaced">${icon("info", 15)}<span>播放网关地址尚未识别。请通过服务器 IP 访问后台并刷新页面；高级场景可在 .env 中设置 STRMBANK_GATEWAY_PUBLIC_URL。</span></div>`
              }
            </div>
            <div class="form-grid two ${is115 ? "single" : ""}" id="lib-source-grid">
              <div class="field" id="lib-source-url-field" ${is115 ? "hidden" : ""}>
                <label for="lib-source-url">来源服务地址</label>
                <input id="lib-source-url" name="source_url" type="text" value="${esc(lib.source_url)}" placeholder="http://192.168.1.10:5244" spellcheck="false" autocomplete="off">
              </div>
              <div class="field">
                <label for="lib-source-path" id="lib-source-path-label">${is115 ? "115 来源路径" : "来源路径"}</label>
                <input id="lib-source-path" name="source_path" type="text" value="${esc(lib.source_path)}" placeholder="${is115 ? "/电影" : "/aliyun/Movies"}" spellcheck="false" autocomplete="off">
              </div>
            </div>
            <span class="help" id="lib-source-help">${is115 ? "填写 115 网盘内要扫描的目录，从根目录开始的完整路径，例如 /电影/科幻。" : "OpenList 填服务根地址（如 http://IP:5244）与存储路径（如 /aliyun/Movies）；WebDAV 填 WebDAV 根地址（如 http://IP:5244/dav）与目录路径（如 /Movies）。"}</span>
            <div class="form-grid two ${is115 ? "single" : ""}" id="lib-cred-grid" ${is115 ? "hidden" : ""}>
              <div class="field" id="lib-source-user-field" ${is115 ? "hidden" : ""}>
                <label for="lib-source-user">来源用户名 <span class="optional">可选</span></label>
                <input id="lib-source-user" name="source_username" type="text" value="${esc(lib.source_username)}" maxlength="128" placeholder="OpenList 或 WebDAV 用户名" spellcheck="false" autocomplete="off">
              </div>
              <div class="field">
                <label for="lib-source-pass"><span id="lib-secret-label">${is115 ? "115 Cookies" : "密码 / Token"}</span> <span class="optional" id="lib-secret-optional" ${is115 ? "hidden" : ""}>可选</span></label>
                <div class="input-wrap">
                  <input id="lib-source-pass" name="source_password" type="password" value="" maxlength="8192" autocomplete="new-password" placeholder="${lib.source_password_set ? "已保存，留空保持不变" : (is115 ? "粘贴 115 Cookies" : "密码或 API Token")}">
                  <button class="input-affix" type="button" data-action="toggle-password" data-target="lib-source-pass" aria-label="显示密码">${icon("eye", 17)}</button>
                </div>
              </div>
            </div>
            <span class="help" id="lib-credential-help" ${is115 ? "hidden" : ""}>${is115 ? "" : "OpenList 可填写用户名和密码，或让用户名留空、在密码栏填写 API Token。WebDAV 填写 Basic Auth 用户名和密码。无需认证时都留空。"}</span>
            <div class="field">
              <label for="lib-output">STRM 输出目录（容器内）</label>
              <input id="lib-output" name="output_dir" type="text" value="${esc(lib.output_dir)}" placeholder="/media/Movies" spellcheck="false" autocomplete="off">
              <span class="help">每个媒体库使用独立目录，例如 <code>/media/Movies</code>。生成的 STRM 会保存到这里。</span>
            </div>
            <div class="field" id="lib-base-field" ${is115 ? "hidden" : ""}>
              <label for="lib-base">媒体源地址</label>
              <input id="lib-base" name="base_url" type="text" value="${esc(lib.base_url)}" placeholder="http://192.168.1.10:5244/d/aliyun/Movies" spellcheck="false" autocomplete="off">
              <span class="help">直链模式下写入 STRM；网关模式下作为 6086 跳转的目标地址。请填写到目录一级，并使用播放器可访问的地址（局域网 IP 或域名）。</span>
            </div>
            <div class="form-grid two">
              <div class="field" id="lib-query-field" ${is115 ? "hidden" : ""}>
                <label for="lib-query">附加查询参数 <span class="optional">可选</span></label>
                <input id="lib-query" name="query_string" type="text" value="${esc(lib.query_string)}" placeholder="?sign=abc" spellcheck="false" autocomplete="off">
                <span class="help">会附加在媒体链接末尾，开头的 ? 可省略。</span>
              </div>
              <div class="field">
                <label for="lib-interval">自动生成周期（分钟）</label>
                <input id="lib-interval" name="interval_minutes" type="number" min="0" max="10080" step="1" value="${esc(interval)}" inputmode="numeric">
                <span class="help">填 0 表示仅手动生成；例如 360 表示每 6 小时自动检查一次。</span>
              </div>
            </div>
            <div class="field">
              <label for="lib-ext">视频文件后缀</label>
              <input id="lib-ext" name="extensions" type="text" value="${esc(lib.extensions)}" spellcheck="false" autocomplete="off">
              <span class="help">用于直接扫描网盘生成 STRM；用逗号或空格分隔，开头的点可省略。媒体同步的后缀在「媒体同步」页面单独配置。</span>
            </div>
            <div class="field">
              <label for="lib-exclude">排除规则 <span class="optional">可选</span></label>
              <textarea id="lib-exclude" name="exclude_patterns" rows="2" placeholder="每行一条，例如：@eaDir/* 或 *sample*" spellcheck="false">${esc(lib.exclude_patterns || "")}</textarea>
              <span class="help">支持通配符，匹配相对路径或文件名；隐藏文件与隐藏目录会自动跳过。</span>
            </div>
            <div class="toggle-group">
              ${
                lib.source_password_set && !is115
                  ? `<label class="toggle-row">
                <span class="toggle-copy"><strong>清除已保存的来源凭据</strong><small>开启后，本次保存会清空已保存的密码、Token 或 Cookies。</small></span>
                <input type="checkbox" name="clear_source_password">
                <span class="switch" aria-hidden="true"></span>
              </label>`
                  : ""
              }
              <label class="toggle-row">
                <span class="toggle-copy"><strong>覆盖已有 STRM</strong><small>内容变化时自动更新；关闭后已有文件保持不变。</small></span>
                <input type="checkbox" name="overwrite" ${lib.overwrite ? "checked" : ""}>
                <span class="switch" aria-hidden="true"></span>
              </label>
              <label class="toggle-row">
                <span class="toggle-copy"><strong>清理失效 STRM</strong><small>仅清理本媒体库记录在案、且源文件已移除的 STRM。未扫描到任何媒体文件时保留现状。</small></span>
                <input type="checkbox" name="delete_orphans" ${lib.delete_orphans ? "checked" : ""}>
                <span class="switch" aria-hidden="true"></span>
              </label>
              <label class="toggle-row">
                <span class="toggle-copy"><strong>启用此媒体库</strong><small>停用后不再执行定时生成，播放网关链接同步失效。</small></span>
                <input type="checkbox" name="enabled" ${lib.enabled ? "checked" : ""}>
                <span class="switch" aria-hidden="true"></span>
              </label>
            </div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" type="button" data-action="close-modal">取消</button>
          <button class="btn btn-primary" type="submit">${icon("save", 16)}${editing ? "保存修改" : "创建媒体库"}</button>
        </div>
      </form>
    </div>`;
  }

  function updateLibrarySourceUi() {
    const form = document.getElementById("library-form");
    if (!form) return;
    const type = form.querySelector('input[name="source_type"]:checked')?.value || "openlist";
    const is115 = type === "p115";
    const setHidden = (id, hide) => {
      const el = document.getElementById(id);
      if (el) el.hidden = hide;
    };
    setHidden("lib-p115-note", !is115);
    setHidden("lib-url-mode-field", is115);
    setHidden("lib-base-field", is115);
    setHidden("lib-query-field", is115);
    setHidden("lib-source-url-field", is115);
    setHidden("lib-source-user-field", is115);
    setHidden("lib-secret-optional", is115);
    setHidden("lib-cred-grid", is115);
    setHidden("lib-credential-help", is115);
    document.getElementById("lib-source-grid")?.classList.toggle("single", is115);
    document.getElementById("lib-cred-grid")?.classList.toggle("single", is115);

    const pathLabel = document.getElementById("lib-source-path-label");
    const pathInput = document.getElementById("lib-source-path");
    const sourceHelp = document.getElementById("lib-source-help");
    const secretLabel = document.getElementById("lib-secret-label");
    const credentialHelp = document.getElementById("lib-credential-help");
    const passwordInput = document.getElementById("lib-source-pass");
    if (pathLabel) pathLabel.textContent = is115 ? "115 来源路径" : "来源路径";
    if (pathInput) pathInput.placeholder = is115 ? "/电影" : "/aliyun/Movies";
    if (sourceHelp) {
      sourceHelp.textContent = is115
        ? "填写 115 网盘内要扫描的目录，从根目录开始的完整路径，例如 /电影/科幻。"
        : "OpenList 填服务根地址（如 http://IP:5244）与存储路径（如 /aliyun/Movies）；WebDAV 填 WebDAV 根地址（如 http://IP:5244/dav）与目录路径（如 /Movies）。";
    }
    if (secretLabel) secretLabel.textContent = is115 ? "115 Cookies" : "密码 / Token";
    if (credentialHelp) {
      credentialHelp.textContent = is115
        ? "115 媒体库使用「账号登陆」中的 115 账号，无需填写 Cookies。"
        : "OpenList 可填写用户名和密码，或让用户名留空、在密码栏填写 API Token。WebDAV 填写 Basic Auth 用户名和密码。无需认证时都留空。";
    }
    if (passwordInput) {
      const savedForCurrent = form.dataset.sourcePasswordSet === "true" && form.dataset.sourceType === type;
      passwordInput.placeholder = savedForCurrent
        ? "已保存，留空保持不变"
        : is115
          ? "粘贴 115 Cookies"
          : "密码或 API Token";
    }
  }

  function runModalHtml(run) {
    const errors = Array.isArray(run.errors) ? run.errors : [];
    return `<div class="modal modal-lg" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader(`TASK #${run.id}`, run.library_name || "生成任务", `${modeLabel(run)} · ${triggerLabel(run.trigger)}`)}
      <div class="modal-body">
        <div class="detail-top">
          ${statusBadge(run.status)}
          <span class="badge ${run.dry_run ? "badge-muted" : "badge-accent"}">${modeLabel(run)}</span>
          <span class="badge badge-muted">${triggerLabel(run.trigger)}</span>
          ${run.conflicts ? `<span class="badge badge-warning">重名跳过 ${run.conflicts}</span>` : ""}
        </div>
        <div class="detail-grid">
          <div class="detail-stat"><span>${run.mode?.startsWith("sync_") ? "处理事件" : "扫描媒体"}</span><strong>${run.total ?? 0}</strong></div>
          <div class="detail-stat"><span>新增</span><strong class="mint">${run.created ?? 0}</strong></div>
          <div class="detail-stat"><span>更新</span><strong>${run.updated ?? 0}</strong></div>
          <div class="detail-stat"><span>跳过</span><strong>${run.skipped ?? 0}</strong></div>
          <div class="detail-stat"><span>删除</span><strong>${run.deleted ?? 0}</strong></div>
          <div class="detail-stat"><span>失败</span><strong class="${run.failed ? "danger" : ""}">${run.failed ?? 0}</strong></div>
          <div class="detail-stat"><span>重名跳过</span><strong>${run.conflicts ?? 0}</strong></div>
        </div>
        <div class="detail-meta">
          <div><span>开始时间</span><strong>${esc(formatDateTime(run.started_at, true))}</strong></div>
          <div><span>结束时间</span><strong>${esc(formatDateTime(run.finished_at, true))}</strong></div>
          <div><span>耗时</span><strong>${esc(durationLabel(run))}</strong></div>
          <div><span>触发方式</span><strong>${esc(triggerLabel(run.trigger))}</strong></div>
        </div>
        <div class="detail-message">${esc(runSummary(run))}</div>
        ${
          errors.length
            ? `<div class="issues"><h4>提示与错误（${errors.length}）</h4><ul class="issue-list">${errors
                .map((item) => `<li>${esc(item)}</li>`)
                .join("")}</ul></div>`
            : ""
        }
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-action="close-modal" data-autofocus>关闭</button>
      </div>
    </div>`;
  }

  // ------------------------------------------------------------------ auth views

  function authShowcaseHtml() {
    return `<section class="auth-showcase">
      <div class="auth-brand">
        ${logoMark("lg")}
        <div class="auth-brand-text"><strong>Strmbank</strong><span>影栈 · STRM WORKSHOP</span></div>
      </div>
      <div class="auth-copy">
        <span class="eyebrow">115 CLOUD · STRM LIBRARY</span>
        <h1>把 115 网盘，<span>整理成一座可播放的影栈。</span></h1>
        <p>专为 115 网盘打造的 STRM 媒体库工具。扫码登录 115 账号，直接扫描目录，播放时经播放网关实时换链。</p>
        <ul class="feature-list">
          <li><span class="feature-icon">${icon("layers", 17)}</span><span>扫码登录 115 账号，直接扫描网盘目录并批量生成 STRM</span></li>
          <li><span class="feature-icon">${icon("globe", 17)}</span><span>播放时通过播放网关实时换取下载链接，避免直链过期</span></li>
          <li><span class="feature-icon">${icon("shield", 17)}</span><span>自托管数据，容器重建后配置依旧保留</span></li>
        </ul>
      </div>
      <div class="auth-foot">STRMBANK · 115 · SELF-HOSTED · DOCKER READY</div>
    </section>`;
  }

  function renderAuth() {
    const initialized = Boolean(state.boot?.initialized);
    const defaults = state.boot?.defaults || {};
    const currentName = state.settings?.site_name || state.boot?.site_name || "影栈";
    const setup = !initialized;
    const usernameValue = setup ? defaults.username || "admin" : "";
    const panel = setup
      ? `<div class="auth-card setup">
          <span class="eyebrow">FIRST RUN SETUP</span>
          <h2>建立你的影栈</h2>
          <p>创建管理员账号。完成后即可进入后台，添加第一个 115 网盘媒体库。</p>
          <form id="setup-form" class="form-stack" novalidate>
            <div class="field">
              <label for="setup-username">管理员账号</label>
              <input id="setup-username" name="username" type="text" value="${esc(usernameValue)}" maxlength="32" autocomplete="username" spellcheck="false" autofocus>
              <span class="help">3–32 位，可使用字母、数字、点、下划线和短横线。</span>
            </div>
            <div class="form-grid two">
              <div class="field">
                <label for="setup-password">管理员密码</label>
                <div class="input-wrap">
                  <input id="setup-password" name="password" type="password" maxlength="128" autocomplete="new-password" placeholder="至少 8 位">
                  <button class="input-affix" type="button" data-action="toggle-password" data-target="setup-password" aria-label="显示密码">${icon("eye", 17)}</button>
                </div>
              </div>
              <div class="field">
                <label for="setup-password2">确认密码</label>
                <input id="setup-password2" name="password2" type="password" maxlength="128" autocomplete="new-password" placeholder="再次输入">
              </div>
            </div>
            <span class="help">密码需为 8–128 位，并同时包含字母和数字。</span>
            <div class="form-error" id="auth-error" role="alert" hidden></div>
            <button class="btn btn-primary btn-block" type="submit">创建管理员并进入影栈 ${icon("arrowRight", 17)}</button>
          </form>
        </div>`
      : `<div class="auth-card">
          <span class="eyebrow">WELCOME BACK</span>
          <h2>登录管理后台</h2>
          <p>输入管理员账号与密码，继续管理「${esc(currentName)}」。</p>
          <form id="login-form" class="form-stack" novalidate>
            <div class="field">
              <label for="login-username">管理员账号</label>
              <input id="login-username" name="username" type="text" maxlength="32" autocomplete="username" spellcheck="false" autofocus>
            </div>
            <div class="field">
              <label for="login-password">密码</label>
              <div class="input-wrap">
                <input id="login-password" name="password" type="password" maxlength="128" autocomplete="current-password" placeholder="输入密码">
                <button class="input-affix" type="button" data-action="toggle-password" data-target="login-password" aria-label="显示密码">${icon("eye", 17)}</button>
              </div>
            </div>
            <div class="form-error" id="auth-error" role="alert" hidden></div>
            <button class="btn btn-primary btn-block" type="submit">登录后台 ${icon("arrowRight", 17)}</button>
          </form>
        </div>`;
    return `<div class="auth-shell">
      ${themeToggleHtml("auth-theme-toggle")}
      ${authShowcaseHtml()}
      <section class="auth-panel">
        ${panel}
      </section>
    </div>`;
  }

  // ------------------------------------------------------------------ app shell

  function navHtml() {
    const items = [
      ["dashboard", "dashboard", "概览"],
      ["libraries", "film", "媒体库"],
      ["organizer", "folder", "媒体整理"],
      ["sync", "refresh", "媒体同步"],
      ["p115", "user", "账号登陆"],
      ["runs", "pulse", "任务记录"],
      ["notifications", "bell", "消息通知"],
      ["settings", "sliders", "设置"],
    ];
    return items
      .map(
        ([view, iconName, label]) =>
          `<a href="#/${view}" class="nav-item ${state.view === view ? "active" : ""}" ${state.view === view ? 'aria-current="page"' : ""}>${icon(iconName, 18)}<span>${label}</span></a>`
      )
      .join("");
  }

  function topbarActionsHtml() {
    const refresh = `<button class="btn btn-icon btn-secondary" type="button" data-action="refresh-view" title="刷新当前页面" aria-label="刷新当前页面">${icon("refresh", 17)}</button>`;
    const add =
      state.view === "dashboard" || state.view === "libraries"
        ? `<button class="btn btn-primary" type="button" data-action="new-library">${icon("plus", 17)}新建媒体库</button>`
        : "";
    const logs = `<button class="btn btn-secondary btn-sm log-button" type="button" data-action="show-logs" title="项目日志" aria-label="项目日志">${icon("clock", 16)}<span>日志</span></button>`;
    return `${refresh}${add}${logs}${themeToggleHtml()}`;
  }

  function bootScreenHtml() {
    return `<div class="boot-screen">
      <div class="boot-brand">${logoMark("lg")}<div class="boot-wordmark"><strong>Strmbank</strong><span>影栈</span></div></div>
      <div class="boot-progress"><span></span></div>
      <p>正在整理你的影栈…</p>
    </div>`;
  }

  function fatalHtml() {
    return `<div class="fatal-screen"><div class="fatal-card">
      ${logoMark("xl")}
      <h1>启动遇到问题</h1>
      <p>${esc(state.bootError || "服务数据加载异常，请检查服务状态后重试。")}</p>
      <button class="btn btn-primary" type="button" data-action="retry-boot">${icon("refresh", 16)}重新加载</button>
    </div></div>`;
  }

  function renderApp() {
    const meta = VIEW_META[state.view] || VIEW_META.dashboard;
    const username = state.user?.username || "admin";
    const initial = Array.from(username)[0] || "A";
    return `<div class="shell">
      <aside class="sidebar">
        <a class="brand" href="#/dashboard" aria-label="Strmbank 概览">
          ${logoMark("")}
          <div class="brand-text"><strong>Strmbank</strong><small>${esc(siteName())} · STRM 工坊</small></div>
        </a>
        <div class="nav-label">工作台</div>
        <nav class="nav" aria-label="主导航">${navHtml()}</nav>
        <div class="sidebar-spacer"></div>
        <div class="runtime-card">
          <div class="runtime-row"><span class="pulse-dot"></span><span>生成引擎在线</span></div>
          <div class="runtime-ports"><span>后台 <b>${state.settings?.web_port || 6060}</b></span><span>网关 <b>${state.settings?.gateway_port || 6086}</b></span></div>
        </div>
        <div class="user-row">
          <div class="avatar" aria-hidden="true">${esc(initial)}</div>
          <div class="user-meta"><strong>${esc(username)}</strong><span>管理员</span></div>
          <button class="btn btn-icon btn-ghost" type="button" data-action="logout" title="退出登录" aria-label="退出登录">${icon("logout", 18)}</button>
        </div>
      </aside>
      <div class="main">
        <header class="topbar">
          <div class="page-head"><h1>${esc(meta.title)}</h1><p>${esc(meta.subtitle)}</p></div>
          <div class="topbar-actions">${topbarActionsHtml()}</div>
        </header>
        <main id="view" class="view">${viewHtml()}</main>
      </div>
    </div>`;
  }

  function viewHtml() {
    if (state.loadingView) return loadingPanelHtml("正在加载…");
    if (state.loadError) return errorPanelHtml(state.loadError);
    if (state.view === "libraries") return librariesViewHtml();
    if (state.view === "sync") return syncViewHtml();
    if (state.view === "p115") return p115ViewHtml();
    if (state.view === "runs") return runsViewHtml();
    if (state.view === "organizer") return organizerViewHtml();
    if (state.view === "notifications") return notificationsViewHtml();
    if (state.view === "settings") return settingsViewHtml();
    return dashboardViewHtml();
  }

  function loadingPanelHtml(text) {
    return `<section class="panel loading-panel"><span class="spinner"></span><p>${esc(text)}</p></section>`;
  }

  function errorPanelHtml(message) {
    return `<section class="panel error-panel">
      <span class="empty-icon">${icon("alert", 24)}</span>
      <h3>页面数据加载失败</h3>
      <p>${esc(message)}</p>
      <button class="btn btn-secondary" type="button" data-action="refresh-view">${icon("refresh", 16)}重新加载</button>
    </section>`;
  }

  function emptyStateHtml({ iconName = "film", title, text, actions = "", compact = false }) {
    return `<div class="empty-state ${compact ? "compact" : ""}">
      <span class="empty-icon">${icon(iconName, compact ? 21 : 26)}</span>
      <h3>${esc(title)}</h3>
      <p>${esc(text)}</p>
      ${actions ? `<div class="empty-actions">${actions}</div>` : ""}
    </div>`;
  }

  // ------------------------------------------------------------------ dashboard

  function statCardHtml(tone, iconName, value, label, note) {
    return `<article class="panel stat-card">
      <div class="stat-top"><span class="stat-icon ${tone}">${icon(iconName, 19)}</span>${note ? `<span class="stat-note">${esc(note)}</span>` : ""}</div>
      <div class="stat-value">${esc(value)}</div>
      <div class="stat-label">${esc(label)}</div>
    </article>`;
  }

  function greetingLabel() {
    const hour = new Date().getHours();
    if (hour < 6) return "夜深了";
    if (hour < 12) return "上午好";
    if (hour < 14) return "中午好";
    if (hour < 18) return "下午好";
    return "晚上好";
  }

  function recentRunHtml(run) {
    return `<div class="mini-run">
      <span class="mini-run-icon ${runTone(run.status)}">${runStateIcon(run.status, 16)}</span>
      <div class="mini-main">
        <div class="mini-title"><strong>${esc(run.library_name || "已删除的媒体库")}</strong><span class="badge badge-${statusMeta(run.status).tone}">${statusMeta(run.status).label}</span></div>
        <div class="mini-sub">${esc(runSummary(run))} · ${esc(relativeTime(run.started_at) || formatDateTime(run.started_at))}</div>
      </div>
    </div>`;
  }

  function dashboardViewHtml() {
    const data = state.dashboard;
    if (!data) return loadingPanelHtml("正在整理概览…");
    const stats = data.stats || {};
    const libraries = data.libraries || [];
    const runs = data.runs || [];
    const libraryList = libraries.length
      ? `<div class="mini-list">${libraries
          .map(
            (lib) => `<div class="mini-item">
              <span class="mini-icon">${icon("film", 18)}</span>
              <div class="mini-main">
                <div class="mini-title"><strong>${esc(lib.name)}</strong>${statusBadge(lib.last_status)}</div>
                <div class="mini-sub">${lib.artifact_count ?? 0} 个 STRM · ${lib.url_mode === "gateway" ? "播放网关" : "直链模式"} · ${esc(lib.last_run_at ? relativeTime(lib.last_run_at) : "尚未生成")}</div>
              </div>
              <button class="btn btn-icon btn-ghost" type="button" data-action="run-library" data-id="${lib.id}" data-dry="false" title="立即生成" aria-label="立即生成 ${esc(lib.name)}" ${lib.is_running ? "disabled" : ""}>${lib.is_running ? '<span class="spinner"></span>' : icon("play", 15)}</button>
            </div>`
          )
          .join("")}</div>`
      : emptyStateHtml({
          iconName: "film",
          title: "还没有媒体库",
          text: "先在「账号登陆」扫码登录 115，再添加一个媒体库，就能开始生成 STRM。",
          compact: true,
          actions: `<button class="btn btn-primary btn-sm" type="button" data-action="new-library">${icon("plus", 15)}新建媒体库</button>`,
        });
    const runList = runs.length
      ? `<div class="mini-runs">${runs.map(recentRunHtml).join("")}</div>`
      : emptyStateHtml({
          iconName: "pulse",
          title: "还没有任务记录",
        text: "生成媒体库后，结果会显示在这里。",
          compact: true,
        });
    return `<section class="hero panel">
        <div class="hero-copy">
          <span class="eyebrow">${esc(greetingLabel())}，${esc(state.user?.username || "管理员")}</span>
          <h2>把云端媒体，变成<span>可播放的 STRM 影栈。</span></h2>
          <p>使用已登录的 115 账号扫描网盘目录，播放时经 6086 网关实时换取下载链接。每一次生成都会留下记录。</p>
          <div class="hero-actions">
            <button class="btn btn-primary" type="button" data-action="new-library">${icon("plus", 17)}新建媒体库</button>
            <a class="btn btn-secondary" href="#/runs">查看任务记录 ${icon("arrowRight", 16)}</a>
          </div>
        </div>
        <div class="hero-art" aria-hidden="true">
          <span class="hero-frame frame-a"></span>
          <span class="hero-frame frame-b"></span>
          <span class="hero-frame frame-c"></span>
          <span class="hero-play">${icon("play", 23)}</span>
        </div>
      </section>
      <div class="stats-grid">
        ${statCardHtml("accent", "film", stats.libraries ?? 0, "媒体库", `${stats.enabled_libraries ?? 0} 个已启用`)}
        ${statCardHtml("mint", "layers", stats.artifacts ?? 0, "已生成 STRM", "当前清单")}
        ${statCardHtml("gold", "pulse", stats.runs ?? 0, "累计任务", "最多保留 500 条")}
        ${statCardHtml("blue", "sparkles", stats.running ?? 0, "正在运行", stats.running ? "后台处理中" : "引擎空闲")}
      </div>
      <div class="dash-grid">
        <section class="panel">
          <div class="panel-head">
            <div><h3>媒体库</h3><p>最近添加的媒体库与生成状态</p></div>
            <a class="text-link" href="#/libraries">全部媒体库 ${icon("arrowRight", 13)}</a>
          </div>
          <div class="panel-body">${libraryList}</div>
        </section>
        <section class="panel">
          <div class="panel-head">
          <div><h3>最近任务</h3><p>媒体库生成任务的执行结果</p></div>
            <a class="text-link" href="#/runs">查看全部 ${icon("arrowRight", 13)}</a>
          </div>
          <div class="panel-body">${runList}</div>
        </section>
      </div>`;
  }

  // ------------------------------------------------------------------ libraries

  function filteredLibraries() {
    const keyword = state.librarySearch.trim().toLowerCase();
    if (!keyword) return state.libraries;
    return state.libraries.filter((lib) => {
      return [
        lib.name,
        lib.source_type === "p115" ? "115 网盘" : "",
        lib.source_url,
        lib.source_path,
        lib.output_dir,
        lib.base_url,
      ]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(keyword));
    });
  }

  function libraryCountLabel() {
    const total = state.libraries.length;
    const shown = filteredLibraries().length;
    return shown === total ? `共 ${total} 个媒体库` : `显示 ${shown} / 共 ${total} 个`;
  }

  function libraryCardHtml(lib) {
    const running = Boolean(lib.is_running);
    const tone = lib.last_status === "failed" ? "is-danger" : lib.last_status === "partial" ? "is-warning" : "";
    const gateway = state.settings?.gateway_public_url || "";
    const sourceName =
      lib.source_type === "p115" ? "115 网盘" : lib.source_type === "webdav" ? "WebDAV" : "OpenList";
    const sourcePath = lib.source_path && lib.source_path !== "/" ? lib.source_path : "";
    const sourceLabel =
      lib.source_type === "p115"
        ? `${sourceName} · ${lib.source_path || "/"}`
        : `${sourceName} · ${lib.source_url}${sourcePath}`;
    const targetText =
      lib.url_mode === "gateway" ? `网关 ${gateway || "地址未设置"}` : lib.base_url;
    const targetTitle = lib.url_mode === "gateway" ? `${gateway || "网关地址未设置"} → ${lib.base_url}` : lib.base_url;
    const message =
      lib.last_message && !["never", "running"].includes(lib.last_status)
        ? `<div class="lib-message ${tone}">${icon(lib.last_status === "success" ? "info" : "alert", 14)}<span>${esc(lib.last_message)}</span></div>`
        : "";
    return `<article class="panel library-card ${running ? "is-running" : ""}">
      <div class="lib-head">
        <div class="lib-title">
          <span class="lib-icon">${icon("film", 20)}</span>
          <div class="lib-title-main">
            <h3 title="${esc(lib.name)}">${esc(lib.name)}</h3>
            <div class="lib-badges">
              ${statusBadge(lib.last_status)}
              <span class="badge ${lib.enabled ? "badge-success" : "badge-muted"}">${lib.enabled ? "已启用" : "已停用"}</span>
              <span class="badge badge-info">${lib.url_mode === "gateway" ? "播放网关" : "直链模式"}</span>
            </div>
          </div>
        </div>
        <div class="lib-tools">
          <button class="btn btn-sm btn-icon btn-ghost" type="button" data-action="edit-library" data-id="${lib.id}" title="编辑媒体库" aria-label="编辑 ${esc(lib.name)}" ${running ? "disabled" : ""}>${icon("pencil", 16)}</button>
          <button class="btn btn-sm btn-icon btn-ghost btn-danger-ghost" type="button" data-action="delete-library" data-id="${lib.id}" title="删除媒体库" aria-label="删除 ${esc(lib.name)}" ${running ? "disabled" : ""}>${icon("trash", 16)}</button>
        </div>
      </div>
      <div class="path-block">
        <div class="path-row"><span class="path-label">${icon("server", 13)}网盘</span><code title="${esc(sourceLabel)}">${esc(sourceLabel)}</code></div>
        <div class="path-row"><span class="path-label">${icon("arrowRight", 13)}输出</span><code title="${esc(lib.output_dir)}">${esc(lib.output_dir)}</code></div>
      </div>
      <div class="lib-target" title="${esc(targetTitle)}">
        ${icon(lib.url_mode === "gateway" ? "globe" : "link", 15)}
        <span>${esc(targetText)}</span>
      </div>
      <div class="lib-metrics">
        <div><span>STRM 文件</span><strong>${lib.artifact_count ?? 0}</strong></div>
        <div><span>自动周期</span><strong>${esc(intervalLabel(lib.interval_minutes))}</strong></div>
        <div><span>上次生成</span><strong title="${esc(formatDateTime(lib.last_run_at, true))}">${esc(lib.last_run_at ? relativeTime(lib.last_run_at) : "尚未生成")}</strong></div>
      </div>
      ${message}
      <div class="lib-actions">
        <button class="btn btn-primary btn-sm" type="button" data-action="run-library" data-id="${lib.id}" data-dry="false" ${running ? "disabled" : ""}>${running ? '<span class="spinner"></span>生成中' : `${icon("play", 14)}立即生成`}</button>
        <span class="spacer"></span>
        <button class="btn btn-ghost btn-sm" type="button" data-action="edit-library" data-id="${lib.id}" ${running ? "disabled" : ""}>${icon("pencil", 14)}编辑</button>
      </div>
    </article>`;
  }

  function libraryGridHtml() {
    if (!state.libraries.length) {
      return `<section class="panel empty-state">
        <span class="empty-icon">${icon("film", 26)}</span>
        <h3>从第一个媒体库开始</h3>
        <p>填写 115 来源路径，影栈会使用已登录的 115 账号直接扫描网盘并生成 STRM。</p>
        <div class="empty-actions"><button class="btn btn-primary" type="button" data-action="new-library">${icon("plus", 16)}新建媒体库</button></div>
      </section>`;
    }
    const list = filteredLibraries();
    if (!list.length) {
      return `<section class="panel empty-state">
        <span class="empty-icon">${icon("search", 25)}</span>
        <h3>没有匹配的媒体库</h3>
        <p>换一个关键词试试，或清除搜索条件。</p>
        <div class="empty-actions"><button class="btn btn-secondary" type="button" data-action="clear-library-search">清除搜索</button></div>
      </section>`;
    }
    return list.map(libraryCardHtml).join("");
  }

  function librariesViewHtml() {
    return `<div class="section-toolbar">
        <div class="search-box">
          ${icon("search", 17)}
          <input id="library-search" type="search" value="${esc(state.librarySearch)}" placeholder="搜索名称、来源或地址" aria-label="搜索媒体库" autocomplete="off">
        </div>
        <span class="section-count" id="library-count">${esc(libraryCountLabel())}</span>
      </div>
      <div id="library-grid" class="library-grid">${libraryGridHtml()}</div>`;
  }

  function refreshLibraryResultsDom() {
    const grid = document.getElementById("library-grid");
    const count = document.getElementById("library-count");
    if (grid) grid.innerHTML = libraryGridHtml();
    if (count) count.textContent = libraryCountLabel();
  }

  // ------------------------------------------------------------------ media sync

  function extensionTokens(raw) {
    return Array.from(
      new Set(
        String(raw || "")
          .split(/[\s,;，；]+/)
          .map((token) => token.trim().replace(/^\.+/, "").toLowerCase())
          .filter(Boolean)
      )
    );
  }

  function tagChipHtml(token) {
    return `<span class="tag-chip" data-value="${esc(token)}">${esc(token)}<button type="button" data-action="remove-tag" data-value="${esc(token)}" aria-label="移除 ${esc(token)}">${icon("x", 12)}</button></span>`;
  }

  function tagEditorHtml(name, label, raw) {
    const tokens = extensionTokens(raw);
    return `<div class="tag-editor" data-tag-editor="${esc(name)}">
      <div class="tag-chips">
        ${tokens.map(tagChipHtml).join("")}
        <input class="tag-entry" type="text" placeholder="输入后缀后回车" aria-label="添加${esc(label)}" autocomplete="off" spellcheck="false">
      </div>
      <input type="hidden" name="${esc(name)}" value="${esc(tokens.map((token) => `.${token}`).join(","))}">
    </div>`;
  }

  function normalizeTagToken(raw) {
    const value = String(raw || "").trim().replace(/^\.+/, "").toLowerCase();
    if (!value) return "";
    return /^[a-z0-9]{1,12}$/.test(value) ? value : null;
  }

  function tagEditorTokens(editor) {
    return Array.from(editor.querySelectorAll(".tag-chip")).map((chip) => chip.dataset.value || "");
  }

  function syncTagEditor(editor) {
    const hidden = editor.querySelector('input[type="hidden"]');
    if (hidden) {
      hidden.value = tagEditorTokens(editor)
        .filter(Boolean)
        .map((token) => `.${token}`)
        .join(",");
    }
  }

  function addTagTokens(editor, raw) {
    if (!editor) return;
    const entry = editor.querySelector(".tag-entry");
    const rawTokens = String(raw || "")
      .split(/[\s,;，；]+/)
      .filter(Boolean);
    if (!rawTokens.length) {
      if (entry) entry.value = "";
      return;
    }
    const existing = tagEditorTokens(editor);
    const invalid = [];
    for (const rawToken of rawTokens) {
      const token = normalizeTagToken(rawToken);
      if (!token) {
        invalid.push(rawToken);
        continue;
      }
      if (existing.includes(token)) continue;
      existing.push(token);
      const holder = document.createElement("span");
      holder.innerHTML = tagChipHtml(token);
      const chip = holder.firstElementChild;
      const chips = editor.querySelector(".tag-chips");
      if (chips && chip) chips.insertBefore(chip, entry || null);
    }
    if (invalid.length) {
      showToast(`文件后缀格式有误：${invalid.join("、")}`, "warning");
    }
    if (entry) entry.value = "";
    syncTagEditor(editor);
  }

  function syncConfigFormHtml(config, { running, p115Ready }) {
    const saveDisabled = running;
    const startDisabled = running || !p115Ready;
    return `<form id="sync-config-form" novalidate>
      <div class="form-error" id="sync-form-error" role="alert" hidden></div>
      <div class="form-stack">
        <div class="form-grid two">
          <div class="field">
            <label for="sync-source-path">115 来源路径</label>
            <div class="path-input-row">
              <input id="sync-source-path" name="source_path" type="text" value="${esc(config.source_path || "/")}" placeholder="/电影" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="p115" data-target="sync-source-path">${icon("folder", 15)}<span>浏览</span></button>
            </div>
            <span class="help">填写 115 网盘内要同步的目录，从根目录开始的完整路径；根目录填 <code>/</code>。</span>
          </div>
          <div class="field">
            <label for="sync-output-dir">本地媒体目录</label>
            <div class="path-input-row">
              <input id="sync-output-dir" name="output_dir" type="text" value="${esc(config.output_dir || "")}" placeholder="/media" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="local" data-target="sync-output-dir">${icon("folder", 15)}<span>浏览</span></button>
            </div>
            <span class="help">可选择容器内任意可写目录，默认 <code>/media</code>；同步的 STRM 与媒体文件会写到这里。</span>
          </div>
        </div>
        <div class="form-grid two">
          <div class="field">
            <label>视频文件后缀</label>
            ${tagEditorHtml("extensions", "视频文件后缀", config.extensions || "")}
            <span class="help">输入后缀后按回车添加，点 × 移除；匹配的视频生成 <code>.strm</code>。</span>
          </div>
          <div class="field">
            <label>媒体图片后缀</label>
            ${tagEditorHtml("image_extensions", "媒体图片后缀", config.image_extensions || "")}
            <span class="help">输入后缀后按回车添加，点 × 移除；留空表示不同步图片。</span>
          </div>
        </div>
        <div class="field">
          <label>数据文件后缀</label>
          ${tagEditorHtml("data_extensions", "数据文件后缀", config.data_extensions || "")}
          <span class="help">输入后缀后按回车添加，点 × 移除；字幕、NFO 等数据文件在媒体同步时下载到本地，留空表示不同步数据文件。三类后缀请保持互不重复。</span>
        </div>
        <div class="sync-form-actions">
          <button class="btn btn-secondary" type="button" data-action="save-sync-config" ${saveDisabled ? "disabled" : ""}>${icon("save", 16)}保存设置</button>
          <button class="btn btn-primary" type="button" data-action="start-sync-run" data-mode="full" ${startDisabled ? "disabled" : ""}>${icon("play", 16)}开始全量同步</button>
        </div>
        <span class="help">修改来源路径、本地媒体目录或后缀并保存后，需要重新执行一次全量同步；定时增量同步会在全量同步成功后可用。</span>
      </div>
    </form>`;
  }

  const DIRECTORY_PAGE_SIZE = 200;
  const DIRECTORY_CACHE_TTL = 30000;
  const directoryCache = new Map();
  let directoryLoadToken = 0;

  function directoryCacheKey(kind, path, cid) {
    return `${kind}|${cid === undefined || cid === null ? "" : cid}|${path || ""}`;
  }

  function getCachedDirectory(kind, path, cid) {
    const key = directoryCacheKey(kind, path, cid);
    const entry = directoryCache.get(key);
    if (!entry) return null;
    if (Date.now() - entry.at > DIRECTORY_CACHE_TTL) {
      directoryCache.delete(key);
      return null;
    }
    return entry.data;
  }

  function setCachedDirectory(kind, path, cid, data) {
    if (!data || !Array.isArray(data.directories)) return;
    const at = Date.now();
    const keys = new Set([directoryCacheKey(kind, path, cid)]);
    keys.add(directoryCacheKey(kind, path, ""));
    if (data.path !== undefined && data.cid !== undefined) {
      keys.add(directoryCacheKey(kind, data.path, data.cid));
      keys.add(directoryCacheKey(kind, data.path, ""));
    }
    for (const key of keys) {
      directoryCache.delete(key);
      directoryCache.set(key, { at, data });
    }
    while (directoryCache.size > 80) {
      const oldest = directoryCache.keys().next().value;
      if (oldest === undefined) break;
      directoryCache.delete(oldest);
    }
  }

  function filteredDirectories(modal) {
    const directories = Array.isArray(modal.directories) ? modal.directories : [];
    const filter = String(modal.filter || "").trim().toLowerCase();
    if (!filter) return directories;
    return directories.filter((item) =>
      String(item.name || "").toLowerCase().includes(filter)
    );
  }

  function directorySummaryText(modal) {
    if (modal.loading) return "正在加载";
    const all = Array.isArray(modal.directories) ? modal.directories : [];
    const filtered = filteredDirectories(modal);
    if (String(modal.filter || "").trim()) {
      return `匹配 ${filtered.length} / 共 ${all.length} 个子文件夹`;
    }
    const counts = modal.entry_counts || {};
    const parts = [`共 ${all.length} 个子文件夹`];
    if (Number(counts.files) > 0) parts.push(`${Number(counts.files)} 个文件`);
    if (Number(counts.blocked_links) > 0) {
      parts.push(`${Number(counts.blocked_links)} 个软链接未显示`);
    }
    if (Number(counts.unreadable) > 0) {
      parts.push(`${Number(counts.unreadable)} 个条目权限不足`);
    }
    return parts.join(" · ");
  }

  function directoryRowsHtml(modal) {
    if (modal.loading) {
      return `<div class="dir-loading"><span class="spinner"></span>正在加载目录…</div>`;
    }
    const parentRow = modal.parent
      ? `<button type="button" class="dir-row dir-row-parent" data-action="browse-dir-parent">${icon("arrowRight", 16, "dir-back-icon")}<span class="dir-name">返回上级</span></button>`
      : "";
    const directories = filteredDirectories(modal);
    if (!directories.length) {
      const counts = modal.entry_counts || {};
      let message;
      if (String(modal.filter || "").trim()) {
        message = "没有匹配的子文件夹";
      } else if (Number(counts.files) > 0) {
        message = `此目录下没有子文件夹（发现 ${Number(counts.files)} 个文件）`;
      } else {
        message = "此目录下没有子文件夹";
      }
      if (!String(modal.filter || "").trim()) {
        const extras = [];
        if (Number(counts.blocked_links) > 0) {
          extras.push(`${Number(counts.blocked_links)} 个软链接指向媒体根目录外，未显示`);
        }
        if (Number(counts.unreadable) > 0) {
          extras.push(`${Number(counts.unreadable)} 个条目因权限不足未读取`);
        }
        if (extras.length) message += `；${extras.join("；")}`;
      }
      return `${parentRow}<div class="dir-empty">${esc(message)}</div>`;
    }
    const limit = Math.max(
      DIRECTORY_PAGE_SIZE,
      Number(modal.visibleCount) || DIRECTORY_PAGE_SIZE
    );
    const visible = directories.slice(0, limit);
    const rows = visible
      .map(
        (directory) =>
          `<button type="button" class="dir-row" data-action="browse-dir-open" data-path="${esc(directory.path)}" data-cid="${esc(directory.cid ?? "")}">${icon("folder", 16)}<span class="dir-name">${esc(directory.name)}</span>${icon("chevronRight", 14)}</button>`
      )
      .join("");
    const more =
      directories.length > visible.length
        ? `<button type="button" class="dir-row dir-more" data-action="browse-dir-more">显示更多（剩余 ${directories.length - visible.length} 个）</button>`
        : "";
    return `${parentRow}${rows}${more}`;
  }

  function directoryBrowserModalHtml(modal) {
    const isP115 = modal.kind === "p115";
    const loading = Boolean(modal.loading);
    const subtitle = isP115
      ? "点击文件夹进入子目录，选择当前目录作为设置值"
      : "显示容器内全部本地目录；可浏览根目录、媒体目录和配置目录";
    return `<div class="modal modal-lg dir-browser-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader(isP115 ? "115 DIRECTORIES" : "LOCAL DIRECTORIES", isP115 ? "浏览 115 目录" : "浏览本地媒体目录", subtitle)}
      <div class="modal-body">
        <div class="dir-current"><span>${isP115 ? "当前目录" : "当前目录（容器内）"}</span><code>${esc(modal.path || "/")}</code></div>
        <div class="dir-toolbar">
          <input id="dir-filter" class="dir-filter" type="search" placeholder="搜索当前目录" value="${esc(modal.filter || "")}" autocomplete="off" ${loading ? "disabled" : ""}>
          <span class="dir-summary" id="dir-summary">${esc(directorySummaryText(modal))}</span>
          <button class="btn btn-secondary btn-sm dir-refresh" type="button" data-action="browse-dir-refresh" ${loading ? "disabled" : ""}>${icon("refresh", 14)}刷新</button>
        </div>
        <div class="dir-list" id="dir-list">${directoryRowsHtml(modal)}</div>
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-action="close-modal">取消</button>
        <button class="btn btn-primary" type="button" data-action="choose-directory" data-autofocus ${loading ? "disabled" : ""}>${icon("check", 16)}选择当前目录</button>
      </div>
    </div>`;
  }

  function updateDirectoryList({ keepScroll = false } = {}) {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser") return;
    const list = document.getElementById("dir-list");
    if (!list) return;
    const scrollTop = keepScroll ? list.scrollTop : 0;
    list.innerHTML = directoryRowsHtml(modal);
    const summary = document.getElementById("dir-summary");
    if (summary) summary.textContent = directorySummaryText(modal);
    list.scrollTop = keepScroll ? scrollTop : 0;
  }

  function loadMoreDirectories() {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser" || modal.loading) return;
    modal.visibleCount =
      (Number(modal.visibleCount) || DIRECTORY_PAGE_SIZE) + DIRECTORY_PAGE_SIZE;
    updateDirectoryList({ keepScroll: true });
  }

  async function refreshDirectoryBrowser() {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser" || modal.loading) return;
    const targetPath = modal.path || "";
    const targetCid =
      modal.cid === undefined || modal.cid === null ? "" : String(modal.cid);
    const token = ++directoryLoadToken;
    directoryCache.clear();
    state.modal = { ...modal, loading: true };
    renderModal();
    const params = new URLSearchParams();
    params.set("path", targetPath);
    if (modal.kind === "p115" && targetCid) params.set("cid", targetCid);
    if (modal.kind === "p115") params.set("refresh", "1");
    try {
      const data = await api(`/api/browse/${modal.kind}?${params.toString()}`);
      if (
        token !== directoryLoadToken ||
        !state.modal ||
        state.modal.type !== "directory-browser" ||
        state.modal.targetField !== modal.targetField
      ) {
        return;
      }
      setCachedDirectory(modal.kind, targetPath, targetCid, data);
      state.modal = {
        ...modal,
        ...data,
        loading: false,
        stack: Array.isArray(modal.stack) ? modal.stack : [],
        filter: "",
        visibleCount: DIRECTORY_PAGE_SIZE,
      };
      renderModal();
    } catch (error) {
      if (token === directoryLoadToken) {
        state.modal = { ...modal, loading: false };
        renderModal();
      }
      showToast(error.message, "error");
    }
  }

  function showDirectoryData(modal, data, { parent = false } = {}) {
    if (modal.kind !== "p115") {
      state.modal = {
        ...modal,
        ...data,
        loading: false,
        stack: [],
        filter: "",
        visibleCount: DIRECTORY_PAGE_SIZE,
      };
      renderModal();
      return;
    }
    let stack = Array.isArray(modal.stack) ? [...modal.stack] : [];
    let parentPath;
    let parentCid;
    if (parent) {
      if (stack.length) {
        stack.pop();
        const above = stack[stack.length - 1];
        parentPath = above ? above.path : null;
        parentCid = above ? above.cid : null;
      } else {
        parentPath = data.parent;
        parentCid = null;
      }
    } else {
      stack.push({
        path: modal.path,
        cid: modal.cid,
        data: {
          path: modal.path,
          cid: modal.cid,
          parent: modal.parent,
          directories: Array.isArray(modal.directories) ? modal.directories : [],
        },
      });
      parentPath = modal.path;
      parentCid = modal.cid;
    }
    state.modal = {
      ...modal,
      ...data,
      loading: false,
      parent: parentPath,
      parentCid,
      stack,
      filter: "",
      visibleCount: DIRECTORY_PAGE_SIZE,
    };
    renderModal();
  }

  async function openDirectoryBrowser(button) {
    const kind = button.dataset.kind === "p115" ? "p115" : "local";
    const targetField = button.dataset.target || "";
    const input = document.getElementById(targetField);
    if (!input) return;
    const initial = input.value.trim();
    const requestedPath = kind === "local" ? "/" : initial;
    const cached = getCachedDirectory(kind, requestedPath, "");
    if (cached) {
      directoryLoadToken += 1;
      openModal({
        type: "directory-browser",
        kind,
        targetField,
        loading: false,
        stack: [],
        filter: "",
        visibleCount: DIRECTORY_PAGE_SIZE,
        ...cached,
      });
      return;
    }
    const token = ++directoryLoadToken;
    setButtonBusy(button, true, "加载中…");
    openModal({
      type: "directory-browser",
      kind,
      targetField,
      loading: true,
      path: requestedPath || "/",
      directories: [],
      parent: null,
      stack: [],
      filter: "",
      visibleCount: DIRECTORY_PAGE_SIZE,
    });
    try {
      let data;
      try {
        data = await api(
          `/api/browse/${kind}?path=${encodeURIComponent(requestedPath)}`
        );
      } catch (firstError) {
        if (kind === "p115" && initial && initial !== "/") {
          data = await api("/api/browse/p115?path=%2F");
          showToast("原 115 路径不可用，已打开 115 根目录", "warning");
        } else if (kind === "local") {
          data = await api("/api/browse/local?path=");
          showToast("根目录读取受限，已打开媒体根目录", "warning");
        } else {
          throw firstError;
        }
      }
      if (
        token !== directoryLoadToken ||
        !state.modal ||
        state.modal.type !== "directory-browser" ||
        state.modal.targetField !== targetField
      ) {
        return;
      }
      setCachedDirectory(kind, requestedPath, "", data);
      state.modal = {
        ...state.modal,
        ...data,
        loading: false,
        stack: [],
        filter: "",
        visibleCount: DIRECTORY_PAGE_SIZE,
      };
      renderModal();
    } catch (error) {
      if (
        token === directoryLoadToken &&
        state.modal &&
        state.modal.type === "directory-browser" &&
        state.modal.targetField === targetField
      ) {
        closeModal();
      }
      showToast(error.message, "error");
    } finally {
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function loadDirectoryPosition(path, cid, { parent = false } = {}) {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser") return;
    if (parent && modal.kind === "p115") {
      const stack = Array.isArray(modal.stack) ? [...modal.stack] : [];
      if (stack.length) {
        const entry = stack.pop();
        if (entry && entry.data) {
          directoryLoadToken += 1;
          const above = stack[stack.length - 1];
          state.modal = {
            ...modal,
            ...entry.data,
            loading: false,
            stack,
            parent: entry.data.parent ?? null,
            parentCid: above ? above.cid : null,
            filter: "",
            visibleCount: DIRECTORY_PAGE_SIZE,
          };
          renderModal();
          return;
        }
      }
    }
    const targetPath = path || "";
    const targetCid = cid === undefined || cid === null ? "" : String(cid);
    const cached = getCachedDirectory(modal.kind, targetPath, targetCid);
    if (cached) {
      directoryLoadToken += 1;
      showDirectoryData(modal, cached, { parent });
      return;
    }
    const token = ++directoryLoadToken;
    const previous = modal;
    state.modal = { ...modal, loading: true };
    renderModal();
    const params = new URLSearchParams();
    params.set("path", targetPath);
    if (targetCid) params.set("cid", targetCid);
    try {
      const data = await api(`/api/browse/${modal.kind}?${params.toString()}`);
      if (
        token !== directoryLoadToken ||
        !state.modal ||
        state.modal.type !== "directory-browser" ||
        state.modal.targetField !== modal.targetField
      ) {
        return;
      }
      setCachedDirectory(modal.kind, targetPath, targetCid, data);
      showDirectoryData(previous, data, { parent });
    } catch (error) {
      if (token === directoryLoadToken) {
        state.modal = { ...previous, loading: false };
        renderModal();
      }
      showToast(error.message, "error");
    }
  }

  async function browseDirectoryParent() {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser" || !modal.parent) return;
    if (
      modal.kind === "p115" &&
      modal.parentCid !== undefined &&
      modal.parentCid !== null &&
      modal.parentCid !== ""
    ) {
      await loadDirectoryPosition(modal.parent, modal.parentCid, { parent: true });
      return;
    }
    await loadDirectoryPosition(modal.parent, null, { parent: true });
  }

  function chooseCurrentDirectory() {
    const modal = state.modal;
    if (!modal || modal.type !== "directory-browser") return;
    const input = document.getElementById(modal.targetField);
    if (input) {
      input.value = modal.path || "";
      input.focus();
    }
    closeModal();
  }

  let cronPreviewTimer = null;

  function cronNextRunsHtml(runs) {
    if (!Array.isArray(runs) || !runs.length) {
      return '<li class="cron-next-empty">填写 Cron 后显示未来 5 次运行时间</li>';
    }
    return runs
      .map(
        (run, index) =>
          `<li><span class="cron-next-index">${index + 1}</span><time>${esc(formatDateTime(run))}</time></li>`
      )
      .join("");
  }

  async function refreshCronPreview() {
    const input = document.getElementById("sync-cron");
    if (!input) return;
    const expression = input.value.trim();
    const errorEl = document.getElementById("cron-preview-error");
    const list = document.getElementById("cron-next-list");
    if (!list) return;
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!expression) {
      list.innerHTML = cronNextRunsHtml([]);
      return;
    }
    try {
      const data = await api(
        `/api/sync/cron/preview?expression=${encodeURIComponent(expression)}`
      );
      const current = document.getElementById("sync-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsHtml(data.next_runs || []);
    } catch (error) {
      const current = document.getElementById("sync-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsHtml([]);
      if (errorEl) {
        errorEl.textContent = error.message || "Cron 表达式格式有误";
        errorEl.hidden = false;
      }
    }
  }

  function applyCronExpression(expression) {
    const input = document.getElementById("sync-cron");
    if (!input) return;
    input.value = expression;
    if (cronPreviewTimer) {
      window.clearTimeout(cronPreviewTimer);
      cronPreviewTimer = null;
    }
    refreshCronPreview();
  }

  function applyCronDaily() {
    const input = document.getElementById("cron-daily-time");
    const raw = input ? input.value.trim() : "";
    const match = /^(\d{1,2}):(\d{2})$/.exec(raw);
    if (!match) {
      showToast("请选择每天执行时间", "warning");
      return;
    }
    const hour = Number(match[1]);
    const minute = Number(match[2]);
    if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
      showToast("时间格式有误", "warning");
      return;
    }
    applyCronExpression(`${minute} ${hour} * * *`);
  }

  function applyCronInterval() {
    const input = document.getElementById("cron-interval");
    const value = Number(input ? input.value : "");
    if (!Number.isInteger(value) || value < 1 || value > 60 || 60 % value !== 0) {
      showToast(
        "每 N 分钟请输入 60 的约数：1、2、3、4、5、6、10、12、15、20、30、60",
        "warning"
      );
      return;
    }
    applyCronExpression(value === 60 ? "0 * * * *" : `*/${value} * * * *`);
  }

  function syncViewHtml() {
    const data = state.sync || {};
    const config = data.config || {};
    const tab = state.syncTab === "incremental" ? "incremental" : "full";
    const incremental = tab === "incremental";
    const running = Boolean(data.active_run_id);
    const p115Ready = Boolean(data.p115_logged_in);
    const intro = incremental
      ? "填写 Cron 表达式后，调度器会按计划自动执行增量同步，从上次成功同步的位置继续读取 115 生活日志。"
      : "直接读取 115 网盘的生活操作日志，按设置的来源路径生成 STRM 与媒体文件；不需要选择媒体库，也不依赖 WebDAV 或 OpenList。";
    const content = incremental
      ? `<section class="panel sync-config-panel sync-single-panel">
          <div class="sync-panel-heading">
            <div><span class="eyebrow">INCREMENTAL SYNC</span><h3>Cron 定时更新</h3><p>填写标准 5 位 Cron 表达式：分 时 日 月 周。保存后由后台调度器自动执行增量同步；首次启用前需要先在「全量同步」完成一次成功同步。</p></div>
          </div>
          <div class="form-error" id="sync-cron-error" role="alert" hidden></div>
          <div class="form-stack">
            <div class="field">
              <label for="sync-cron">Cron 表达式</label>
              <input id="sync-cron" type="text" value="${esc(config.cron_expression || "")}" placeholder="0 3 * * *" spellcheck="false" autocomplete="off">
              <span class="help">例如 <code>*/30 * * * *</code> 表示每 30 分钟，<code>0 3 * * *</code> 表示每天 03:00；留空表示关闭定时增量同步。使用容器本地时区。</span>
            </div>
            <div class="cron-preview">
              <div class="cron-preview-head">${icon("clock", 15)}<span>未来 5 次运行时间</span><small>浏览器本地时区</small></div>
              <div class="form-error" id="cron-preview-error" role="alert" hidden></div>
              <ol class="cron-next-list" id="cron-next-list">${cronNextRunsHtml(data.cron_next_runs || [])}</ol>
            </div>
            <div class="cron-builder-grid">
              <div class="cron-builder-card">
                <div class="cron-builder-head"><strong>每天固定时间</strong><small>选择每天执行的时间</small></div>
                <div class="cron-builder-row">
                  <input id="cron-daily-time" type="time" value="03:00" aria-label="每天执行时间">
                  <button class="btn btn-secondary btn-sm" type="button" data-action="apply-cron-daily">应用</button>
                </div>
              </div>
              <div class="cron-builder-card">
                <div class="cron-builder-head"><strong>每 N 分钟</strong><small>输入 60 的约数</small></div>
                <div class="cron-builder-row">
                  <input id="cron-interval" type="number" min="1" max="60" step="1" value="30" inputmode="numeric" aria-label="每 N 分钟">
                  <span class="cron-unit">分钟</span>
                  <button class="btn btn-secondary btn-sm" type="button" data-action="apply-cron-interval">应用</button>
                </div>
              </div>
            </div>
            <div class="cron-presets">
              <span class="cron-presets-label">快捷方式</span>
              <button type="button" class="cron-preset" data-action="apply-cron-preset" data-cron="0 * * * *">每小时整点</button>
              <button type="button" class="cron-preset" data-action="apply-cron-preset" data-cron="*/30 * * * *">每 30 分钟</button>
              <button type="button" class="cron-preset" data-action="apply-cron-preset" data-cron="0 3 * * *">每天 03:00</button>
              <button type="button" class="cron-preset" data-action="apply-cron-preset" data-cron="0 3 * * 1">每周一 03:00</button>
              <button type="button" class="cron-preset" data-action="apply-cron-preset" data-cron="0 3 1 * *">每月 1 日 03:00</button>
            </div>
            <span class="help">快捷方式只会填入 Cron 表达式，点击「保存定时设置」后生效。</span>
            ${
              config.saved
                ? ""
                : `<div class="inline-note spaced">${icon("info", 15)}<span>请先在「全量同步」页签保存同步设置，并完成一次全量同步。</span></div>`
            }
            <div class="sync-form-actions">
              <button class="btn btn-primary" type="button" data-action="save-sync-cron" ${running || !config.saved ? "disabled" : ""}>${icon("save", 16)}保存定时设置</button>
            </div>
          </div>
        </section>`
      : `<section class="panel sync-config-panel sync-single-panel">
          <div class="sync-panel-heading">
            <div><span class="eyebrow">FULL SYNC</span><h3>115 网盘同步设置</h3><p>保存后直接读取 115 网盘生活日志并生成媒体文件，不需要先创建或选择媒体库。</p></div>
          </div>
          ${syncConfigFormHtml(config, { running, p115Ready })}
        </section>`;
    return `<section class="sync-hero panel">
        <div class="sync-hero-copy">
          <span class="eyebrow">115 MEDIA SYNC</span>
          <h2>直接用 115 生活日志，整理媒体库</h2>
          <p>${esc(intro)}</p>
        </div>
        ${running ? `<div class="sync-running-pill"><span class="spinner"></span>同步任务运行中</div>` : ""}
      </section>
      <div class="sync-tabbar" role="tablist" aria-label="媒体同步模式">
        <button class="sync-tab ${!incremental ? "active" : ""}" type="button" role="tab" aria-selected="${!incremental}" data-action="switch-sync-tab" data-tab="full">${icon("play", 15)}<span><strong>全量同步</strong><small>配置 115 来源并读取全部生活日志</small></span></button>
        <button class="sync-tab ${incremental ? "active" : ""}" type="button" role="tab" aria-selected="${incremental}" data-action="switch-sync-tab" data-tab="incremental">${icon("refresh", 15)}<span><strong>增量同步</strong><small>填写 Cron 定时更新</small></span></button>
      </div>
      ${
        p115Ready
          ? ""
          : `<div class="inline-note spaced">${icon("info", 15)}<span>当前尚未登录 115 账号，请先到「账号登陆」完成扫码登录。</span></div>`
      }
      <div class="inline-note spaced">${icon("info", 15)}<span>请先在 115 App 的「最近操作」中开启最近记录。视频会生成指向 6086 网关的 STRM，媒体图片与数据文件会下载到本地媒体目录。</span></div>
      ${content}`;
  }


  async function saveSyncConfig({ showSuccess = true, rerender = true } = {}) {
    const form = document.getElementById("sync-config-form");
    if (!form) return null;
    const errorEl = document.getElementById("sync-form-error");
    const setError = (message) => {
      if (!errorEl) {
        showToast(message, "error");
        return;
      }
      errorEl.textContent = message;
      errorEl.hidden = false;
    };
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    form.querySelectorAll(".tag-editor").forEach((editor) => {
      const entry = editor.querySelector(".tag-entry");
      if (entry && entry.value.trim()) addTagTokens(editor, entry.value);
    });
    const payload = {
      source_path: form.elements.source_path.value.trim(),
      output_dir: form.elements.output_dir.value.trim(),
      extensions: form.elements.extensions.value.trim(),
      image_extensions: form.elements.image_extensions.value.trim(),
      data_extensions: form.elements.data_extensions.value.trim(),
    };
    if (!payload.source_path) {
      setError("请填写 115 来源路径");
      return null;
    }
    if (!payload.output_dir) {
      setError("请填写本地媒体目录");
      return null;
    }
    const saveButton = form.querySelector('[data-action="save-sync-config"]');
    const startButton = form.querySelector('[data-action="start-sync-run"]');
    const startWasDisabled = startButton ? startButton.disabled : true;
    if (saveButton) setButtonBusy(saveButton, true, "保存中…");
    if (startButton) startButton.disabled = true;
    try {
      const data = await api("/api/sync/config", { method: "PUT", body: payload });
      state.sync = data;
      if (showSuccess) showToast("媒体同步设置已保存", "success");
      if (rerender) render();
      return data;
    } catch (error) {
      setError(error.message || "媒体同步设置保存失败");
      return null;
    } finally {
      if (saveButton) setButtonBusy(saveButton, false);
      if (startButton && document.body.contains(startButton)) startButton.disabled = startWasDisabled;
    }
  }

  async function startSyncRun(button) {
    const mode = button.dataset.mode === "incremental" ? "incremental" : "full";
    if (mode === "full") {
      const saved = await saveSyncConfig({ showSuccess: false, rerender: false });
      if (!saved) return;
    }
    setButtonBusy(button, true, "启动中…");
    try {
      const result = await api("/api/sync/run", {
        method: "POST",
        body: { mode },
      });
      if (state.sync) state.sync.active_run_id = result.run_id;
      watchRun(result.run_id);
      showToast(
        `115 媒体同步${mode === "full" ? "全量同步" : "增量同步"}已开始`,
        "info"
      );
      render();
    } catch (error) {
      showToast(error.message, "error");
      setButtonBusy(button, false);
    }
  }

  async function saveSyncCron() {
    const input = document.getElementById("sync-cron");
    if (!input) return;
    const expression = input.value.trim();
    const errorEl = document.getElementById("sync-cron-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    const button = document.querySelector('[data-action="save-sync-cron"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const data = await api("/api/sync/cron", {
        method: "PUT",
        body: { cron_expression: expression },
      });
      state.sync = data;
      showToast(
        expression ? "定时增量更新已保存" : "定时增量同步已关闭",
        "success"
      );
      render();
    } catch (error) {
      const message = error.message || "定时设置保存失败";
      if (errorEl) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      } else {
        showToast(message, "error");
      }
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  // ------------------------------------------------------------------ runs

  function runRowHtml(run) {
    return `<div class="run-row">
      <div class="run-name">
        <span class="run-state-icon ${runTone(run.status)}">${runStateIcon(run.status, 16)}</span>
        <div><strong title="${esc(run.library_name)}">${esc(run.library_name || "已删除的媒体库")}</strong><small>#${run.id} · ${esc(triggerLabel(run.trigger))}</small></div>
      </div>
      <div>${statusBadge(run.status)}</div>
      <div class="run-time"><span>${esc(formatShort(run.started_at))}</span><small>${esc(durationLabel(run))}</small></div>
      <div class="run-result" title="${esc(runSummary(run))}">${esc(runSummary(run))}</div>
      <div><span class="badge ${run.dry_run ? "badge-muted" : "badge-accent"}">${esc(modeBadgeLabel(run))}</span></div>
      <div class="run-action"><button class="btn btn-ghost btn-sm" type="button" data-action="view-run" data-id="${run.id}">详情 ${icon("chevronRight", 13)}</button></div>
    </div>`;
  }

  function runsViewHtml() {
    if (!state.runs.length) {
      return `<section class="panel">${emptyStateHtml({
        iconName: "pulse",
        title: "还没有任务记录",
        text: "前往媒体库点击「立即生成」，执行结果会出现在这里。",
        actions: `<a class="btn btn-primary" href="#/libraries">${icon("film", 16)}前往媒体库</a>`,
      })}</section>`;
    }
    return `<div class="section-toolbar">
        <span class="section-count">最近 ${state.runs.length} 条任务记录 · 自动生成与手动触发都会保留在这里</span>
      </div>
      <section class="panel run-panel">
        <div class="run-table">
          <div class="run-head"><span>媒体库</span><span>状态</span><span>时间</span><span>生成结果</span><span>方式</span><span></span></div>
          ${state.runs.map(runRowHtml).join("")}
        </div>
      </section>`;
  }

  // ------------------------------------------------------------------ settings

  function pathItemHtml(iconName, label, path, badge) {
    return `<div class="path-item">
      <span class="path-item-icon">${icon(iconName, 17)}</span>
      <div class="path-item-main">
        <span class="path-item-title">${esc(label)}<span class="badge badge-muted">${esc(badge)}</span></span>
        <code>${esc(path)}</code>
      </div>
    </div>`;
  }

  function strmExampleUrl(domain, format, keepExt) {
    const base = String(domain || "").trim().replace(/\/+$/, "");
    if (!base) return "";
    const pickcode = "abchrb6gnrw0hhh80";
    const id = `${pickcode}${keepExt === "true" ? ".mkv" : ""}`;
    if (format === "pick_code") return `${base}/d/${id}`;
    return `${base}/d/${id}?/钢铁侠.2008.1080p.BluRay.X264.DTS-TnT.mkv`;
  }

  function settingsViewHtml() {
    const settings = state.settings;
    if (!settings) return loadingPanelHtml("正在加载设置…");
    const tabs = [
      ["tmdb", "sparkles", "TMDB"],
      ["metatube", "film", "MetaTube"],
      ["proxy", "globe", "项目代理"],
      ["strm", "link", "STRM"],
      ["emby", "server", "Emby"],
      ["admin", "shield", "管理员"],
    ];
    const knownTabs = tabs.map(([key]) => key);
    const tab = knownTabs.includes(state.settingsTab) ? state.settingsTab : "tmdb";
    const tabsHtml = tabs
      .map(
        ([key, iconName, label]) =>
          `<button class="sync-tab settings-tab ${tab === key ? "active" : ""}" type="button" role="tab" aria-selected="${tab === key}" data-action="switch-settings-tab" data-tab="${key}">${icon(iconName, 16)}<span><strong>${esc(label)}</strong></span></button>`
      )
      .join("");
    const languageValue = settings.tmdb_language || "zh-CN";
    const languages = [
      ["zh-CN", "简体中文"],
      ["zh-TW", "繁體中文"],
      ["zh-HK", "繁體中文（香港）"],
      ["en-US", "English"],
      ["ja-JP", "日本語"],
      ["ko-KR", "한국어"],
    ];
    if (!languages.some(([value]) => value === languageValue)) {
      languages.push([languageValue, languageValue]);
    }
    const languageOptions = languages
      .map(
        ([value, label]) =>
          `<option value="${esc(value)}" ${value === languageValue ? "selected" : ""}>${esc(label)}</option>`
      )
      .join("");
    const strmFormat = settings.strm_format || "pick_code_name";
    const strmKeepExt = settings.strm_keep_ext || "true";
    const strmExist = settings.strm_exist || "overwrite";
    const strmExample = strmExampleUrl(
      settings.gateway_public_url || "",
      strmFormat,
      strmKeepExt
    );
    const username = settings.admin_username || state.user?.username || "admin";
    let content = "";

    if (tab === "tmdb") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("sparkles", 19)}</span>
            <div><h2>TMDB 设置</h2><p>填写 TMDB API 域名、图片域名、API Key 与首选语言，并测试连接。</p></div>
          </div>
        </div>
        <form id="tmdb-form" class="form-stack" novalidate>
          <div class="form-grid two">
            <div class="field">
              <label for="tmdb-base-url">TMDB API 域名</label>
              <input id="tmdb-base-url" name="tmdb_base_url" type="url" value="${esc(settings.tmdb_base_url || "https://api.themoviedb.org")}" placeholder="https://api.themoviedb.org" spellcheck="false" autocomplete="off">
              <span class="help">默认 <code>https://api.themoviedb.org</code>，请求时自动追加 <code>/3</code> 接口前缀。</span>
            </div>
            <div class="field">
              <label for="tmdb-image-url">TMDB 图片域名</label>
              <input id="tmdb-image-url" name="tmdb_image_url" type="url" value="${esc(settings.tmdb_image_url || "https://image.tmdb.org")}" placeholder="https://image.tmdb.org" spellcheck="false" autocomplete="off">
              <span class="help">默认 <code>https://image.tmdb.org</code>，可填写反代加速地址。</span>
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="tmdb-api-key">TMDB API Key</label>
              <div class="input-wrap">
                <input id="tmdb-api-key" name="tmdb_api_key" type="password" maxlength="512" value="${esc(settings.tmdb_api_key || "")}" autocomplete="off" placeholder="TMDB v3 API Key 或 v4 Read Access Token">
                <button class="input-affix" type="button" data-action="toggle-password" data-target="tmdb-api-key" aria-label="显示 TMDB API Key">${icon("eye", 17)}</button>
              </div>
              <span class="help">支持 TMDB v3 API Key 或 v4 Read Access Token；留空表示清除。</span>
            </div>
            <div class="field">
              <label for="tmdb-language">TMDB 语言</label>
              <select id="tmdb-language" name="tmdb_language">${languageOptions}</select>
              <span class="help">用于 TMDB 请求的语言偏好。</span>
            </div>
          </div>
          <div class="form-error" id="tmdb-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-tmdb">${icon("pulse", 16)}测试连接</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 TMDB 设置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "metatube") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("film", 19)}</span>
            <div><h2>MetaTube 设置</h2><p>连接自建的 MetaTube Server，为小姐姐内容补全番号、标题、女优、片商、发行日期和题材。</p></div>
          </div>
        </div>
        <div class="inline-note">${icon("info", 15)}<span>MetaTube 是一个开源元数据刮削服务，通过多个数据源按番号查询影片，支持演员、片商、系列、题材、发行日期、评分、封面与背景图等信息。请自行部署 <strong>metatube-server</strong>，再在这里填写服务地址和 Token；没有 Token 的本地服务可以留空。</span></div>
        <form id="metatube-form" class="form-stack" novalidate>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>启用 MetaTube 元数据</strong><small>开启后，整理小姐姐文件时先用文件名提取番号，再调用 MetaTube 搜索和详情接口补全信息；接口失败或没有匹配时自动保留文件名识别结果。普通电影和剧集仍由 TMDB 处理。</small></span>
              <input id="metatube-enabled" name="metatube_enabled" type="checkbox" ${settings.metatube_enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="metatube-server">MetaTube 服务地址</label>
              <input id="metatube-server" name="metatube_server" type="url" value="${esc(settings.metatube_server || "")}" placeholder="http://192.168.1.10:8080" spellcheck="false" autocomplete="off">
              <span class="help">填写已部署的 MetaTube Server 地址，例如 <code>http://192.168.1.10:8080</code>；地址末尾带不带 <code>/v1</code> 都可以。</span>
            </div>
            <div class="field">
              <label for="metatube-token">MetaTube 访问 Token <span class="optional">可选</span></label>
              <div class="input-wrap">
                <input id="metatube-token" name="metatube_token" type="password" maxlength="512" value="${esc(settings.metatube_token || "")}" autocomplete="off" placeholder="MetaTube Server 的访问 Token">
                <button class="input-affix" type="button" data-action="toggle-password" data-target="metatube-token" aria-label="显示 MetaTube Token">${icon("eye", 17)}</button>
              </div>
              <span class="help">对应 MetaTube Server 的 Token 配置；服务端没有设置 Token 时留空。</span>
            </div>
          </div>
          <div class="form-error" id="metatube-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 MetaTube 设置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "proxy") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("globe", 19)}</span>
            <div><h2>项目代理</h2><p>访问 TMDB 等外部接口时使用的 HTTP / HTTPS 代理。</p></div>
          </div>
        </div>
        <form id="proxy-form" class="form-stack" novalidate>
          <div class="field">
            <label for="project-proxy">项目代理地址</label>
            <input id="project-proxy" name="project_proxy" type="url" value="${esc(settings.project_proxy || "")}" placeholder="http://192.168.1.10:7890" spellcheck="false" autocomplete="off">
            <span class="help">支持 HTTP/HTTPS 代理，例如 <code>http://192.168.1.10:7890</code>；留空表示直连。</span>
          </div>
          <div class="form-error" id="proxy-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-proxy">${icon("pulse", 16)}测试连接</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存项目代理</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "strm") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("link", 19)}</span>
            <div><h2>STRM 直连配置</h2><p>设置播放网关模式与 115 同步生成的 STRM 直链域名和直链格式。</p></div>
          </div>
        </div>
        <form id="strm-form" class="form-stack" novalidate>
          <div class="field">
            <label for="strm-direct-domain">STRM 直连域名</label>
            <input id="strm-direct-domain" name="gateway_public_url" type="url" value="${esc(settings.gateway_public_url || "")}" placeholder="http://192.168.1.10:6086" spellcheck="false" autocomplete="off">
            <span class="help">用于播放网关模式与 115 媒体同步生成的 STRM；直链模式仍使用媒体库的媒体源地址。留空时根据当前后台访问地址和端口映射自动识别。</span>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="strm-format">STRM 直连格式</label>
              <select id="strm-format" name="strm_format">
                <option value="pick_code_name" ${strmFormat === "pick_code_name" ? "selected" : ""}>pick_code_name（直链带原文件名）</option>
                <option value="pick_code" ${strmFormat === "pick_code" ? "selected" : ""}>pick_code（仅提取码）</option>
              </select>
              <span class="help">pick_code_name 便于播放器识别文件名，pick_code 链接更短。</span>
            </div>
            <div class="field">
              <label for="strm-keep-ext">保留文件后缀</label>
              <select id="strm-keep-ext" name="strm_keep_ext">
                <option value="true" ${strmKeepExt === "true" ? "selected" : ""}>是</option>
                <option value="false" ${strmKeepExt === "false" ? "selected" : ""}>否</option>
              </select>
              <span class="help">是：直链 ID 段带 <code>.mkv</code> 等后缀；否：仅提取码。</span>
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="strm-exist">本地已存在时</label>
              <select id="strm-exist" name="strm_exist">
                <option value="overwrite" ${strmExist === "overwrite" ? "selected" : ""}>覆盖</option>
                <option value="skip" ${strmExist === "skip" ? "selected" : ""}>跳过</option>
              </select>
              <span class="help">本地已有同名 STRM：覆盖会重新生成，跳过只生成一次。</span>
            </div>
          </div>
          <div class="field">
            <label>STRM 直链示例</label>
            <div class="strm-example-row">
              <code id="strm-example">${esc(strmExample || "填写 STRM 直连域名后显示示例")}</code>
              <button class="btn btn-secondary btn-sm" type="button" data-action="copy-strm-example">${icon("link", 14)}复制</button>
            </div>
            <span class="help">按当前域名、直连格式和文件后缀实时预览，示例提取码和文件名仅用于展示。</span>
          </div>
          <div class="form-error" id="strm-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 STRM 设置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "emby") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("server", 19)}</span>
            <div><h2>Emby 服务器</h2><p>填写 Emby 服务器地址和 API Key，并测试服务器连接。</p></div>
          </div>
        </div>
        <form id="emby-form" class="form-stack" novalidate>
          <div class="field">
            <label for="emby-url">Emby 服务器地址</label>
            <input id="emby-url" name="emby_url" type="url" value="${esc(settings.emby_url || "")}" placeholder="http://192.168.1.10:8096" spellcheck="false" autocomplete="off">
            <span class="help">例如 <code>http://192.168.1.10:8096</code>。</span>
          </div>
          <div class="field">
            <label for="emby-api-key">Emby API Key</label>
            <div class="input-wrap">
              <input id="emby-api-key" name="emby_api_key" type="password" maxlength="512" value="${esc(settings.emby_api_key || "")}" autocomplete="off" placeholder="在 Emby 控制台创建的 API Key">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="emby-api-key" aria-label="显示 Emby API Key">${icon("eye", 17)}</button>
            </div>
            <span class="help">在 Emby 控制台的 API Keys 页面创建密钥后填写。</span>
          </div>
          <div class="form-error" id="emby-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-emby">${icon("pulse", 16)}测试连接</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 Emby 设置</button>
          </div>
        </form>
      </section>`;
    } else {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon mint">${icon("shield", 19)}</span>
            <div><h2>管理员账号与密码</h2><p>修改管理员账号或密码；其他设备上的登录会话会立即失效。</p></div>
          </div>
        </div>
        <form id="admin-form" class="form-stack" novalidate>
          <div class="field">
            <label for="admin-username">管理员账号</label>
            <input id="admin-username" name="username" type="text" value="${esc(username)}" maxlength="32" autocomplete="username" spellcheck="false">
            <span class="help">3–32 位，可使用字母、数字、点、下划线和短横线。</span>
          </div>
          <div class="field">
            <label for="admin-current-password">当前密码</label>
            <input id="admin-current-password" name="current_password" type="password" maxlength="128" autocomplete="current-password">
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="admin-new-password">新密码（可选）</label>
              <input id="admin-new-password" name="new_password" type="password" maxlength="128" autocomplete="new-password" placeholder="留空保持当前密码">
            </div>
            <div class="field">
              <label for="admin-new-password2">确认新密码</label>
              <input id="admin-new-password2" name="new_password2" type="password" maxlength="128" autocomplete="new-password" placeholder="再次输入">
            </div>
          </div>
          <span class="help">新密码需为 8–128 位，同时包含字母和数字；只修改账号时，新密码可留空。</span>
          <div class="form-error" id="admin-form-error" role="alert" hidden></div>
          <div class="form-actions"><button class="btn btn-primary" type="submit">${icon("key", 16)}保存账号与密码</button></div>
        </form>
      </section>`;
    }

    return `<div class="settings-page">
      <div class="sync-tabbar settings-tabbar" role="tablist" aria-label="设置分类">${tabsHtml}</div>
      ${content}
    </div>`;
  }

﻿  const ORGANIZER_SAMPLE = {
    title: "钢铁侠",
    en_title: "",
    year: 2008,
    season: 1,
    episode: 1,
    season_num: 1,
    season_episode: "S01E01",
    resolution: "2160",
    resource_pix: "2160p",
    source: "bluray",
    resource_type: "BluRay",
    codec: "H265",
    video_encode: "H265",
    audio_encode: "TrueHD.7.1",
    resource_effect: "DV HDR",
    resource_version: "IMAX",
    resource_source: "TnT",
    fps: "60FPS",
    group: "TnT",
    tmdb_id: "1726",
    code: "",
    studio: "",
    number: "",
    actress: "",
    original_name: "钢铁侠.Iron.Man.2008.BluRay.DV.HDR.2160p.H265.10bit.TrueHD.7.1.mkv",
    ext: ".mkv",
  };

  const ORGANIZER_RENAME_DEFAULTS = {
    "organizer-movie-folder": "{title}.{year}<.[[tmdbid={tmdb_id}]]>",
    "organizer-movie-file": "{title}<.{en_title.replace('.', ' ')}>.{year}<.{resource_type}><.{resource_effect.replace('.', ' ')}><.{resource_pix}><.{video_encode}><.{audio_encode}>{ext}",
    "organizer-tv-folder": "{title}.{year}<.[[tmdbid={tmdb_id}]]>/Season {season_num}",
    "organizer-tv-file": "{title}<.{en_title.replace('.', ' ')}>.{season_episode}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect}><.{video_encode}><.{audio_encode}>{ext}",
    "organizer-adult-folder": "{code}",
    "organizer-adult-file": "{code}<.{title}><.{resource_type}><.{resource_pix}><.{video_encode}>{ext}",
  };

  const ORGANIZER_RENAME_TOKENS = [
    ["{title}", "片名", "钢铁侠"],
    ["{en_title}", "英文片名", "Iron Man"],
    ["{year}", "上映年份", "2008"],
    ["{season:02d}", "季号（两位数）", "01"],
    ["{episode:02d}", "集号（两位数）", "01"],
    ["{season_episode}", "季集编号", "S01E01"],
    ["{season_num}", "季号", "1"],
    ["{tmdb_id}", "TMDB 编号", "1726"],
    ["{resolution}", "清晰度（数字）", "2160"],
    ["{resource_pix}", "清晰度（带 p）", "2160p"],
    ["{source}", "片源原始值", "bluray"],
    ["{resource_type}", "片源类型", "BluRay"],
    ["{resource_effect}", "画面特效", "DV HDR"],
    ["{resource_version}", "剪辑版本", "IMAX"],
    ["{codec}", "视频编码", "H265"],
    ["{video_encode}", "视频编码（规范）", "H265"],
    ["{audio_encode}", "音频编码", "TrueHD.7.1"],
    ["{group}", "发布组", "TnT"],
    ["{resource_source}", "发布组或来源", "TnT"],
    ["{fps}", "帧率", "60FPS"],
    ["{original_name}", "原文件名", "钢铁侠.Iron.Man.2008.1080p.BluRay.x264-TnT"],
    ["{ext}", "扩展名", ".mkv"],
    ["{title.upper()}", "把片名转为大写", "IRON MAN"],
    ["{title.lower()}", "把片名转为小写", "iron man"],
    ["{title.replace(' ', '.')}", "把片名中的空格换成点", "Iron.Man"],
  ];

  const ORGANIZER_ADULT_RENAME_TOKENS = [
    ["{code}", "小姐姐番号", "SSIS-123"],
    ["{title}", "作品标题", "三上悠亚 作品名"],
    ["{actress}", "女优姓名（需 MetaTube）", "三上悠亚"],
    ["{studio}", "片商或番号前缀", "S1 NO.1 STYLE"],
    ["{number}", "番号数字部分", "123"],
    ["{year}", "发行年份", "2024"],
    ["{resource_type}", "片源类型", "WEB-DL"],
    ["{resource_pix}", "清晰度（带 p）", "1080p"],
    ["{resource_effect}", "画面特效", "DV HDR"],
    ["{video_encode}", "视频编码", "x264"],
    ["{audio_encode}", "音频编码", "AAC"],
    ["{original_name}", "原文件名", "SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv"],
    ["{ext}", "扩展名", ".mkv"],
    ["{title.upper()}", "把标题转为大写", "SSIS TITLE"],
    ["{title.lower()}", "把标题转为小写", "ssis title"],
    ["{title.replace(' ', '.')}", "把标题中的空格换成点", "三上悠亚.作品名"],
  ];

  function organizerRenderTemplateText(text, values) {
    let missing = false;
    const callPattern = /\.(upper|lower)\(\)|\.replace\(\s*(['"])(.*?)\2\s*,\s*(['"])(.*?)\4\s*\)/g;
    const rendered = String(text || "").replace(/\{([^{}]+)\}/g, (whole, raw) => {
      const match = /^([a-zA-Z_][a-zA-Z0-9_]*)(?::0(\d)d)?([\s\S]*)$/.exec(raw.trim());
      if (!match) {
        missing = true;
        return whole;
      }
      const name = match[1];
      if (!Object.prototype.hasOwnProperty.call(values, name) || values[name] === null || values[name] === undefined || String(values[name]) === "") {
        missing = true;
      }
      let value = values[name] ?? "";
      const calls = match[3] || "";
      let consumed = 0;
      let call;
      callPattern.lastIndex = 0;
      while ((call = callPattern.exec(calls)) !== null) {
        if (call.index !== consumed) {
          missing = true;
          return whole;
        }
        consumed = callPattern.lastIndex;
        if (call[1] === "upper") value = String(value).toUpperCase();
        else if (call[1] === "lower") value = String(value).toLowerCase();
        else value = String(value).replace(call[3], call[5]);
      }
      if (calls && consumed !== calls.length) {
        missing = true;
        return whole;
      }
      if (match[2] && /^\d+$/.test(String(value))) {
        value = String(value).padStart(Number(match[2]), "0");
      }
      return String(value);
    });
    return { rendered, missing };
  }

  function organizerPreviewTemplate(template, values) {
    let source = String(template || "");
    while (true) {
      const block = /<([^<>]*)>/.exec(source);
      if (!block) break;
      const inner = block[1];
      const result = organizerRenderTemplateText(inner, values);
      const keep = inner.includes("{") && !result.missing && !result.rendered.includes("{");
      source = source.slice(0, block.index) + (keep ? result.rendered : "") + source.slice(block.index + block[0].length);
    }
    let rendered = organizerRenderTemplateText(source, values).rendered;
    rendered = rendered.replace(/\[\[/g, "{").replace(/\]\]/g, "}");
    rendered = rendered.replace(/\(\s*\)|\[\s*\]/g, "").replace(/\s*\/\s*/g, "/").replace(/[ \t]+/g, " ");
    while (rendered.includes("..")) rendered = rendered.replace(/\.\./g, ".");
    while (rendered.includes("--")) rendered = rendered.replace(/--/g, "-");
    rendered = rendered.split("/").map((part) => part.trim().replace(/^[ ._-]+|[ ._-]+$/g, "")).filter(Boolean).join("/");
    return rendered;
  }

  function organizerRenameSample(isTv, missing, isAdult = false) {
    const values = isAdult
      ? {
          ...ORGANIZER_SAMPLE,
          title: "三上悠亚 作品名",
          year: 2024,
          code: "SSIS-123",
          studio: "SSIS",
          number: "123",
          actress: "三上悠亚",
          tmdb_id: "",
          en_title: "",
          resolution: "1080",
          resource_pix: "1080p",
          source: "web-dl",
          resource_type: "WEB-DL",
          codec: "x264",
          video_encode: "x264",
          audio_encode: "AAC",
          resource_effect: "",
          resource_version: "",
          resource_source: "",
          fps: "",
          group: "",
          original_name: "SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv",
          ext: ".mkv",
        }
      : isTv
      ? {
          ...ORGANIZER_SAMPLE,
          title: "绝命毒师",
          year: 2008,
          season: 1,
          episode: 1,
          season_num: 1,
          season_episode: "S01E01",
          tmdb_id: "1396",
          resolution: "1080",
          resource_pix: "1080p",
          source: "web-dl",
          resource_type: "WEB-DL",
          codec: "x264",
          video_encode: "x264",
          audio_encode: "AAC",
          resource_effect: "",
          resource_version: "",
          fps: "",
          resource_source: "TnT",
          group: "TnT",
          original_name: "绝命毒师.S01E01.1080p.WEB-DL.mkv",
        }
      : { ...ORGANIZER_SAMPLE };
    if (missing) {
      if (isAdult) values.title = "";
      for (const key of [
        "en_title",
        "year",
        "tmdb_id",
        "resolution",
        "resource_pix",
        "source",
        "resource_type",
        "resource_effect",
        "resource_version",
        "codec",
        "video_encode",
        "audio_encode",
        "group",
        "resource_source",
        "fps",
        "actress",
        "original_name",
      ]) {
        values[key] = "";
      }
    }
    return values;
  }

  function organizerRenamePreview(template, isTv, isFile, missing = false, isAdult = false) {
    let rendered = organizerPreviewTemplate(template, organizerRenameSample(isTv, missing, isAdult));
    if (isFile && rendered && !rendered.toLowerCase().endsWith(".mkv")) rendered += ".mkv";
    return rendered || "(空)";
  }

  function organizerTokenMenu(targetId, isAdult = false) {
    const tokens = isAdult ? ORGANIZER_ADULT_RENAME_TOKENS : ORGANIZER_RENAME_TOKENS;
    const buttons = tokens.map(
      ([token, label, example]) =>
        `<button type="button" class="token-chip" data-action="insert-rename-token" data-target="${targetId}" data-token="${esc(token)}" title="插入${esc(label)}（${esc(token)}）"><span class="token-name">${esc(label)}</span><code>${esc(token)}</code><small>示例：${esc(example)}</small></button>`
    ).join("");
    return `<details class="insert-variable">
      <summary>${icon("plus", 14)}插入变量</summary>
      <div class="insert-variable-panel">
        <div class="insert-variable-head">点击变量或函数，插入到当前输入框光标位置</div>
        <div class="insert-variable-grid">${buttons}</div>
      </div>
    </details>`;
  }

  function organizerRenameFieldHtml({ id, label, value, isTv, isFile, help, isAdult = false }) {
    const complete = organizerRenamePreview(value, isTv, isFile, false, isAdult);
    const missing = organizerRenamePreview(value, isTv, isFile, true, isAdult);
    return `<div class="field rename-field">
      <div class="rename-label-line">
        <span class="rename-label-left"><label for="${id}">${esc(label)}</label><span class="rename-help-icon" title="${esc(help)}">?</span></span>
      </div>
      <input id="${id}" class="rename-template-input" name="${id.replace("organizer-", "").replace(/-/g, "_")}" type="text" value="${esc(value || "")}" spellcheck="false" autocomplete="off">
      <div class="rename-toolbar">
        ${organizerTokenMenu(id, isAdult)}
        <button class="rename-reset" type="button" data-action="reset-rename-template" data-target="${id}">恢复默认</button>
      </div>
      <div class="rename-preview-list" data-preview-for="${id}">
        <div class="rename-preview complete"><span class="rename-preview-label">信息齐全</span><code>${esc(complete)}</code></div>
        <div class="rename-preview missing"><span class="rename-preview-label">信息缺失</span><code>${esc(missing)}</code></div>
      </div>
    </div>`;
  }

  function updateOrganizerRenamePreviews() {
    const fields = [
      ["organizer-movie-folder", false, false],
      ["organizer-movie-file", false, true],
      ["organizer-tv-folder", true, false],
      ["organizer-tv-file", true, true],
      ["organizer-adult-folder", false, false, true],
      ["organizer-adult-file", false, true, true],
    ];
    for (const [id, isTv, isFile, isAdult = false] of fields) {
      const input = document.getElementById(id);
      const complete = document.querySelector(`[data-preview-for="${id}"] .complete code`);
      const missing = document.querySelector(`[data-preview-for="${id}"] .missing code`);
      if (input && complete) complete.textContent = organizerRenamePreview(input.value, isTv, isFile, false, isAdult);
      if (input && missing) missing.textContent = organizerRenamePreview(input.value, isTv, isFile, true, isAdult);
    }
  }

  function resetOrganizerRenameTemplate(button) {
    const target = document.getElementById(button.dataset.target || "");
    if (!target) return;
    target.value = ORGANIZER_RENAME_DEFAULTS[target.id] || "";
    target.focus();
    target.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function resetOrganizerYaml(button) {
    const kind = button.dataset.kind === "wash" ? "wash" : "category";
    const target = document.getElementById(`organizer-${kind}-yaml`);
    const defaults = state.organizer?.defaults || {};
    if (!target) return;
    target.value = kind === "wash" ? defaults.wash_yaml || "" : defaults.category_yaml || "";
    target.focus();
    target.dispatchEvent(new Event("input", { bubbles: true }));
  }


﻿  function organizerRulesModalHtml(modal) {
    const rule = modal.rule || "category";
    let title = "";
    let subtitle = "";
    let body = "";
    if (rule === "rename") {
      title = "重命名规则说明";
      subtitle = "变量、可选块、格式化函数与示例";
      body = `<div class="rule-doc">
        <section><h3>变量写法</h3><p>在模板中输入 <code>{变量名}</code>，整理时会替换成识别结果。季号和集号可以写成 <code>{season:02d}</code>、<code>{episode:02d}</code> 保留两位数字。</p><p>「插入变量」菜单以中文名称显示用途，点击中文名称会插入等价的模板变量；电影和剧集共用一套变量，小姐姐使用独立的一套番号、女优和片商变量。点击菜单外的空白处会关闭菜单；输入框支持 Ctrl+Z 撤销，Ctrl+Y 或 Ctrl+Shift+Z 重做。</p>
        <h3>电影与剧集变量</h3><div class="rule-token-table">${ORGANIZER_RENAME_TOKENS.map(([token, label, example]) => `<div><code>${esc(token)}</code><span>${esc(label)}</span><em>${esc(example)}</em></div>`).join("")}</div>
        <h3>小姐姐专用变量</h3><div class="rule-token-table">${ORGANIZER_ADULT_RENAME_TOKENS.map(([token, label, example]) => `<div><code>${esc(token)}</code><span>${esc(label)}</span><em>${esc(example)}</em></div>`).join("")}</div></section>
        <section><h3>可选块与字面花括号</h3><ul><li><code>&lt;...&gt;</code> 是可选块：块内变量全部有值时保留，任一变量缺失时整块省略。</li><li>例如 <code>{title}.{year}&lt;.[[tmdbid={tmdb_id}]]&gt;</code>：信息齐全时输出 <code>钢铁侠.2008.{tmdbid=1726}</code>；年份或 TMDB ID 缺失时输出 <code>钢铁侠</code>。</li><li><code>[[</code> 和 <code>]]</code> 用于在最终名称中保留字面花括号，必须包在可选块里使用也可以直接书写。</li></ul></section>
        <section><h3>函数写法</h3><p>函数可以直接接在变量后面，也可以连续使用多个函数，例如 <code>{title.lower().replace(' ', '.')}</code>。</p>
        <ul><li><code>.upper()</code>：转成大写。</li><li><code>.lower()</code>：转成小写。</li><li><code>.replace('旧', '新')</code>：替换字符，例如把空格换成点。</li></ul></section>
        <section><h3>电影与剧集方案</h3><ul><li>电影、剧集和小姐姐分别有文件夹规则与文件规则；文件扩展名由 <code>{ext}</code> 输出。</li><li>电影和剧集使用 TMDB 识别片名、年份、季集、国家和题材；模板会自动清理缺失变量留下的重复点、空括号和首尾分隔符。</li><li>文件夹模板可以用 <code>/</code> 创建子目录；文件模板只填写文件名。</li><li>示例：<code>{title}.{year}</code> → <code>钢铁侠.2008</code>；<code>{season_episode}</code> → <code>S01E01</code>。</li></ul></section>
        <section><h3>小姐姐方案</h3><p>正常影视用 TMDB 识别最合适；小姐姐内容使用文件名里的番号识别最稳定，不需要 TMDB 或 AI。支持 <code>SSIS-123</code>、<code>IPX-456</code>、<code>FC2-PPV-1234567</code>、<code>300MIUM-123</code> 等格式；番号统一大写并去掉尾号前导零，用作同一部作品的比较和洗版依据。</p><pre><code>文件夹：{code}
文件：  {code}&lt;.{title}&gt;&lt;.{resource_type}&gt;&lt;.{resource_pix}&gt;&lt;.{video_encode}&gt;{ext}</code></pre><p>示例：<code>SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv</code> 会识别出番号 <code>SSIS-123</code>、标题文字「三上悠亚 作品名」和清晰度、片源信息；默认整理为 <code>SSIS-123/SSIS-123.三上悠亚 作品名.WEB-DL.1080p.x264.mkv</code>。标题缺失时可选块自动省略，只保留番号。</p><p>文件名广告多或命名混乱时，可在「设置 → MetaTube」页填写自建 MetaTube Server 的服务地址和 Token 并启用：会用识别出的番号查询 MetaTube 搜索与详情接口，用返回结果补全标题、女优、片商、发行日期和标签；接口失败或没有匹配时自动退回文件名方案。</p></section>
      </div>`;
    } else if (rule === "wash") {
      title = "洗版策略 YAML 说明";
      subtitle = "策略匹配、字段含义与示例";
      body = `<div class="rule-doc">
        <section><h3>YAML 示例</h3><pre><code>小姐姐高清优先:
  media_type: adult
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing

电影1080p优先:
  media_type: movie
  category: 电影/动画电影
  mode: replace
  prefer:
    max_pix: 1080p
    size: small
  old_version_target: existing

默认洗版:
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing</code></pre><p>顶层可以写多个带名字的策略，按从上到下顺序匹配；也可以写一条只包含 mode / prefer 的默认策略。media_type 支持 movie、tv 或 adult（小姐姐）；category 可用逗号写多个分类；省略 media_type 和 category 表示适用于全部。</p></section>
        <section><h3>mode 字段</h3><ul><li><code>replace</code> / <code>better</code>：比较画质，新版更好才替换。</li><li><code>always</code>：总是用新版替换旧版。</li><li><code>coexist</code>：两份都保留，新版存入旧版去向目录。</li><li><code>skip</code>：总是保留旧版，新版存入旧版去向目录。</li></ul></section>
        <section><h3>prefer 字段</h3><ul><li><code>max_pix</code>：<code>max</code> 表示分辨率越高越好；<code>1080p</code> 表示最高 1080p，4K 排在后面。</li><li><code>dv</code>：<code>prefer</code> 优先杜比视界，<code>any</code> 不比较，<code>avoid</code> 避开杜比视界。</li><li><code>size</code>：主要画质和片源相同时，<code>small</code> 优先小体积，<code>large</code> 优先大体积，<code>any</code> 不看体积并保留旧版。</li></ul></section>
        <section><h3>其他字段</h3><ul><li><code>old_version_target</code>：<code>existing</code> 移到存在目录，<code>redundant</code> 移到冗余目录。</li><li>画质比较顺序：分辨率 → 片源 → DV → 同画质时体积；片源顺序为 REMUX &gt; BluRay &gt; WEB-DL &gt; WEBRip &gt; HDTV / DVDRip &gt; CAM。</li><li>同片或同集按全量同步媒体库中的文件名识别：电影按片名 + 年份，剧集按片名 + 季集匹配。</li></ul></section>
        <section><h3>小姐姐洗版方案</h3><p>默认内置一条 <code>media_type: adult</code> 的策略。小姐姐不通过 TMDB 识别，而是按文件名番号判重：<code>SSIS-123</code>、<code>ssis-001</code> 会归一为同一个番号，番号相同才进入洗版比较；分辨率、片源、DV、编码和体积从文件名中的 <code>1080p</code>、<code>WEB-DL</code>、<code>x264</code> 等信息解析。</p><pre><code>小姐姐高清优先:
  media_type: adult
  mode: replace
  prefer:
    max_pix: max
    dv: prefer
    size: small
  old_version_target: existing</code></pre><p>这个方案默认保留清晰度更高、片源更好的版本；画质相同时优先体积较小的版本；被替换的旧版和被挡下的新版进入存在目录。</p></section>
      </div>`;
    } else {
      title = "二级分类 YAML 说明";
      subtitle = "MoviePilot 风格分类规则";
      body = `<div class="rule-doc">
        <section><h3>YAML 示例</h3><pre><code>movie:
  /电影/动画电影:
    genre_ids: '16'
  /电影/华语电影:
    original_language: 'zh,cn,bo,za'
  /电影/外语电影:

tv:
  /电视剧/国漫:
    genre_ids: '16'
    origin_country: 'CN,TW,HK'
  /电视剧/日番:
    genre_ids: '16'
    origin_country: 'JP'
  /电视剧/国产剧:
    origin_country: 'CN,TW,HK'
  /电视剧/未分类:

adult:
  /小姐姐/FC2:
    code_prefix: 'FC2'
  /小姐姐/无码:
    title_keywords: '无码,無碼,uncensored,无修正'
  /小姐姐/日本有码:
    code_prefix: 'SSIS,SSNI,SONE,IPX,IPZZ,STARS,START,MIAA,SNIS,CAWD,MEYD,PRED,FSDSS,JUFE,JUL,ROE'
  /小姐姐/其他小姐姐:</code></pre><p>顶层支持 <code>movie</code>、<code>tv</code>、<code>adult</code>（小姐姐）。例如 <code>movie</code> 下的 <code>动画电影</code> 会自动创建 <code>电影</code> 和 <code>动画电影</code> 两级目录，文件进入媒体库的 <code>电影/动画电影/</code>；也可以直接写 <code>/电影/动画电影</code> 或 <code>电影/动画电影</code>，解析时会统一归一化。剧集对应 <code>电视剧/分类名</code>，小姐姐对应 <code>小姐姐/分类名</code>。从上到下匹配第一条，最后一个没有条件的分类可作为兜底。</p></section>
        <section><h3>支持的条件</h3><ul><li><code>genre_ids</code>：TMDB 题材数字 ID，多个值用英文逗号分隔；动画是 16，纪录片是 99，儿童是 10762，综艺是 10764、10767。</li><li><code>original_language</code>：原始语言代码，例如 <code>zh</code>、<code>en</code>、<code>ja</code>、<code>ko</code>。</li><li><code>origin_country</code> / <code>production_countries</code>：出品国家或地区代码，例如 <code>CN</code>、<code>TW</code>、<code>HK</code>、<code>JP</code>、<code>US</code>。</li><li><code>release_year</code>：发行年份，支持单年份或范围，例如 <code>2020</code>、<code>2000-2010</code>。</li><li><code>genres</code>：中文题材名称，例如 <code>动画,科幻</code>，主要供 AI 识别结果使用。</li><li><code>code_prefix</code>：小姐姐番号前缀，例如 <code>FC2</code>、<code>SSIS,IPX,SNIS</code>；来自文件名番号识别。</li><li><code>title_keywords</code>：小姐姐标题或文件名关键词，例如 <code>无码,uncensored,中文字幕</code>；按包含关系匹配。</li></ul></section>
        <section><h3>匹配规则</h3><ul><li>同一分类下写多个条件时需要同时满足；一个条件写多个值时命中任意一个即可。</li><li>条件值前加 <code>!</code> 表示排除，例如 <code>original_language: '!zh'</code>。</li><li>以 <code>#</code> 开头的内容是注释，不会参与匹配。</li><li>没有对应 TMDB 或 AI 元数据时，依赖该字段的正常影视条件不会命中，文件会落到最后的兜底分类。</li><li>小姐姐不使用 TMDB；先按文件名番号识别，再按 <code>code_prefix</code> 和 <code>title_keywords</code> 分类。没有匹配时进入 <code>小姐姐/未分类</code>。</li></ul></section>
      </div>`;
    }
    return `<div class="modal modal-lg" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader("ORGANIZER RULES", title, subtitle)}
      <div class="modal-body">${body}</div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button>
      </div>
    </div>`;
  }

  function organizerViewHtml() {
    const data = state.organizer;
    if (!data) return loadingPanelHtml("正在加载整理配置…");
    const config = data.config || {};
    const dirs = config.directories || {};
    const rename = config.rename || {};
    const category = config.category || {};
    const wash = config.wash || {};
    const ai = config.ai || {};
    const tabs = [
      ["directories", "整理目录"],
      ["rename", "重命名规则"],
      ["category", "二级分类"],
      ["wash", "洗版策略"],
      ["ai", "AI 增强"],
    ];
    const tab = tabs.some(([key]) => key === state.organizerTab)
      ? state.organizerTab
      : "directories";
    const tabsHtml = tabs
      .map(
        ([key, label]) =>
          `<button class="sync-tab settings-tab ${tab === key ? "active" : ""}" type="button" role="tab" aria-selected="${tab === key}" data-action="switch-organizer-tab" data-tab="${key}"><span><strong>${esc(label)}</strong></span></button>`
      )
      .join("");
    const boolOptions = (value) =>
      `<option value="true" ${value ? "selected" : ""}>是</option><option value="false" ${!value ? "selected" : ""}>否</option>`;
    let content = "";

﻿﻿﻿    if (tab === "directories") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("folder", 19)}</span>
            <div><h2>整理目录</h2><p>等待整理、存在目录、冗余目录三级工作区；整理只处理 115 网盘文件，STRM 由全量同步配置处理。</p></div>
          </div>
        </div>
        <div class="inline-note">${icon("info", 15)}<span>这是 115 网盘文件整理：等待整理、存在目录、冗余目录都选择 115 网盘目录，可通过右侧按钮浏览选择。点击「一键创建整理目录」会在 115 创建 <code>/影视整理/等待整理</code>、<code>/影视整理/存在目录</code>、<code>/影视整理/冗余目录</code> 并自动填入保存。</span></div>
        <form id="organizer-directories-form" class="form-stack" novalidate>
          <input type="hidden" name="storage" value="p115">
          <div class="field">
            <label for="organizer-source-dirs">等待整理</label>
            <div class="path-input-row">
              <input id="organizer-source-dirs" name="source_dirs" type="text" value="${esc((dirs.source_dirs || [])[0] || "")}" placeholder="/待整理" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="p115" data-target="organizer-source-dirs">${icon("folder", 15)}<span>浏览 115</span></button>
            </div>
            <span class="help">等待整理的 115 网盘目录。项目会在这里按 TMDB 识别、重命名、二级分类和洗版策略处理视频。</span>
          </div>
          <div class="field">
            <label for="organizer-existing-dir">存在目录</label>
            <div class="path-input-row">
              <input id="organizer-existing-dir" name="existing_dir" type="text" value="${esc(dirs.existing_dir || "")}" placeholder="/已存在" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="p115" data-target="organizer-existing-dir">${icon("folder", 15)}<span>浏览 115</span></button>
            </div>
            <span class="help">全量同步的媒体库里已经存在同样的影视时，新版本、被替换的旧版或被挡下的新版会放到这里。</span>
          </div>
          <div class="field">
            <label for="organizer-redundant-dir">冗余目录</label>
            <div class="path-input-row">
              <input id="organizer-redundant-dir" name="redundant_dir" type="text" value="${esc(dirs.redundant_dir || "")}" placeholder="/冗余" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="p115" data-target="organizer-redundant-dir">${icon("folder", 15)}<span>浏览 115</span></button>
            </div>
            <span class="help">识别失败的文件、广告、推广、二维码等垃圾文件会移到这里。</span>
          </div>
          <div class="form-error" id="organizer-directories-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="organizer-create-dirs">${icon("folder", 16)}一键创建整理目录</button>
            <button class="btn btn-secondary" type="button" data-action="organizer-run">${icon("play", 16)}开始整理</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存目录设置</button>
          </div>
        </form>
      </section>`;

﻿    } else if (tab === "rename") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("pencil", 19)}</span>
            <div><h2>重命名规则</h2><p>按电影、剧集和小姐姐分别设置文件夹与文件命名规则，实时预览信息齐全和信息缺失时的结果。</p></div>
          </div>
        </div>
        <form id="organizer-rename-form" class="form-stack" novalidate>
          <div class="rename-media-group">
            <div class="rename-media-head">
              <span class="rename-media-tag">${icon("film", 14)}电影</span>
              <code>钢铁侠.Iron.Man.2008.BluRay.DV.HDR.2160p.H265.10bit.TrueHD.7.1.mkv</code>
            </div>
            <div class="form-grid two">
              ${organizerRenameFieldHtml({
                id: "organizer-movie-folder",
                label: "文件夹命名规则",
                value: rename.movie_folder || ORGANIZER_RENAME_DEFAULTS["organizer-movie-folder"],
                isTv: false,
                isFile: false,
                help: "整理后的电影文件夹名。尖括号块内的变量缺失时整块省略。",
              })}
              ${organizerRenameFieldHtml({
                id: "organizer-movie-file",
                label: "文件命名规则",
                value: rename.movie_file || ORGANIZER_RENAME_DEFAULTS["organizer-movie-file"],
                isTv: false,
                isFile: true,
                help: "整理后的电影文件名，扩展名由模板里的 {ext} 输出。",
              })}
            </div>
          </div>
          <div class="rename-media-group">
            <div class="rename-media-head">
              <span class="rename-media-tag">${icon("play", 14)}剧集</span>
              <code>绝命毒师.S01E01.1080p.BluRay.x264-TnT.mkv</code>
            </div>
            <div class="form-grid two">
              ${organizerRenameFieldHtml({
                id: "organizer-tv-folder",
                label: "文件夹命名规则",
                value: rename.tv_folder || ORGANIZER_RENAME_DEFAULTS["organizer-tv-folder"],
                isTv: true,
                isFile: false,
                help: "整理后的剧集文件夹名，可包含 Season 子目录。",
              })}
              ${organizerRenameFieldHtml({
                id: "organizer-tv-file",
                label: "文件命名规则",
                value: rename.tv_file || ORGANIZER_RENAME_DEFAULTS["organizer-tv-file"],
                isTv: true,
                isFile: true,
                help: "整理后的剧集文件名，季集可用 season_episode 或 season、episode。",
              })}
            </div>
          </div>
          <div class="rename-media-group">
            <div class="rename-media-head">
              <span class="rename-media-tag">${icon("film", 14)}小姐姐</span>
              <code>SSIS-123.三上悠亚.作品名.1080p.WEB-DL.x264.mkv</code>
            </div>
            <div class="form-grid two">
              ${organizerRenameFieldHtml({
                id: "organizer-adult-folder",
                label: "文件夹命名规则",
                value: rename.adult_folder || ORGANIZER_RENAME_DEFAULTS["organizer-adult-folder"],
                isTv: false,
                isFile: false,
                isAdult: true,
                help: "小姐姐作品的文件夹名。默认按番号归档，例如 SSIS-123；番号从文件名自动识别。",
              })}
              ${organizerRenameFieldHtml({
                id: "organizer-adult-file",
                label: "文件命名规则",
                value: rename.adult_file || ORGANIZER_RENAME_DEFAULTS["organizer-adult-file"],
                isTv: false,
                isFile: true,
                isAdult: true,
                help: "小姐姐文件名。番号、标题、清晰度、片源和视频编码来自文件名解析。",
              })}
            </div>
          </div>
          <div class="organizer-variable-box">
            <strong>模板说明</strong>
            <p><code>&lt;...&gt;</code> 是可选块：块内所有变量都有值时保留，任一变量缺失时整块省略；<code>[[...]]</code> 用于保留需要显示的字面花括号。</p>
            <p>每个规则下方点击「插入变量」可直接把变量或函数插入输入框光标位置，点击「恢复默认」恢复内置规则；输入时实时显示信息齐全与信息缺失示例。电影和剧集共用一套变量，小姐姐使用独立变量；点击菜单外的空白处会关闭菜单。输入框支持 Ctrl+Z 撤销，Ctrl+Y 或 Ctrl+Shift+Z 重做。</p>
            <p><strong>小姐姐方案：</strong>正常影视使用 TMDB 识别；小姐姐不查 TMDB，而是从文件名提取番号（例如 <code>SSIS-123</code>、<code>FC2-PPV-1234567</code>），用番号作为同一作品的比较依据，并解析清晰度、片源、编码、特效和体积。标题取番号之外的文字；没有番号的视频会按普通影视流程识别。纯文件名不够用时，可在「设置 → MetaTube」页配置自建 MetaTube Server，按番号补全标题、女优、片商、发行日期和标签，接口失败时继续使用文件名结果。</p>
          </div>
          <div class="form-error" id="organizer-rename-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="show-organizer-rules" data-rule="rename">${icon("info", 16)}规则说明</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存重命名规则</button>
          </div>
        </form>
      </section>`;

﻿    } else if (tab === "category") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("film", 19)}</span>
            <div><h2>二级分类</h2><p>使用 MoviePilot 风格 YAML 配置电影、剧集和小姐姐的二级分类目录。</p></div>
          </div>
        </div>
        <form id="organizer-category-form" class="form-stack" novalidate>
          <div class="field">
            <label for="organizer-category-yaml">二级分类规则（YAML）</label>
            <textarea id="organizer-category-yaml" class="yaml-editor" name="yaml" rows="20" spellcheck="false">${esc(category.yaml || data.defaults?.category_yaml || "")}</textarea>
            <span class="help">顶层支持 <code>movie</code>、<code>tv</code>、<code>adult</code>（小姐姐），下一层键名就是二级分类目录名。正常影视条件支持 <code>genre_ids</code>、<code>original_language</code>、<code>origin_country</code>、<code>production_countries</code>、<code>release_year</code>、<code>genres</code>；小姐姐条件支持 <code>code_prefix</code>（番号前缀）和 <code>title_keywords</code>（标题关键词）。同一分类多个条件为「且」，同一条件多个值用英文逗号分隔，值前加 <code>!</code> 表示排除；从上到下命中第一条，空条件可作为兜底分类。</span>
          </div>
          <div class="inline-note">${icon("info", 15)}<span><code>movie</code> 下的「动画电影」会自动创建 <code>电影</code> 和 <code>动画电影</code> 目录，最终路径为 <code>/媒体库/电影/动画电影/...</code>；<code>tv</code> 对应 <code>电视剧/分类名</code>；<code>adult</code> 对应 <code>小姐姐/分类名</code>。正常影视使用 TMDB 的 <code>genre_ids</code> 等字段；小姐姐不查 TMDB，按番号前缀和关键词分类，例如 FC2 会进入 <code>小姐姐/FC2</code>。</span></div>
          <div class="form-error" id="organizer-category-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="reset-organizer-yaml" data-kind="category">恢复默认</button>
            <button class="btn btn-secondary" type="button" data-action="show-organizer-rules" data-rule="category">${icon("info", 16)}规则规范</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存二级分类</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "wash") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("refresh", 19)}</span>
            <div><h2>洗版策略</h2><p>使用 YAML 配置电影、剧集、小姐姐或指定分类的洗版规则。</p></div>
          </div>
        </div>
        <form id="organizer-wash-form" class="form-stack" novalidate>
          <div class="field">
            <label for="organizer-wash-yaml">洗版策略（YAML）</label>
            <textarea id="organizer-wash-yaml" class="yaml-editor" name="yaml" rows="18" spellcheck="false">${esc(wash.yaml || data.defaults?.wash_yaml || "")}</textarea>
            <span class="help">支持 <code>mode</code>：<code>replace</code> / <code>better</code>（比较画质）、<code>always</code>、<code>coexist</code>、<code>skip</code>；<code>prefer.max_pix</code>：<code>max</code> 或 <code>1080p</code>；<code>prefer.dv</code>：<code>prefer</code> / <code>any</code> / <code>avoid</code>；<code>prefer.size</code>：<code>small</code> / <code>large</code> / <code>any</code>；<code>old_version_target</code>：<code>existing</code> 或 <code>redundant</code>。可用 <code>media_type</code>（<code>movie</code> / <code>tv</code> / <code>adult</code>）和 <code>category</code> 限定策略，按从上到下匹配第一条。默认已包含「小姐姐高清优先」策略。</span>
          </div>
          <div class="inline-note">${icon("info", 15)}<span>没有写 <code>mode</code> 时默认按 <code>replace</code> 比较替换；最后建议保留一条不限定媒体类型和分类的兜底策略。旧版和被挡下的新版按 <code>old_version_target</code> 移入存在目录或冗余目录。</span></div>
          <div class="form-error" id="organizer-wash-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="reset-organizer-yaml" data-kind="wash">恢复默认</button>
            <button class="btn btn-secondary" type="button" data-action="show-organizer-rules" data-rule="wash">${icon("info", 16)}规则规范</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存洗版策略</button>
          </div>
        </form>
      </section>`;

    } else if (tab === "ai") {
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("sparkles", 19)}</span>
            <div><h2>AI 增强</h2><p>规则和 TMDB 都没拿到信息时，用 OpenAI 兼容接口补全片名、年份、类型与分类依据。</p></div>
          </div>
        </div>
        <form id="organizer-ai-form" class="form-stack" novalidate>
          <div class="field">
            <label for="organizer-ai-enabled">启用 AI 增强</label>
            <select id="organizer-ai-enabled" name="enabled">
              <option value="true" ${ai.enabled ? "selected" : ""}>启用</option>
              <option value="false" ${!ai.enabled ? "selected" : ""}>关闭</option>
            </select>
            <span class="help">只有开启后，整理流程才会调用模型；AI 结果用于补全识别信息，不会直接跳过洗版。</span>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="organizer-ai-api-url">API 地址</label>
              <input id="organizer-ai-api-url" name="api_url" type="url" value="${esc(ai.api_url || "")}" placeholder="https://api.openai.com/v1" spellcheck="false" autocomplete="off">
              <span class="help">填写 OpenAI 兼容接口的 base URL，或完整的 <code>/chat/completions</code> 地址。</span>
            </div>
            <div class="field">
              <label for="organizer-ai-model">模型名称</label>
              <input id="organizer-ai-model" name="model" type="text" value="${esc(ai.model || "")}" placeholder="如 gpt-4o-mini / deepseek-chat / qwen-plus" spellcheck="false" autocomplete="off">
            </div>
          </div>
          <div class="field">
            <label for="organizer-ai-api-key">API 密钥</label>
            <div class="input-wrap">
              <input id="organizer-ai-api-key" name="api_key" type="password" maxlength="512" value="${esc(ai.api_key || "")}" autocomplete="off" placeholder="sk-... 或本地模型的占位串">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="organizer-ai-api-key" aria-label="显示 AI API 密钥">${icon("eye", 17)}</button>
            </div>
            <span class="help">本地 Ollama / vLLM 等服务可以不填密钥，或填一个占位串。</span>
          </div>
          <div class="form-error" id="organizer-ai-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="organizer-test-ai">${icon("pulse", 16)}测试 AI 连接</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 AI 配置</button>
          </div>
        </form>
      </section>`;
    }

    return `<div class="settings-page">
      <div class="sync-tabbar settings-tabbar organizer-tabs" role="tablist" aria-label="媒体整理分类">${tabsHtml}</div>
      ${content}
    </div>`;
  }


  function notificationsViewHtml() {
    const data = state.notifications;
    if (!data) return loadingPanelHtml("正在加载通知配置…");
    const config = data.notifications || {};
    const paths = data.paths || {};
    const tabs = [
      ["telegram", "Telegram"],
      ["wecom", "企业微信"],
      ["qq", "QQ"],
      ["emby", "Emby"],
    ];
    const tab = tabs.some(([key]) => key === state.notificationsTab)
      ? state.notificationsTab
      : "telegram";
    const tabsHtml = tabs
      .map(
        ([key, label]) =>
          `<button class="sync-tab settings-tab ${tab === key ? "active" : ""}" type="button" role="tab" aria-selected="${tab === key}" data-action="switch-notifications-tab" data-tab="${key}"><span><strong>${esc(label)}</strong></span></button>`
      )
      .join("");
    const origin = location.origin;
    const wecomUrl = `${origin}${paths.wecom_callback || "/wecom/callback"}`;
    const qqUrl = `${origin}${paths.qq_event || "/onebot/event"}`;
    const embyUrl = `${origin}${paths.emby_webhook || "/api/emby/webhook"}`;
    let content = "";

    if (tab === "telegram") {
      const cfg = config.telegram || {};
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("bell", 19)}</span>
            <div><h2>Telegram 通知</h2><p>通过 Telegram Bot 推送任务完成和 Emby 事件通知。</p></div>
          </div>
        </div>
        <form id="telegram-form" class="form-stack" novalidate>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>启用 Telegram 通知</strong><small>开启后开始推送通知；关闭时保留已填写配置。</small></span>
              <input id="telegram-enabled" name="enabled" type="checkbox" ${cfg.enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="field">
            <label for="telegram-chat-id">Chat ID</label>
            <input id="telegram-chat-id" name="chat_id" type="text" value="${esc(cfg.chat_id || "")}" placeholder="接收消息的 Chat ID" spellcheck="false" autocomplete="off">
            <span class="help">个人私聊、群组或频道的 Chat ID。</span>
          </div>
          <div class="field">
            <label for="telegram-token">Bot Token</label>
            <div class="input-wrap">
              <input id="telegram-token" name="token" type="password" maxlength="512" value="${esc(cfg.token || "")}" autocomplete="off" placeholder="123456:ABC...">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="telegram-token" aria-label="显示 Telegram Bot Token">${icon("eye", 17)}</button>
            </div>
            <span class="help">在 Telegram 找 @BotFather 创建机器人后获得 Token；项目代理会用于 Telegram 请求。</span>
          </div>
          <div class="form-error" id="telegram-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-telegram">${icon("pulse", 16)}测试通知</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 Telegram 配置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "wecom") {
      const cfg = config.wecom || {};
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("globe", 19)}</span>
            <div><h2>企业微信通知与互动</h2><p>使用企业微信自建应用推送消息，并可接收回调指令。</p></div>
          </div>
        </div>
        <form id="wecom-form" class="form-stack" novalidate>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>启用企业微信通知</strong><small>开启后向接收用户推送消息，并允许企业微信指令互动；关闭时保留已填写配置。</small></span>
              <input id="wecom-enabled" name="enabled" type="checkbox" ${cfg.enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="wecom-corp-id">企业 ID（CorpID）</label>
              <input id="wecom-corp-id" name="corp_id" type="text" value="${esc(cfg.corp_id || "")}" placeholder="ww 开头的企业 ID" spellcheck="false" autocomplete="off">
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="wecom-agent-id">应用 Agent ID</label>
              <input id="wecom-agent-id" name="agent_id" type="text" value="${esc(cfg.agent_id || "")}" placeholder="自建应用的 Agent ID" spellcheck="false" autocomplete="off">
            </div>
            <div class="field">
              <label for="wecom-to-user">接收用户</label>
              <input id="wecom-to-user" name="to_user" type="text" value="${esc(cfg.to_user || "@all")}" placeholder="@all 或用户 ID" spellcheck="false" autocomplete="off">
              <span class="help">填写 <code>@all</code> 或用逗号分隔的用户 ID。</span>
            </div>
          </div>
          <div class="field">
            <label for="wecom-secret">应用 Secret</label>
            <div class="input-wrap">
              <input id="wecom-secret" name="secret" type="password" maxlength="512" value="${esc(cfg.secret || "")}" autocomplete="off" placeholder="自建应用的 Secret">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="wecom-secret" aria-label="显示企业微信应用 Secret">${icon("eye", 17)}</button>
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="wecom-api-url">企业微信 API 地址</label>
              <input id="wecom-api-url" name="api_url" type="url" value="${esc(cfg.api_url || "https://qyapi.weixin.qq.com")}" placeholder="https://qyapi.weixin.qq.com" spellcheck="false" autocomplete="off">
            </div>
            <div class="field">
              <label for="wecom-token">回调 Token</label>
              <input id="wecom-token" name="token" type="text" maxlength="256" value="${esc(cfg.token || "")}" placeholder="接收消息服务器配置的 Token" spellcheck="false" autocomplete="off">
              <span class="help">仅配置通知时可留空；互动需要填写。</span>
            </div>
          </div>
          <div class="field">
            <label for="wecom-aes-key">回调 EncodingAESKey</label>
            <input id="wecom-aes-key" name="encoding_aes_key" type="text" maxlength="43" value="${esc(cfg.encoding_aes_key || "")}" placeholder="43 位 EncodingAESKey" spellcheck="false" autocomplete="off">
            <span class="help">与企业微信后台「接收消息服务器配置」保持一致；与回调 Token 同时填写。</span>
          </div>
          <div class="field">
            <label>企业微信回调地址</label>
            <div class="callback-row">
              <code id="wecom-callback-url">${esc(wecomUrl)}</code>
              <button class="btn btn-secondary btn-sm" type="button" data-action="copy-notification-url" data-target="wecom-callback-url">${icon("link", 14)}复制</button>
            </div>
            <span class="help">在自建应用的「接收消息」中填写此 URL，并设置同一个 Token 与 EncodingAESKey。服务器需要可从企业微信访问。</span>
          </div>
          <div class="form-error" id="wecom-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-wecom">${icon("pulse", 16)}测试通知</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存企业微信配置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "qq") {
      const cfg = config.qq || {};
      const qqCallbackUrl = `${qqUrl}?token=${encodeURIComponent(cfg.event_token || "")}`;
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("bell", 19)}</span>
            <div><h2>QQ 通知与互动</h2><p>通过 OneBot HTTP 服务向 QQ 群或私聊发送消息，也可以接收指令。</p></div>
          </div>
        </div>
        <form id="qq-form" class="form-stack" novalidate>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>启用 QQ 通知</strong><small>开启后向目标群或 QQ 号推送消息，并允许 OneBot 指令互动；关闭时保留已填写配置。</small></span>
              <input id="qq-enabled" name="enabled" type="checkbox" ${cfg.enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="qq-target-type">目标类型</label>
              <select id="qq-target-type" name="target_type">
                <option value="group" ${cfg.target_type !== "private" ? "selected" : ""}>群聊</option>
                <option value="private" ${cfg.target_type === "private" ? "selected" : ""}>私聊</option>
              </select>
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="qq-api-url">OneBot HTTP 服务地址</label>
              <input id="qq-api-url" name="api_url" type="url" value="${esc(cfg.api_url || "http://127.0.0.1:3000")}" placeholder="http://127.0.0.1:3000" spellcheck="false" autocomplete="off">
              <span class="help">NapCat / Lagrange / LLOneBot 的 OneBot v11 HTTP 地址，从容器内可访问。</span>
            </div>
            <div class="field">
              <label for="qq-target">目标群号 / QQ 号</label>
              <input id="qq-target" name="target" type="text" value="${esc(cfg.target || "")}" placeholder="群号或私聊 QQ 号" spellcheck="false" autocomplete="off">
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="qq-access-token">OneBot Access Token</label>
              <div class="input-wrap">
                <input id="qq-access-token" name="access_token" type="password" maxlength="512" value="${esc(cfg.access_token || "")}" autocomplete="off" placeholder="OneBot HTTP 访问 Token">
                <button class="input-affix" type="button" data-action="toggle-password" data-target="qq-access-token" aria-label="显示 OneBot Access Token">${icon("eye", 17)}</button>
              </div>
            </div>
            <div class="field">
              <label for="qq-admin">管理 QQ（互动指令）</label>
              <input id="qq-admin" name="admin" type="text" value="${esc(cfg.admin || "")}" placeholder="允许操作机器人的 QQ 号" spellcheck="false" autocomplete="off">
              <span class="help">填写后只有该 QQ 号的私聊或群消息可以执行指令。</span>
            </div>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="qq-event-token">事件回调 Token</label>
              <input id="qq-event-token" name="event_token" type="text" maxlength="256" value="${esc(cfg.event_token || "")}" placeholder="保存后自动生成，也可以自行填写" spellcheck="false" autocomplete="off">
            </div>
            <div class="field">
              <label>OneBot 事件回调地址</label>
              <div class="callback-row">
                <code id="qq-event-url">${esc(qqCallbackUrl)}</code>
                <button class="btn btn-secondary btn-sm" type="button" data-action="copy-notification-url" data-target="qq-event-url">${icon("link", 14)}复制</button>
              </div>
              <span class="help">事件回调 Token 留空时，保存配置后会自动生成，完整回调地址会同步更新。</span>
            </div>
          </div>
          <div class="form-error" id="qq-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-qq">${icon("pulse", 16)}测试通知</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 QQ 配置</button>
          </div>
        </form>
      </section>`;
    } else if (tab === "emby") {
      const cfg = config.emby || {};
      const embyCallbackUrl = `${embyUrl}?token=${encodeURIComponent(cfg.token || "")}`;
      const selected = new Set(cfg.events || []);
      const eventLabels = [
        ["added", "入库"],
        ["play", "播放"],
        ["stop", "暂停/停止"],
        ["deleted", "删除"],
      ];
      const checks = eventLabels
        .map(
          ([value, label]) =>
            `<label class="check-row"><input type="checkbox" name="emby_event" value="${value}" ${selected.has(value) ? "checked" : ""}><span>${label}</span></label>`
        )
        .join("");
      content = `<section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("server", 19)}</span>
            <div><h2>Emby 事件通知</h2><p>接收 Emby Webhooks 事件，并转发到已启用的 Telegram、企业微信和 QQ 通知渠道。</p></div>
          </div>
        </div>
        <div class="inline-note">${icon("info", 15)}<span>Emby 服务器地址和 API Key 请在「设置 → Emby」中填写；这里配置的是 Emby Webhook 通知。</span></div>
        <form id="emby-notify-form" class="form-stack" novalidate>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>启用 Emby 事件通知</strong><small>开启后才会接收 Emby Webhook；关闭时保留已填写配置。</small></span>
              <input id="emby-notify-enabled" name="enabled" type="checkbox" ${cfg.enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="field">
            <label for="emby-notify-token">Webhook Token</label>
            <input id="emby-notify-token" name="token" type="text" maxlength="256" value="${esc(cfg.token || "")}" placeholder="保存后自动生成，也可以自行填写" spellcheck="false" autocomplete="off">
          </div>
          <div class="field">
            <label>Emby Webhook 地址</label>
            <div class="callback-row">
              <code id="emby-webhook-url">${esc(embyCallbackUrl)}</code>
              <button class="btn btn-secondary btn-sm" type="button" data-action="copy-notification-url" data-target="emby-webhook-url">${icon("link", 14)}复制</button>
            </div>
            <span class="help">在 Emby 的 Webhooks 插件中直接填写此地址；保存时 Token 留空会自动生成。</span>
          </div>
          <div class="field">
            <label>通知事件</label>
            <div class="check-row-group">${checks}</div>
            <span class="help">选择需要转发的 Emby 事件。</span>
          </div>
          <div class="form-error" id="emby-notify-form-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-secondary" type="button" data-action="test-emby-notify">${icon("pulse", 16)}测试通知</button>
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存 Emby 通知</button>
          </div>
        </form>
      </section>`;
    }

    return `<div class="settings-page">
      <div class="sync-tabbar settings-tabbar" role="tablist" aria-label="消息通知分类">${tabsHtml}</div>
      ${content}
    </div>`;
  }


  // ------------------------------------------------------------------ 115 account

  function p115QrMeta(status) {
    if (status === "scanned") return { tone: "info", label: "已扫码" };
    if (status === "expired") return { tone: "warning", label: "已过期" };
    if (status === "canceled") return { tone: "warning", label: "已取消" };
    if (status === "error") return { tone: "danger", label: "登录失败" };
    return { tone: "muted", label: "等待扫码" };
  }

  function p115AvatarHtml(account) {
    const name = account.user_name || "115 用户";
    const initial = Array.from(name)[0] || "1";
    const image = account.avatar
      ? `<img class="p115-avatar-img" src="${esc(account.avatar)}" alt="" referrerpolicy="no-referrer">`
      : "";
    return `<div class="p115-avatar" aria-hidden="true"><span>${esc(initial)}</span>${image}</div>`;
  }

  function p115LoginCardHtml(account) {
    const qr = state.p115Qr;
    const selectedApp = qr?.app || account.default_app || "android";
    const devices = Array.isArray(account.devices) ? account.devices : [];
    const options = devices
      .map(
        (device) =>
          `<option value="${esc(device.key)}" ${device.key === selectedApp ? "selected" : ""}>${esc(device.label)}</option>`
      )
      .join("");
    const meta = qr ? p115QrMeta(qr.status) : null;
    const qrBlock = qr
      ? `<div class="p115-qr-panel">
          <div class="p115-qr-image"><img src="${esc(qr.image)}" alt="115 登录二维码"></div>
          <div class="p115-qr-copy">
            <span class="badge badge-${meta.tone}">${esc(meta.label)}</span>
            <h3>${qr.status === "scanned" ? "请在手机上确认登录" : qr.status === "waiting" ? "请使用 115 App 扫码" : "当前二维码已失效"}</h3>
            <p>${esc(qr.message || meta.label)}</p>
            <p class="help">二维码有效期约 5 分钟。登录完成后页面会自动刷新账号信息。</p>
            <div class="inline-actions">
              <button class="btn btn-secondary btn-sm" type="button" data-action="cancel-p115-qr">${icon("x", 15)}取消登录</button>
            </div>
          </div>
        </div>`
      : `<div class="p115-qr-placeholder">
          <span class="empty-icon">${icon("qrCode", 30)}</span>
          <h3>等待生成二维码</h3>
          <p>选择登录设备后点击「生成登录二维码」。</p>
        </div>`;
    return `<section class="panel p115-card">
      <div class="card-title-row">
        <div class="card-title">
          <span class="card-title-icon">${icon("qrCode", 19)}</span>
          <div><h2>登录 115 账号</h2><p>选择登录设备，使用 115 App 扫码并确认登录。</p></div>
        </div>
      </div>
      <form id="p115-qr-form" class="p115-login-form" novalidate>
        <div class="field p115-device-field">
          <label for="p115-app">登录设备</label>
          <div class="p115-device-control">
            <select id="p115-app" name="app">${options}</select>
            <button class="btn btn-primary" type="submit">${icon("qrCode", 17)}${qr ? "重新生成二维码" : "生成登录二维码"}</button>
          </div>
          <span class="help">扫描确认后，登录会话会绑定到所选设备。默认推荐「115生活_安卓端」。</span>
        </div>
      </form>
      ${qrBlock}
    </section>`;
  }

  function p115GuideCardHtml() {
    return `<section class="panel p115-card">
      <div class="card-title-row">
        <div class="card-title">
          <span class="card-title-icon mint">${icon("shield", 19)}</span>
          <div><h2>扫码登录说明</h2><p>登录一次后，所有 115 媒体库都会使用这个账号。</p></div>
        </div>
      </div>
      <ol class="p115-steps">
        <li><span class="p115-step-num">1</span><div><strong>选择登录设备</strong><p>可选网页端、安卓端、苹果端、电视端或小程序等。</p></div></li>
        <li><span class="p115-step-num">2</span><div><strong>生成二维码</strong><p>点击按钮后，在手机上打开 115 App 的扫一扫。</p></div></li>
        <li><span class="p115-step-num">3</span><div><strong>确认登录</strong><p>手机上确认后，页面会自动获取头像、会员和容量信息。</p></div></li>
      </ol>
      <div class="inline-note spaced">${icon("shield", 15)}<span>115 登录凭据单独保存在本地 <code>config/p115_account.json</code>，与管理员账号密码分开；接口不会把 Cookies 返回给浏览器。</span></div>
    </section>`;
  }

  function p115ProfileCardsHtml(account) {
    const vip = account.vip || {};
    const capacity = account.capacity || {};
    const percent = Math.max(0, Math.min(100, Number(capacity.used_percent || 0)));
    const vipLabel = vip.name || "普通用户";
    const expireText = vip.forever
      ? "永久有效"
      : vip.expire_text || (vip.is_vip ? "到期时间未获取" : "—");
    const profile = `<section class="panel p115-card p115-profile-card">
      <div class="p115-profile">
        ${p115AvatarHtml(account)}
        <div class="p115-profile-copy">
          <span class="eyebrow">115 ACCOUNT</span>
          <h2>${esc(account.user_name || "115 用户")}</h2>
          <p class="p115-uid">UID ${esc(account.user_id || "—")} · ${esc(account.device_label || account.app || "115")}</p>
          <div class="p115-badges">
            <span class="badge badge-success">已登录</span>
            <span class="badge ${vip.is_vip ? "badge-accent" : "badge-muted"}">${esc(vipLabel)}</span>
            ${vip.is_vip && expireText && expireText !== "—" ? `<span class="badge badge-muted">${vip.forever ? "永久有效" : `到期 ${esc(expireText)}`}</span>` : ""}
          </div>
        </div>
        <div class="p115-actions">
          <button class="btn btn-secondary btn-sm" type="button" data-action="view-p115-devices">${icon("devices", 15)}已登录设备</button>
          <button class="btn btn-secondary btn-sm" type="button" data-action="refresh-p115-account">${icon("refresh", 15)}刷新信息</button>
          <button class="btn btn-ghost btn-sm btn-danger-ghost" type="button" data-action="logout-p115-account">${icon("logout", 15)}退出账号</button>
        </div>
      </div>
      <div class="p115-info-grid">
        <div><span>USER ID</span><strong>${esc(account.user_id || "—")}</strong></div>
        <div><span>会员类型</span><strong>${esc(vipLabel)}</strong></div>
        <div><span>会员到期</span><strong>${esc(expireText)}</strong></div>
        <div><span>登录设备</span><strong>${esc(account.device_label || account.app || "—")}</strong></div>
      </div>
      <div class="inline-note spaced">${icon("info", 15)}<span>所有 115 媒体库会自动使用当前账号扫描与换链，不需要再单独粘贴 Cookies。需要切换账号时，退出后重新扫码即可。</span></div>
    </section>`;
    const capacityCard = `<section class="panel p115-card">
      <div class="card-title-row">
        <div class="card-title">
          <span class="card-title-icon gold">${icon("database", 19)}</span>
          <div><h2>存储容量</h2><p>115 网盘当前空间使用情况</p></div>
        </div>
      </div>
      <div class="p115-capacity-head">
        <strong>${esc(capacity.used_text || "0 B")}</strong>
        <span>已用 / 共 ${esc(capacity.total_text || "0 B")}</span>
      </div>
      <progress class="p115-progress" max="100" value="${percent}" aria-label="115 空间使用率">${percent}%</progress>
      <div class="p115-capacity-stats">
        <div><span>已用</span><strong>${esc(capacity.used_text || "0 B")}</strong></div>
        <div><span>剩余</span><strong>${esc(capacity.remaining_text || "0 B")}</strong></div>
        <div><span>总容量</span><strong>${esc(capacity.total_text || "0 B")}</strong></div>
      </div>
      ${capacity.total ? "" : `<p class="help">容量数据尚未获取，点击「刷新信息」后重试。</p>`}
    </section>`;
    return `${profile}${capacityCard}`;
  }

  function p115ViewHtml() {
    const account = state.p115;
    if (!account) return loadingPanelHtml("正在读取 115 账号信息…");
    if (!account.logged_in) {
      return `<div class="p115-grid">${p115LoginCardHtml(account)}${p115GuideCardHtml()}</div>`;
    }
    return `<div class="p115-grid">${p115ProfileCardsHtml(account)}</div>`;
  }

  function p115DevicesModalHtml(modal) {
    const devices = Array.isArray(modal.devices) ? modal.devices : [];
    const rows = devices
      .map((device) => {
        const title = device.device_type || device.name || device.ssoent || "115 设备";
        const meta = [];
        if (device.name && device.name !== title) meta.push(device.name);
        if (device.city) meta.push(device.city);
        if (device.ip) meta.push(`IP ${device.ip}`);
        if (device.login_at) meta.push(`登录时间 ${formatDateTime(device.login_at)}`);
        return `<div class="p115-device-row">
          <span class="p115-device-icon">${icon("devices", 18)}</span>
          <div class="p115-device-main">
            <div class="p115-device-title">
              <strong>${esc(title)}</strong>
              ${device.is_current ? '<span class="badge badge-success">当前设备</span>' : ""}
              ${device.is_unusual ? '<span class="badge badge-warning">异常登录</span>' : ""}
            </div>
            <div class="p115-device-meta">${esc(meta.join(" · ") || "暂无更多信息")}</div>
          </div>
          <button class="btn btn-ghost btn-sm btn-danger-ghost" type="button" data-action="logout-p115-device" data-ssoent="${esc(device.ssoent || "")}" data-label="${esc(title)}" data-current="${device.is_current ? "true" : "false"}">${device.is_current ? "退出当前" : "退出设备"}</button>
        </div>`;
      })
      .join("");
    return `<div class="modal modal-lg" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader("115 DEVICES", "已登录设备", "查看该 115 账号的登录设备，并将不需要的设备下线。")}
      <div class="modal-body">
        ${
          devices.length
            ? `<div class="p115-device-list">${rows}</div>`
            : `<div class="empty-state compact"><span class="empty-icon">${icon("devices", 22)}</span><h3>没有已登录设备</h3><p>115 未返回任何登录设备信息。</p></div>`
        }
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button>
      </div>
    </div>`;
  }

  async function openP115Devices(button = null) {
    if (button) setButtonBusy(button, true, "");
    try {
      const result = await api("/api/p115/devices");
      openModal({ type: "p115-devices", devices: result.devices || [] });
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button) setButtonBusy(button, false);
    }
  }

  function confirmP115DeviceLogout(button) {
    const ssoent = button.dataset.ssoent || "";
    const label = button.dataset.label || "该设备";
    const current = button.dataset.current === "true";
    if (!ssoent) return;
    openConfirm({
      eyebrow: "DEVICE LOGOUT",
      title: current ? "退出当前设备" : "退出登录设备",
      html: current
        ? `将退出「<strong>${esc(label)}</strong>」并结束 Strmbank 当前使用的 115 登录会话，之后需要重新扫码登录。`
        : `将把「<strong>${esc(label)}</strong>」从 115 账号下线，该设备后续需要重新登录。`,
      confirmLabel: current ? "退出当前设备" : "退出设备",
      danger: true,
      onConfirm: async () => {
        const result = await api("/api/p115/devices/logout", {
          method: "POST",
          body: { ssoent },
        });
        if (result.account && !result.account.logged_in) {
          stopP115Polling();
          state.p115Qr = null;
          state.p115 = result.account;
          state.p115LoggedIn = false;
          showToast("已退出当前设备，请重新扫码登录", "info");
          render();
          return;
        }
        showToast("设备已退出", "success");
        await openP115Devices();
      },
    });
  }

  function stopP115Polling() {
    if (state.p115QrTimer) {
      window.clearTimeout(state.p115QrTimer);
      state.p115QrTimer = null;
    }
    state.p115QrPolling = false;
  }

  function scheduleP115Polling(delay = 1500) {
    if (!state.user || state.view !== "p115" || !state.p115Qr) return;
    if (!["waiting", "scanned"].includes(state.p115Qr.status)) return;
    if (state.p115QrTimer) window.clearTimeout(state.p115QrTimer);
    state.p115QrTimer = window.setTimeout(pollP115Qr, delay);
  }

  async function pollP115Qr() {
    state.p115QrTimer = null;
    const qr = state.p115Qr;
    if (!qr || state.p115QrPolling || state.view !== "p115" || !state.user) return;
    state.p115QrPolling = true;
    try {
      const result = await api(`/api/p115/qrcode/${qr.session_id}`);
      if (state.p115Qr !== qr) return;
      if (result.status === "logged_in" && result.account) {
        stopP115Polling();
        state.p115Qr = null;
        state.p115 = result.account;
        state.p115LoggedIn = true;
        showToast("115 账号登录成功", "success");
        render();
        return;
      }
      const nextStatus = result.status || "error";
      const nextQr = { ...qr, status: nextStatus, message: result.message || qr.message || "" };
      state.p115Qr = nextQr;
      if (["waiting", "scanned"].includes(nextStatus)) {
        if (nextStatus !== qr.status) render();
        scheduleP115Polling(1500);
        return;
      }
      render();
    } catch (error) {
      if (error.status === 401) return;
      if (state.p115Qr === qr) {
        state.p115Qr = { ...qr, status: "error", message: error.message };
        render();
      }
    } finally {
      state.p115QrPolling = false;
    }
  }

  async function submitP115Qr(form) {
    const button = form.querySelector('button[type="submit"]');
    const app = form.elements.app ? form.elements.app.value : "android";
    setButtonBusy(button, true, "正在生成…");
    try {
      const result = await api("/api/p115/qrcode", { method: "POST", body: { app } });
      stopP115Polling();
      state.p115Qr = {
        ...result.qr,
        status: "waiting",
        message: "请使用 115 App 扫描二维码",
      };
      render();
      scheduleP115Polling(1200);
    } catch (error) {
      if (error.status !== 401) {
        showToast(error.message, "error");
        setButtonBusy(button, false);
      }
    }
  }

  function cancelP115Qr() {
    stopP115Polling();
    state.p115Qr = null;
    render();
  }

  async function refreshP115Account(button) {
    setButtonBusy(button, true, "");
    try {
      const result = await api("/api/p115/refresh", { method: "POST" });
      state.p115 = result.account;
      state.p115LoggedIn = Boolean(result.account?.logged_in);
      showToast("115 账号信息已刷新", "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        showToast(error.message, "error");
        setButtonBusy(button, false);
      }
    }
  }

  function confirmP115Logout() {
    openConfirm({
      title: "退出 115 账号",
      html: `退出后，115 媒体库扫描和 6086 播放网关换链会暂停，已生成的 <code>.strm</code> 文件仍会保留。之后可以重新扫码登录。`,
      confirmLabel: "退出 115 账号",
      danger: true,
      onConfirm: async () => {
        stopP115Polling();
        const result = await api("/api/p115/logout", { method: "POST" });
        state.p115Qr = null;
        state.p115 = result.account;
        state.p115LoggedIn = Boolean(result.account?.logged_in);
        showToast("已退出 115 账号", "info");
        render();
      },
    });
  }

  // ------------------------------------------------------------------ view data

  async function loadViewData(view) {
    if (view === "dashboard") {
      const data = await api("/api/dashboard");
      state.dashboard = data;
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "libraries") {
      const data = await api("/api/libraries");
      state.libraries = data.libraries || [];
      state.p115LoggedIn = Boolean(data.p115_logged_in);
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "sync") {
      const data = await api("/api/sync");
      state.sync = data;
      state.p115LoggedIn = Boolean(data.p115_logged_in);
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "p115") {
      const data = await api("/api/p115/account");
      state.p115 = data.account;
      state.p115LoggedIn = Boolean(data.account?.logged_in);
      if (state.p115LoggedIn) {
        stopP115Polling();
        state.p115Qr = null;
      }
      if (
        state.p115LoggedIn &&
        Number(state.p115?.profile_version || 0) < P115_PROFILE_VERSION
      ) {
        try {
          const refreshed = await api("/api/p115/refresh", { method: "POST" });
          state.p115 = refreshed.account;
          state.p115LoggedIn = Boolean(refreshed.account?.logged_in);
        } catch (error) {
          if (error.status === 401) throw error;
        }
      }
    } else if (view === "runs") {
      const data = await api("/api/runs?limit=100");
      state.runs = data.runs || [];
      data.runs.filter((run) => run.status === "running").forEach((run) => watchRun(run.id));
    } else if (view === "settings") {
      const settingsData = await api("/api/settings");
      setSettings(settingsData.settings);
    } else if (view === "notifications") {
      const data = await api("/api/notifications");
      state.notifications = data;
    } else if (view === "organizer") {
      const data = await api("/api/organizer");
      state.organizer = data;
    }
  }

  async function loadAndRender(view, showLoader = true) {
    if (!VIEW_META[view]) view = "dashboard";
    const token = ++state.loadToken;
    state.view = view;
    state.loadError = null;
    if (view !== "p115" && state.p115Qr) {
      stopP115Polling();
      state.p115Qr = null;
    }
    if (showLoader) {
      state.loadingView = true;
      render();
    }
    let failure = null;
    try {
      await loadViewData(view);
    } catch (error) {
      failure = error;
    }
    if (token !== state.loadToken || !state.user) return;
    state.loadingView = false;
    if (failure && failure.status !== 401) state.loadError = failure.message;
    render();
  }

  async function reloadAfterChange() {
    if (!state.user) return;
    const token = ++state.loadToken;
    try {
      await loadViewData(state.view);
      if (token === state.loadToken) state.loadError = null;
    } catch (error) {
      if (token === state.loadToken && error.status !== 401) state.loadError = error.message;
    }
    if (state.user && token === state.loadToken) {
      state.loadingView = false;
      render();
    }
  }

  async function refreshCurrentView(showLoader = true) {
    if (!state.user) return;
    await loadAndRender(state.view, showLoader);
  }

  async function afterAuth() {
    const target = viewFromHash();
    state.view = target;
    state.loadingView = false;
    state.loadError = null;
    state.watchedRuns = new Set();
    stopPolling();
    if (location.hash !== `#/${target}`) {
      history.replaceState(null, "", `#/${target}`);
    }
    await loadAndRender(target, true);
  }

  // ------------------------------------------------------------------ run polling

  function startPoller() {
    if (state.pollTimer) return;
    state.pollTimer = window.setInterval(pollWatchedRuns, 1200);
  }

  function stopPolling() {
    if (state.pollTimer) {
      window.clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function watchRun(runId) {
    if (!runId) return;
    state.watchedRuns.add(Number(runId));
    startPoller();
  }

  async function pollWatchedRuns() {
    if (state.polling || !state.user) return;
    state.polling = true;
    let finishedAny = false;
    try {
      for (const runId of Array.from(state.watchedRuns)) {
        if (!state.user) break;
        let payload;
        try {
          payload = await api(`/api/runs/${runId}`, { skipAuth: true });
        } catch (error) {
          if (error.status === 404 || error.status === 401) {
            state.watchedRuns.delete(runId);
            if (error.status === 401) handleAuthLost();
            continue;
          }
          throw error;
        }
        const run = payload.run;
        if (!run || run.status === "running") continue;
        state.watchedRuns.delete(run.id);
        finishedAny = true;
        if (state.modal?.type === "run" && state.modal.run?.id === run.id) {
          state.modal.run = run;
          renderModal();
        }
        const toastType = run.status === "success" ? "success" : run.status === "partial" ? "warning" : "error";
        const statusText = run.status === "success" ? "完成" : run.status === "partial" ? "部分完成" : "失败";
        showToast(`「${run.library_name}」${modeLabel(run)}${statusText}：${run.message || "已结束"}`, toastType);
      }
      if (finishedAny && state.user && ["dashboard", "libraries", "runs", "sync"].includes(state.view)) {
        await reloadAfterChange();
      }
    } catch (error) {
      if (error.status !== 401 && state.user) {
        console.error("轮询任务状态失败：", error);
      }
    } finally {
      state.polling = false;
      if (state.watchedRuns.size === 0) stopPolling();
    }
  }

  // ------------------------------------------------------------------ actions: auth

  function setFormError(id, message) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = message || "";
    el.hidden = !message;
  }

  function setButtonBusy(button, busy, busyText = "处理中…") {
    if (!button) return;
    if (busy) {
      if (!button.dataset.original) button.dataset.original = button.innerHTML;
      button.disabled = true;
      button.innerHTML = `<span class="spinner"></span>${busyText ? esc(busyText) : ""}`;
    } else {
      button.disabled = false;
      if (button.dataset.original) {
        button.innerHTML = button.dataset.original;
        delete button.dataset.original;
      }
    }
  }

  async function submitLogin(form) {
    setFormError("auth-error", "");
    const username = form.elements.username.value.trim();
    const password = form.elements.password.value;
    if (!username || !password) {
      setFormError("auth-error", "请输入用户名和密码");
      return;
    }
    const button = form.querySelector('button[type="submit"]');
    setButtonBusy(button, true, "正在登录…");
    try {
      const result = await api("/api/login", {
        method: "POST",
        body: { username, password },
        skipAuth: true,
      });
      applySession(result);
      showToast(`欢迎回来，${result.user.username}`, "success");
      await afterAuth();
    } catch (error) {
      if (error.status !== 401) setFormError("auth-error", error.message);
      else setFormError("auth-error", error.message);
      setButtonBusy(button, false);
    }
  }

  async function submitSetup(form) {
    setFormError("auth-error", "");
    const username = form.elements.username.value.trim();
    const password = form.elements.password.value;
    const password2 = form.elements.password2.value;
    if (!username) {
      setFormError("auth-error", "请输入管理员账号");
      return;
    }
    if (!/^[A-Za-z0-9_.-]{3,32}$/.test(username)) {
      setFormError("auth-error", "用户名需为 3–32 位，仅限字母、数字、点、下划线和短横线");
      return;
    }
    if (!passwordLooksValid(password) || password.length > 128) {
      setFormError("auth-error", "密码需为 8–128 位，并同时包含字母和数字");
      return;
    }
    if (password !== password2) {
      setFormError("auth-error", "两次输入的密码不一致");
      return;
    }
    const button = form.querySelector('button[type="submit"]');
    setButtonBusy(button, true, "正在建立影栈…");
    try {
      const result = await api("/api/setup", {
        method: "POST",
        body: {
          username,
          password,
        },
        skipAuth: true,
      });
      applySession(result);
      showToast("初始化完成，欢迎使用影栈", "success");
      await afterAuth();
    } catch (error) {
      setFormError("auth-error", error.message);
      setButtonBusy(button, false);
    }
  }

  async function handleLogout(button) {
    setButtonBusy(button, true, "");
    try {
      await api("/api/logout", { method: "POST" });
    } catch (error) {
      /* The local session is cleared even when the request races an expired session. */
    }
    stopPolling();
    stopP115Polling();
    state.watchedRuns = new Set();
    state.user = null;
    state.csrf = null;
    state.loadingView = false;
    state.loadError = null;
    state.modal = null;
    state.lastFocus = null;
    renderModal();
    state.dashboard = null;
    state.libraries = [];
    state.runs = [];
    state.p115 = null;
    state.p115Qr = null;
    state.p115LoggedIn = false;
    if (state.boot) state.boot.initialized = true;
    history.replaceState(null, "", location.pathname);
    render();
    showToast("已退出登录", "info");
  }

  // ------------------------------------------------------------------ actions: libraries

  function openLibraryCreate() {
    openModal({ type: "library", mode: "create", library: null });
  }

  function openLibraryEdit(id) {
    const library = state.libraries.find((item) => item.id === id);
    if (!library) {
      showToast("媒体库数据已刷新，请重试", "warning");
      return;
    }
    openModal({ type: "library", mode: "edit", library });
  }

  function openDeleteLibrary(library) {
    openConfirm({
      title: "删除媒体库",
      html: `将删除媒体库「<strong>${esc(library.name)}</strong>」的配置与生成记录。媒体目录中已生成的 <code>.strm</code> 文件会保留，源文件不会受影响。`,
      confirmLabel: "删除媒体库",
      danger: true,
      onConfirm: async () => {
        await api(`/api/libraries/${library.id}`, { method: "DELETE" });
        showToast(`媒体库「${library.name}」已删除`, "success");
        await reloadAfterChange();
      },
    });
  }

  async function submitLibrary(form) {
    setFormError("library-form-error", "");
    const modal = state.modal;
    if (!modal || modal.type !== "library") return;
    const elements = form.elements;
    const editing = modal.mode === "edit" && modal.library;
    const sourceType = form.querySelector('input[name="source_type"]:checked')?.value || "openlist";
    const is115 = sourceType === "p115";
    const enteredSecret = elements.source_password.value;
    const clearChecked = Boolean(elements.clear_source_password?.checked);
    const payload = {
      name: elements.name.value.trim(),
      source_type: sourceType,
      source_url: is115 ? "" : elements.source_url.value.trim(),
      source_path: elements.source_path.value.trim(),
      source_username: is115 ? "" : elements.source_username.value.trim(),
      source_password: is115 ? "" : enteredSecret,
      clear_source_password: is115 ? false : clearChecked && !enteredSecret,
      output_dir: elements.output_dir.value.trim(),
      base_url: is115 ? "" : elements.base_url.value.trim(),
      query_string: is115 ? "" : elements.query_string.value.trim(),
      url_mode: is115 ? "gateway" : (form.querySelector('input[name="url_mode"]:checked')?.value || "direct"),
      extensions: elements.extensions.value.trim(),
      exclude_patterns: elements.exclude_patterns.value,
      overwrite: elements.overwrite.checked,
      delete_orphans: elements.delete_orphans.checked,
      enabled: elements.enabled.checked,
      interval_minutes: Number(elements.interval_minutes.value || 0),
    };
    if (!payload.name) return setFormError("library-form-error", "请填写媒体库名称");
    if (!payload.output_dir) return setFormError("library-form-error", "请填写 STRM 输出目录");
    if (is115) {
      if (!payload.source_path) return setFormError("library-form-error", "请填写 115 来源路径");
      if (!editing && !state.p115LoggedIn) {
        return setFormError("library-form-error", "请先在左侧「账号登陆」中扫码登录 115 账号");
      }
    } else {
      if (!payload.source_url) return setFormError("library-form-error", "请填写来源服务地址");
      if (!payload.base_url) return setFormError("library-form-error", "请填写媒体源地址");
    }
    if (!Number.isInteger(payload.interval_minutes) || payload.interval_minutes < 0 || payload.interval_minutes > 10080) {
      return setFormError("library-form-error", "自动生成周期需为 0–10080 之间的整数分钟");
    }
    const button = form.querySelector('button[type="submit"]');
    setButtonBusy(button, true, "保存中…");
    try {
      if (editing) {
        await api(`/api/libraries/${modal.library.id}`, { method: "PUT", body: payload });
      } else {
        await api("/api/libraries", { method: "POST", body: payload });
      }
      closeModal();
      showToast(editing ? "媒体库已更新" : "媒体库已创建", "success");
      await reloadAfterChange();
    } catch (error) {
      if (error.status !== 401) {
        setFormError("library-form-error", error.message);
        setButtonBusy(button, false);
      }
    }
  }

  async function startLibraryRun(libraryId, dryRun, button) {
    setButtonBusy(button, true, "启动中…");
    try {
      const result = await api(`/api/libraries/${libraryId}/run`, {
        method: "POST",
        body: { dry_run: dryRun },
      });
      watchRun(result.run_id);
      showToast("生成任务已启动", "info");
      await reloadAfterChange();
    } catch (error) {
      if (error.status !== 401) {
        showToast(error.message, "error");
        if (["run_busy", "library_running", "not_found"].includes(error.code)) {
          await reloadAfterChange();
          return;
        }
      }
      setButtonBusy(button, false);
    }
  }

  async function openRunDetail(runId) {
    try {
      const payload = await api(`/api/runs/${runId}`);
      openModal({ type: "run", run: payload.run });
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    }
  }

  // ------------------------------------------------------------------ actions: settings

  async function submitPassword(form) {
    setFormError("password-form-error", "");
    const current_password = form.elements.current_password.value;
    const new_password = form.elements.new_password.value;
    const new_password2 = form.elements.new_password2.value;
    if (!current_password) return setFormError("password-form-error", "请输入当前密码");
    if (!passwordLooksValid(new_password) || new_password.length > 128) {
      return setFormError("password-form-error", "新密码需为 8–128 位，并同时包含字母和数字");
    }
    if (new_password !== new_password2) {
      return setFormError("password-form-error", "两次输入的新密码不一致");
    }
    if (new_password === current_password) {
      return setFormError("password-form-error", "新密码请与当前密码区分");
    }
    const button = form.querySelector('button[type="submit"]');
    setButtonBusy(button, true, "更新中…");
    try {
      const result = await api("/api/settings/password", {
        method: "POST",
        body: { current_password, new_password },
      });
      state.csrf = result.csrf;
      form.reset();
      showToast("密码已更新，其他设备上的登录会话已失效", "success");
      setButtonBusy(button, false);
    } catch (error) {
      if (error.status !== 401) {
        setFormError("password-form-error", error.message);
        setButtonBusy(button, false);
      }
    }
  }

  async function saveSettingsSection(form, fields, errorId, successMessage) {
    setFormError(errorId, "");
    const body = {};
    for (const fieldName of fields) {
      const input = form.elements[fieldName];
      if (!input) continue;
      body[fieldName] =
        input.type === "checkbox"
          ? input.checked
            ? "true"
            : "false"
          : String(input.value || "").trim();
    }
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const result = await api("/api/settings", {
        method: "PUT",
        body,
      });
      setSettings(result.settings);
      showToast(successMessage, "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        setFormError(errorId, error.message);
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  async function submitTmdb(form) {
    await saveSettingsSection(
      form,
      ["tmdb_base_url", "tmdb_image_url", "tmdb_language", "tmdb_api_key"],
      "tmdb-form-error",
      "TMDB 设置已保存"
    );
  }

  async function submitMetatube(form) {
    await saveSettingsSection(
      form,
      ["metatube_enabled", "metatube_server", "metatube_token"],
      "metatube-form-error",
      "MetaTube 设置已保存"
    );
  }

  async function submitProxy(form) {
    await saveSettingsSection(
      form,
      ["project_proxy"],
      "proxy-form-error",
      "项目代理已保存"
    );
  }

  async function submitStrmConfig(form) {
    await saveSettingsSection(
      form,
      [
        "gateway_public_url",
        "strm_format",
        "strm_keep_ext",
        "strm_exist",
      ],
      "strm-form-error",
      "STRM 设置已保存"
    );
  }

  async function submitEmbyConfig(form) {
    await saveSettingsSection(
      form,
      ["emby_url", "emby_api_key"],
      "emby-form-error",
      "Emby 设置已保存"
    );
  }

  async function submitAdmin(form) {
    setFormError("admin-form-error", "");
    const username = form.elements.username.value.trim();
    const current_password = form.elements.current_password.value;
    const new_password = form.elements.new_password.value;
    const new_password2 = form.elements.new_password2.value;
    const currentUsername =
      state.settings?.admin_username || state.user?.username || "";
    if (!/^[A-Za-z0-9_.-]{3,32}$/.test(username)) {
      return setFormError(
        "admin-form-error",
        "管理员账号需为 3–32 位，仅限字母、数字、点、下划线和短横线"
      );
    }
    if (!current_password) {
      return setFormError("admin-form-error", "请输入当前密码");
    }
    if (new_password) {
      if (!passwordLooksValid(new_password) || new_password.length > 128) {
        return setFormError(
          "admin-form-error",
          "新密码需为 8–128 位，并同时包含字母和数字"
        );
      }
      if (new_password !== new_password2) {
        return setFormError("admin-form-error", "两次输入的新密码不一致");
      }
      if (new_password === current_password) {
        return setFormError("admin-form-error", "新密码请与当前密码区分");
      }
    } else if (new_password2) {
      return setFormError("admin-form-error", "两次输入的新密码不一致");
    }
    if (username === currentUsername && !new_password) {
      return setFormError("admin-form-error", "请修改管理员账号或填写新密码");
    }
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const result = await api("/api/settings/admin", {
        method: "POST",
        body: {
          current_password,
          new_username: username,
          new_password,
        },
      });
      state.csrf = result.csrf;
      state.user = { ...(state.user || {}), username: result.user.username };
      if (result.settings) setSettings(result.settings);
      showToast("管理员账号与密码已更新", "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        setFormError("admin-form-error", error.message);
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  async function testTmdbSettings(button) {
    const form = document.getElementById("tmdb-form");
    if (!form) return;
    const tmdb_api_key = form.elements.tmdb_api_key.value.trim();
    const tmdb_base_url = form.elements.tmdb_base_url.value.trim();
    const tmdb_language = form.elements.tmdb_language.value;
    const project_proxy = state.settings?.project_proxy || "";
    if (!tmdb_api_key) {
      showToast("请先填写 TMDB API Key", "warning");
      return;
    }
    setButtonBusy(button, true, "测试中…");
    try {
      const result = await api("/api/settings/tmdb/test", {
        method: "POST",
        body: {
          tmdb_api_key,
          tmdb_base_url,
          tmdb_language,
          project_proxy,
        },
      });
      showToast(result.message || "TMDB 连接成功", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function testProxySettings(button) {
    const form = document.getElementById("proxy-form");
    if (!form) return;
    const project_proxy = form.elements.project_proxy.value.trim();
    if (!project_proxy) {
      showToast("请先填写项目代理地址", "warning");
      return;
    }
    setButtonBusy(button, true, "测试中…");
    try {
      const result = await api("/api/settings/proxy/test", {
        method: "POST",
        body: { project_proxy },
      });
      showToast(result.message || "项目代理连接成功", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function testEmbySettings(button) {
    const form = document.getElementById("emby-form");
    if (!form) return;
    const emby_url = form.elements.emby_url.value.trim();
    const emby_api_key = form.elements.emby_api_key.value.trim();
    if (!emby_url) {
      showToast("请先填写 Emby 服务器地址", "warning");
      return;
    }
    setButtonBusy(button, true, "测试中…");
    try {
      const result = await api("/api/settings/emby/test", {
        method: "POST",
        body: { emby_url, emby_api_key },
      });
      showToast(result.message || "Emby 连接成功", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function updateStrmExample() {
    const form = document.getElementById("strm-form");
    const exampleEl = document.getElementById("strm-example");
    if (!form || !exampleEl) return;
    const example = strmExampleUrl(
      form.elements.gateway_public_url.value,
      form.elements.strm_format.value,
      form.elements.strm_keep_ext.value
    );
    exampleEl.textContent =
      example || "填写 STRM 直连域名后显示示例";
  }

  async function copyStrmExample() {
    const exampleEl = document.getElementById("strm-example");
    const text = (exampleEl?.textContent || "").trim();
    if (!text || text.startsWith("填写")) {
      showToast("请先填写 STRM 直连域名", "warning");
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      showToast("已复制 STRM 直链示例", "success");
    } catch (error) {
      showToast("复制失败，请手动选择文本", "error");
    }
  }

  function notificationSectionFromForm(form, channel) {
    const section = {
      enabled: form.elements.enabled?.checked === true,
    };
    if (channel === "telegram") {
      section.token = form.elements.token?.value.trim() || "";
      section.chat_id = form.elements.chat_id?.value.trim() || "";
    } else if (channel === "wecom") {
      for (const key of [
        "corp_id",
        "agent_id",
        "to_user",
        "secret",
        "api_url",
        "token",
        "encoding_aes_key",
      ]) {
        section[key] = form.elements[key]?.value.trim() || "";
      }
    } else if (channel === "qq") {
      for (const key of [
        "api_url",
        "target_type",
        "target",
        "access_token",
        "admin",
        "event_token",
      ]) {
        section[key] = form.elements[key]?.value.trim() || "";
      }
    } else if (channel === "emby") {
      section.token = form.elements.token?.value.trim() || "";
      section.events = Array.from(
        form.querySelectorAll('input[name="emby_event"]:checked')
      ).map((input) => input.value);
    }
    return section;
  }

  async function saveNotificationForm(form, channel, errorId, successMessage) {
    setFormError(errorId, "");
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const section = notificationSectionFromForm(form, channel);
      const data = await api("/api/notifications", {
        method: "PUT",
        body: { [channel]: section },
      });
      state.notifications = data;
      showToast(successMessage, "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        setFormError(errorId, error.message);
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  async function testNotificationChannel(channel, button) {
    const formId = {
      telegram: "telegram-form",
      wecom: "wecom-form",
      qq: "qq-form",
      emby: "emby-notify-form",
    }[channel];
    const form = document.getElementById(formId);
    if (!form) return;
    const config =
      channel === "emby" ? {} : notificationSectionFromForm(form, channel);
    if (button) setButtonBusy(button, true, "发送中…");
    try {
      const result = await api("/api/notifications/test", {
        method: "POST",
        body: { channel, config },
      });
      showToast(result.message || "测试通知已发送", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function copyNotificationUrl(targetId) {
    const target = document.getElementById(targetId);
    const text = (target?.textContent || "").trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      showToast("已复制通知地址", "success");
    } catch (error) {
      showToast("复制失败，请手动选择文本", "error");
    }
  }

  function organizerSectionFromForm(form, section) {
    const value = (name) => form.elements[name]?.value.trim() || "";
    if (section === "directories") {
      return {
        storage: "p115",
        source_dirs: value("source_dirs"),
        existing_dir: value("existing_dir"),
        redundant_dir: value("redundant_dir"),
      };
    }
    if (section === "rename") {
      return {
        movie_folder: value("movie_folder"),
        movie_file: value("movie_file"),
        tv_folder: value("tv_folder"),
        tv_file: value("tv_file"),
        adult_folder: value("adult_folder"),
        adult_file: value("adult_file"),
      };
    }
    if (section === "category") return { yaml: form.elements.yaml?.value || "" };
    if (section === "wash") {
      return { yaml: form.elements.yaml?.value || "" };
    }
    return {
      enabled: form.elements.enabled?.value === "true",
      api_url: value("api_url"),
      api_key: value("api_key"),
      model: value("model"),
    };
  }

  async function saveOrganizerForm(form, section, errorId, successMessage) {
    setFormError(errorId, "");
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const data = await api("/api/organizer", {
        method: "PUT",
        body: { [section]: organizerSectionFromForm(form, section) },
      });
      state.organizer = data;
      showToast(successMessage, "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        setFormError(errorId, error.message);
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  function createOrganizerDirectories() {
    openConfirm({
      eyebrow: "115 DIRECTORIES",
      title: "一键创建整理目录",
      html: `将在 115 网盘创建以下目录，已存在的目录会直接复用并保留其中的文件：<br><br><code>/影视整理</code><br><code>/影视整理/等待整理</code><br><code>/影视整理/存在目录</code><br><code>/影视整理/冗余目录</code><br><br>创建成功后会把这三个路径自动填入整理目录并保存当前配置。`,
      confirmLabel: "确认创建",
      onConfirm: async () => {
        const result = await api("/api/organizer/directories/create", {
          method: "POST",
          body: {},
        });
        const form = document.getElementById("organizer-directories-form");
        if (!form) return;
        form.elements.source_dirs.value =
          (result.source_dirs || [])[0] || (result.directories || [])[0] || "";
        form.elements.existing_dir.value = result.existing_dir || "";
        form.elements.redundant_dir.value = result.redundant_dir || "";
        const data = await api("/api/organizer", {
          method: "PUT",
          body: { directories: organizerSectionFromForm(form, "directories") },
        });
        state.organizer = data;
        showToast("整理目录已创建并保存", "success");
        render();
      },
    });
  }

  async function runOrganizerAction(button) {
    if (button) setButtonBusy(button, true, "整理中…");
    try {
      const data = await api("/api/organizer/run", {
        method: "POST",
        body: { dry_run: false },
      });
      state.organizer = {
        ...(state.organizer || {}),
        config: data.config,
        last_run: data.last_run,
      };
      showToast("媒体整理完成", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function testOrganizerAi(button) {
    const form = document.getElementById("organizer-ai-form");
    if (!form) return;
    if (button) setButtonBusy(button, true, "测试中…");
    try {
      const result = await api("/api/organizer/ai/test", {
        method: "POST",
        body: organizerSectionFromForm(form, "ai"),
      });
      showToast(result.message || "AI 接口连接成功", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  const renameUndoHistory = new WeakMap();

  function getRenameHistory(input) {
    let history = renameUndoHistory.get(input);
    if (!history) {
      history = {
        values: [input.value],
        index: 0,
        timer: null,
        applying: false,
      };
      renameUndoHistory.set(input, history);
    }
    return history;
  }

  function flushRenameHistory(input) {
    const history = getRenameHistory(input);
    if (history.timer) {
      window.clearTimeout(history.timer);
      history.timer = null;
    }
    if (history.values[history.index] !== input.value) {
      history.values = history.values.slice(0, history.index + 1);
      history.values.push(input.value);
      if (history.values.length > 100) history.values.shift();
      history.index = history.values.length - 1;
    }
    return history;
  }

  function pushRenameHistory(input, value) {
    const history = flushRenameHistory(input);
    if (history.values[history.index] === value) return history;
    history.values = history.values.slice(0, history.index + 1);
    history.values.push(value);
    if (history.values.length > 100) history.values.shift();
    history.index = history.values.length - 1;
    return history;
  }

  function applyRenameHistory(input, history) {
    history.applying = true;
    input.value = history.values[history.index];
    const cursor = input.value.length;
    input.focus();
    input.setSelectionRange(cursor, cursor);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function recordRenameTyping(input) {
    const history = getRenameHistory(input);
    if (history.applying) {
      history.applying = false;
      return;
    }
    if (history.timer) window.clearTimeout(history.timer);
    history.timer = window.setTimeout(() => {
      history.timer = null;
      if (history.values[history.index] !== input.value) {
        history.values = history.values.slice(0, history.index + 1);
        history.values.push(input.value);
        if (history.values.length > 100) history.values.shift();
        history.index = history.values.length - 1;
      }
    }, 450);
  }

  function handleRenameUndoRedo(event) {
    const input = event.target;
    if (
      !(input instanceof HTMLInputElement) ||
      !input.classList.contains("rename-template-input")
    ) {
      return false;
    }
    if (!(event.ctrlKey || event.metaKey)) return false;
    const key = event.key.toLowerCase();
    const isUndo = key === "z" && !event.shiftKey;
    const isRedo = (key === "y" && !event.shiftKey) || (key === "z" && event.shiftKey);
    if (!isUndo && !isRedo) return false;
    event.preventDefault();
    const history = flushRenameHistory(input);
    if (isUndo && history.index > 0) {
      history.index -= 1;
      applyRenameHistory(input, history);
    } else if (isRedo && history.index < history.values.length - 1) {
      history.index += 1;
      applyRenameHistory(input, history);
    }
    return true;
  }

  function insertRenameToken(button) {
    const target = document.getElementById(button.dataset.target || "");
    const token = button.dataset.token || "";
    if (!target || !token) return;
    const start = target.selectionStart ?? target.value.length;
    const end = target.selectionEnd ?? start;
    const nextValue = target.value.slice(0, start) + token + target.value.slice(end);
    const history = pushRenameHistory(target, nextValue);
    history.applying = true;
    target.value = nextValue;
    const cursor = start + token.length;
    target.focus();
    target.setSelectionRange(cursor, cursor);
    target.dispatchEvent(new Event("input", { bubbles: true }));
    const details = button.closest("details");
    if (details) details.open = false;
  }

  async function openLogs(button = null) {
    if (button) setButtonBusy(button, true, "");
    try {
      const data = await api("/api/logs?limit=300");
      openModal({
        type: "logs",
        logs: data.logs || [],
        total: data.total || 0,
      });
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function refreshLogsModal() {
    try {
      const data = await api("/api/logs?limit=300");
      if (!state.modal || state.modal.type !== "logs") return;
      state.modal.logs = data.logs || [];
      state.modal.total = data.total || 0;
      renderModal();
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    }
  }

  function logsModalHtml(modal) {
    const logs = Array.isArray(modal.logs) ? modal.logs : [];
    const sourceLabels = {
      organizer: "媒体整理",
      generate: "生成任务",
      sync: "媒体同步",
      notifications: "消息通知",
      emby: "Emby",
      settings: "系统设置",
      system: "系统",
    };
    const levelLabels = {
      info: "信息",
      success: "成功",
      warning: "提醒",
      error: "失败",
    };
    const rows = logs
      .map((log) => {
        const level = ["info", "success", "warning", "error"].includes(log.level)
          ? log.level
          : "info";
        const source = sourceLabels[log.source] || log.source || "系统";
        const detail = String(log.detail || "").trim();
        return `<div class="log-row log-${level}">
          <span class="log-dot" aria-hidden="true"></span>
          <div class="log-main">
            <div class="log-head">
              <strong>${esc(source)}</strong>
              <span class="log-level">${esc(levelLabels[level] || level)}</span>
              <time>${esc(formatDateTime(log.created_at))}</time>
            </div>
            <div class="log-message">${esc(log.message || "")}</div>
            ${detail ? `<details class="log-detail"><summary>查看详情</summary><pre>${esc(detail)}</pre></details>` : ""}
          </div>
        </div>`;
      })
      .join("");
    return `<div class="modal modal-lg log-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader("ACTIVITY LOG", "项目日志", "整理、STRM 生成、同步、通知和系统设置等处理记录")}
      <div class="modal-body">
        ${
          rows
            ? `<div class="log-list">${rows}</div>`
            : `<div class="empty-state compact"><span class="empty-icon">${icon("clock", 22)}</span><h3>暂无日志</h3><p>项目的处理开始后会显示在这里。</p></div>`
        }
      </div>
      <div class="modal-footer">
        <button class="btn btn-secondary" type="button" data-action="refresh-logs">${icon("refresh", 16)}刷新</button>
        <button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button>
      </div>
    </div>`;
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("读取图片失败，请重试"));
      reader.readAsDataURL(file);
    });
  }

  async function handleLogoFile(file) {
    if (!file) return;
    const allowed = ["image/png", "image/jpeg", "image/webp", "image/gif"];
    if (!allowed.includes(file.type)) {
      showToast("仅支持 PNG、JPG、WebP、GIF 图片", "error");
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      showToast("图片大小请控制在 2 MB 以内", "error");
      return;
    }
    const button = document.querySelector('[data-action="pick-logo"]');
    setButtonBusy(button, true, "上传中…");
    try {
      const dataUrl = await readFileAsDataUrl(file);
      const result = await api("/api/logo", { method: "POST", body: { data_url: dataUrl } });
      setSettings(result.settings);
      showToast("站点 Logo 已更新", "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        showToast(error.message, "error");
        setButtonBusy(button, false);
      }
    }
  }

  function confirmResetLogo() {
    openConfirm({
      title: "恢复默认 Logo",
      html: "当前上传的自定义 Logo 将从站点中移除，后台改用内置的影栈标识。",
      confirmLabel: "恢复默认",
      danger: true,
      onConfirm: async () => {
        const result = await api("/api/logo", { method: "DELETE" });
        setSettings(result.settings);
        showToast("已恢复默认 Logo", "success");
        render();
      },
    });
  }

  async function acceptConfirm(button) {
    if (!state.modal || state.modal.type !== "confirm") return;
    const modal = state.modal;
    const errorEl = document.getElementById("confirm-error");
    if (errorEl) errorEl.hidden = true;
    setButtonBusy(button, true, "处理中…");
    try {
      await modal.onConfirm();
      if (state.modal === modal) closeModal();
    } catch (error) {
      if (error.status === 401) return;
      if (errorEl) {
        errorEl.textContent = error.message;
        errorEl.hidden = false;
      }
      setButtonBusy(button, false);
    }
  }

  // ------------------------------------------------------------------ events

  function togglePassword(button) {
    const target = document.getElementById(button.dataset.target || "");
    if (!target) return;
    const showing = target.type === "text";
    target.type = showing ? "password" : "text";
    button.innerHTML = icon(showing ? "eye" : "eyeOff", 17);
    button.setAttribute("aria-label", showing ? "显示密码" : "隐藏密码");
    target.focus();
  }

  document.addEventListener("click", async (event) => {
    const actionEl = event.target.closest("[data-action]");
    if (!actionEl) return;
    const action = actionEl.dataset.action;
    if (action === "backdrop-close") {
      if (event.target === actionEl) closeModal();
      return;
    }
    if (actionEl.disabled) return;
    switch (action) {
      case "toggle-password":
        togglePassword(actionEl);
        break;
      case "toggle-theme":
        applyTheme(isDarkTheme() ? "light" : "dark");
        break;
      case "close-modal":
        closeModal();
        break;
      case "logout":
        await handleLogout(actionEl);
        break;
      case "new-library":
        openLibraryCreate();
        break;
      case "switch-sync-tab":
        state.syncTab = actionEl.dataset.tab === "incremental" ? "incremental" : "full";
        render();
        break;
      case "switch-settings-tab":
        state.settingsTab = actionEl.dataset.tab || "tmdb";
        render();
        break;
      case "switch-notifications-tab":
        state.notificationsTab = actionEl.dataset.tab || "telegram";
        render();
        break;
      case "switch-organizer-tab":
        state.organizerTab = actionEl.dataset.tab || "directories";
        render();
        break;
      case "save-sync-config":
        await saveSyncConfig();
        break;
      case "save-sync-cron":
        await saveSyncCron();
        break;
      case "apply-cron-daily":
        applyCronDaily();
        break;
      case "apply-cron-interval":
        applyCronInterval();
        break;
      case "apply-cron-preset":
        applyCronExpression(actionEl.dataset.cron || "");
        break;
      case "start-sync-run":
        await startSyncRun(actionEl);
        break;
      case "remove-tag": {
        const editor = actionEl.closest(".tag-editor");
        const chip = actionEl.closest(".tag-chip");
        if (editor && chip) {
          chip.remove();
          syncTagEditor(editor);
          const entry = editor.querySelector(".tag-entry");
          if (entry) entry.focus();
        }
        break;
      }
      case "browse-directory":
        await openDirectoryBrowser(actionEl);
        break;
      case "browse-dir-open":
        await loadDirectoryPosition(
          actionEl.dataset.path || "",
          actionEl.dataset.cid || "",
          {}
        );
        break;
      case "browse-dir-parent":
        await browseDirectoryParent();
        break;
      case "browse-dir-more":
        loadMoreDirectories();
        break;
      case "browse-dir-refresh":
        await refreshDirectoryBrowser();
        break;
      case "choose-directory":
        chooseCurrentDirectory();
        break;
      case "edit-library":
        openLibraryEdit(Number(actionEl.dataset.id));
        break;
      case "delete-library": {
        const library = state.libraries.find((item) => item.id === Number(actionEl.dataset.id));
        if (library) openDeleteLibrary(library);
        break;
      }
      case "run-library":
        await startLibraryRun(Number(actionEl.dataset.id), actionEl.dataset.dry === "true", actionEl);
        break;
      case "view-run":
        await openRunDetail(Number(actionEl.dataset.id));
        break;
      case "confirm-accept":
        await acceptConfirm(actionEl);
        break;
      case "refresh-view":
        await refreshCurrentView(true);
        break;
      case "refresh-p115-account":
        await refreshP115Account(actionEl);
        break;
      case "view-p115-devices":
        await openP115Devices(actionEl);
        break;
      case "logout-p115-device":
        confirmP115DeviceLogout(actionEl);
        break;
      case "logout-p115-account":
        confirmP115Logout();
        break;
      case "cancel-p115-qr":
        cancelP115Qr();
        break;
      case "retry-boot":
        state.bootError = null;
        state.boot = null;
        render();
        boot();
        break;
      case "clear-library-search":
        state.librarySearch = "";
        {
          const search = document.getElementById("library-search");
          if (search) {
            search.value = "";
            search.focus();
          }
        }
        refreshLibraryResultsDom();
        break;
      case "pick-logo":
        document.getElementById("logo-file")?.click();
        break;
      case "reset-logo":
        confirmResetLogo();
        break;
      case "test-tmdb":
        await testTmdbSettings(actionEl);
        break;
      case "test-proxy":
        await testProxySettings(actionEl);
        break;
      case "test-emby":
        await testEmbySettings(actionEl);
        break;
      case "copy-strm-example":
        await copyStrmExample();
        break;
      case "test-telegram":
        await testNotificationChannel("telegram", actionEl);
        break;
      case "test-wecom":
        await testNotificationChannel("wecom", actionEl);
        break;
      case "test-qq":
        await testNotificationChannel("qq", actionEl);
        break;
      case "test-emby-notify":
        await testNotificationChannel("emby", actionEl);
        break;
      case "copy-notification-url":
        await copyNotificationUrl(actionEl.dataset.target || "");
        break;
      case "organizer-create-dirs":
        await createOrganizerDirectories(actionEl);
        break;
      case "organizer-run":
        await runOrganizerAction(actionEl);
        break;
      case "organizer-test-ai":
        await testOrganizerAi(actionEl);
        break;
      case "show-organizer-rules":
        openModal({
          type: "organizer-rules",
          rule: actionEl.dataset.rule || "category",
        });
        break;
      case "insert-rename-token":
        insertRenameToken(actionEl);
        break;
      case "reset-rename-template":
        resetOrganizerRenameTemplate(actionEl);
        break;
      case "reset-organizer-yaml":
        resetOrganizerYaml(actionEl);
        break;
      case "show-logs":
        await openLogs(actionEl);
        break;
      case "refresh-logs":
        await refreshLogsModal();
        break;
      default:
        break;
    }
  });

  document.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    event.preventDefault();
    if (form.id === "login-form") await submitLogin(form);
    else if (form.id === "setup-form") await submitSetup(form);
    else if (form.id === "library-form") await submitLibrary(form);
    else if (form.id === "tmdb-form") await submitTmdb(form);
    else if (form.id === "metatube-form") await submitMetatube(form);
    else if (form.id === "proxy-form") await submitProxy(form);
    else if (form.id === "strm-form") await submitStrmConfig(form);
    else if (form.id === "emby-form") await submitEmbyConfig(form);
    else if (form.id === "admin-form") await submitAdmin(form);
    else if (form.id === "telegram-form")
      await saveNotificationForm(
        form,
        "telegram",
        "telegram-form-error",
        "Telegram 通知配置已保存"
      );
    else if (form.id === "wecom-form")
      await saveNotificationForm(
        form,
        "wecom",
        "wecom-form-error",
        "企业微信通知配置已保存"
      );
    else if (form.id === "qq-form")
      await saveNotificationForm(
        form,
        "qq",
        "qq-form-error",
        "QQ 通知配置已保存"
      );
    else if (form.id === "emby-notify-form")
      await saveNotificationForm(
        form,
        "emby",
        "emby-notify-form-error",
        "Emby 通知配置已保存"
      );
    else if (form.id === "organizer-directories-form")
      await saveOrganizerForm(
        form,
        "directories",
        "organizer-directories-error",
        "整理目录设置已保存"
      );
    else if (form.id === "organizer-rename-form")
      await saveOrganizerForm(
        form,
        "rename",
        "organizer-rename-error",
        "重命名规则已保存"
      );
    else if (form.id === "organizer-category-form")
      await saveOrganizerForm(
        form,
        "category",
        "organizer-category-error",
        "二级分类已保存"
      );
    else if (form.id === "organizer-wash-form")
      await saveOrganizerForm(
        form,
        "wash",
        "organizer-wash-error",
        "洗版策略已保存"
      );
    else if (form.id === "organizer-ai-form")
      await saveOrganizerForm(
        form,
        "ai",
        "organizer-ai-error",
        "AI 增强配置已保存"
      );
    else if (form.id === "password-form") await submitPassword(form);
    else if (form.id === "p115-qr-form") await submitP115Qr(form);
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.closest("#organizer-rename-form")) {
      updateOrganizerRenamePreviews();
      return;
    }
    if (target instanceof HTMLInputElement && target.classList.contains("tag-entry")) {
      if (/[\s,;，；]/.test(target.value)) {
        const editor = target.closest(".tag-editor");
        if (editor) addTagTokens(editor, target.value);
      }
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "dir-filter") {
      const modal = state.modal;
      if (!modal || modal.type !== "directory-browser" || modal.loading) return;
      modal.filter = target.value;
      modal.visibleCount = DIRECTORY_PAGE_SIZE;
      updateDirectoryList({ keepScroll: false });
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "sync-cron") {
      window.clearTimeout(cronPreviewTimer);
      cronPreviewTimer = window.setTimeout(() => refreshCronPreview(), 350);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "strm-direct-domain") {
      updateStrmExample();
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "library-search") {
      state.librarySearch = target.value;
      refreshLibraryResultsDom();
    }
  });

  document.addEventListener("focusout", (event) => {
    const target = event.target;
    if (
      target instanceof HTMLInputElement &&
      target.classList.contains("tag-entry") &&
      target.value.trim()
    ) {
      const editor = target.closest(".tag-editor");
      if (editor) addTagTokens(editor, target.value);
    }
  });

  document.addEventListener("change", async (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.closest("#strm-form")) {
      updateStrmExample();
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      target.name === "source_type" &&
      target.closest("#library-form")
    ) {
      updateLibrarySourceUi();
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "logo-file") {
      const file = target.files && target.files[0];
      target.value = "";
      await handleLogoFile(file);
    }
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (
      target instanceof HTMLInputElement &&
      target.classList.contains("rename-template-input")
    ) {
      recordRenameTyping(target);
    }
  });

  document.addEventListener("focusin", (event) => {
    const target = event.target;
    if (
      target instanceof HTMLInputElement &&
      target.classList.contains("rename-template-input")
    ) {
      getRenameHistory(target);
    }
  });

  document.addEventListener("click", (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (target && target.closest("details.insert-variable")) return;
    document.querySelectorAll("details.insert-variable[open]").forEach((details) => {
      details.open = false;
    });
  });

  document.addEventListener(
    "toggle",
    (event) => {
      const target = event.target;
      if (
        !(target instanceof HTMLDetailsElement) ||
        !target.matches("details.insert-variable") ||
        !target.open
      ) {
        return;
      }
      document.querySelectorAll("details.insert-variable[open]").forEach((details) => {
        if (details !== target) details.open = false;
      });
    },
    true
  );

  document.addEventListener("keydown", (event) => {
    if (handleRenameUndoRedo(event)) return;
    const tagEntry =
      event.target instanceof HTMLElement ? event.target.closest(".tag-entry") : null;
    if (tagEntry) {
      const key = event.key;
      if (["Enter", ",", "，", ";", "；", " "].includes(key)) {
        event.preventDefault();
        const editor = tagEntry.closest(".tag-editor");
        if (editor) addTagTokens(editor, tagEntry.value);
        return;
      }
      if (key === "Backspace" && !tagEntry.value) {
        const editor = tagEntry.closest(".tag-editor");
        const chips = editor ? editor.querySelectorAll(".tag-chip") : [];
        if (chips.length) {
          event.preventDefault();
          chips[chips.length - 1].remove();
          syncTagEditor(editor);
        }
        return;
      }
    }
    if (event.key === "Escape") {
      const openDetails = document.querySelector("details.insert-variable[open]");
      if (openDetails) {
        event.preventDefault();
        openDetails.open = false;
        return;
      }
    }
    if (!state.modal) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeModal();
      return;
    }
    if (event.key !== "Tab") return;
    const root = document.getElementById("modal-root");
    if (!root) return;
    const focusable = Array.from(
      root.querySelectorAll(
        'button:not([disabled]), [href], input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )
    ).filter((el) => el.getClientRects().length > 0);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  window.addEventListener("hashchange", () => {
    if (!state.user) return;
    const raw = location.hash;
    if (raw && !/^#\/(dashboard|libraries|organizer|sync|p115|runs|notifications|settings)$/.test(raw)) {
      history.replaceState(null, "", "#/dashboard");
    }
    const next = viewFromHash();
    if (next === state.view && !state.loadingView) return;
    loadAndRender(next, true);
  });

  window.addEventListener(
    "error",
    (event) => {
      const target = event.target;
      if (target instanceof HTMLImageElement && target.classList.contains("p115-avatar-img")) {
        target.classList.add("is-broken");
      }
    },
    true
  );

  function viewFromHash() {
    const match = /^#\/([a-z0-9]+)\/?$/.exec(location.hash || "");
    return match && VIEW_META[match[1]] ? match[1] : "dashboard";
  }

  // ------------------------------------------------------------------ boot

  async function boot() {
    render();
    try {
      const bootstrap = await api("/api/bootstrap", { skipAuth: true });
      state.boot = bootstrap;
      if (bootstrap.initialized) {
        try {
          const me = await api("/api/me", { skipAuth: true });
          applySession(me);
        } catch (error) {
          if (error.status !== 401) throw error;
          state.user = null;
          state.csrf = null;
        }
      }
      if (!state.user) {
        render();
        return;
      }
      const initialView = viewFromHash();
      if (location.hash !== `#/${initialView}`) {
        history.replaceState(null, "", `#/${initialView}`);
      }
      state.view = initialView;
      state.loadingView = false;
      state.loadError = null;
      await loadAndRender(initialView, false);
    } catch (error) {
      state.bootError = error.message || "服务数据加载异常，请检查服务状态后重试";
      render();
    }
  }

  function render() {
    const app = document.getElementById("app");
    if (!app) return;
    if (state.bootError) {
      app.innerHTML = fatalHtml();
      return;
    }
    if (!state.boot) {
      app.innerHTML = bootScreenHtml();
      return;
    }
    if (!state.user) {
      app.innerHTML = renderAuth();
      return;
    }
    app.innerHTML = renderApp();
  }

  boot();
})();
