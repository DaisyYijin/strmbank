(() => {
  "use strict";

  const DEFAULT_EXTENSIONS =
    ".mp4,.mkv,.avi,.mov,.m4v,.ts,.m2ts,.wmv,.flv,.webm,.rmvb,.rm,.mpg,.mpeg,.3gp,.vob,.iso";

  const VIEW_META = {
    dashboard: { title: "概览", subtitle: "媒体库状态、生成任务与影栈运行情况" },
    libraries: { title: "媒体库", subtitle: "管理网盘来源、STRM 输出位置与链接模式" },
    runs: { title: "任务记录", subtitle: "每一次正式生成与试运行都有迹可循" },
    settings: { title: "设置", subtitle: "站点品牌、播放网关与管理员安全" },
  };

  const ICONS = {
    dashboard:
      '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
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
    runs: [],
    librarySearch: "",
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
    return run.dry_run ? "试运行" : "正式生成";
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
    while (root.children.length >= 4) root.firstElementChild.remove();
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    const iconName = { success: "check", error: "alert", warning: "alert", info: "info" }[type] || "info";
    toast.innerHTML = `<span class="toast-icon">${icon(iconName, 17)}</span><span class="toast-text"></span>`;
    toast.querySelector(".toast-text").textContent = message;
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
    root.innerHTML = `<div class="modal-backdrop" data-action="backdrop-close">${inner}</div>`;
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
      source_type: "openlist",
      source_url: "",
      source_path: "",
      source_username: "",
      source_password: "",
      source_password_set: false,
      output_dir: joinPath(paths.media || "/app/media", "Movies"),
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
                    <span><strong>115 网盘</strong><small>Cookies 扫描，6086 播放时实时换链</small></span>
                  </span>
                </label>
              </div>
            </div>
            <div class="inline-note spaced" id="lib-p115-note" ${is115 ? "" : "hidden"}>${icon("info", 15)}<span>115 网盘固定通过 6086 播放网关实时换取下载链接。请先在「设置 → 播放网关公网地址」填写播放器可访问的 6086 地址，再生成媒体库。</span></div>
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
                  : `<div class="inline-note spaced">${icon("info", 15)}<span>播放网关地址尚未配置。可先保存媒体库，再到「设置」中填写，然后生成。</span></div>`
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
            <div class="form-grid two ${is115 ? "single" : ""}" id="lib-cred-grid">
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
            <span class="help" id="lib-credential-help">${is115 ? "粘贴浏览器请求中的 115 Cookies，至少包含 UID、CID、KID、SEID 等字段。保存后接口不会返回明文；更换来源类型时需要重新填写凭据。" : "OpenList 可填写用户名和密码，或让用户名留空、在密码栏填写 API Token。WebDAV 填写 Basic Auth 用户名和密码。无需认证时都留空。"}</span>
            <div class="field">
              <label for="lib-output">STRM 输出目录（容器内）</label>
              <input id="lib-output" name="output_dir" type="text" value="${esc(lib.output_dir)}" placeholder="/app/media/Movies" spellcheck="false" autocomplete="off">
              <span class="help">每个媒体库使用独立目录，例如 <code>/app/media/Movies</code>。生成的 STRM 会保存到这里。</span>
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
              <label for="lib-ext">视频扩展名</label>
              <input id="lib-ext" name="extensions" type="text" value="${esc(lib.extensions)}" spellcheck="false" autocomplete="off">
              <span class="help">用逗号或空格分隔，开头的点可省略。</span>
            </div>
            <div class="field">
              <label for="lib-exclude">排除规则 <span class="optional">可选</span></label>
              <textarea id="lib-exclude" name="exclude_patterns" rows="2" placeholder="每行一条，例如：@eaDir/* 或 *sample*" spellcheck="false">${esc(lib.exclude_patterns || "")}</textarea>
              <span class="help">支持通配符，匹配相对路径或文件名；隐藏文件与隐藏目录会自动跳过。</span>
            </div>
            <div class="toggle-group">
              ${
                lib.source_password_set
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
        ? "粘贴浏览器请求中的 115 Cookies，至少包含 UID、CID、KID、SEID 等字段。保存后接口不会返回明文；更换来源类型时需要重新填写凭据。"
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
          <div class="detail-stat"><span>扫描媒体</span><strong>${run.total ?? 0}</strong></div>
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
        <span class="eyebrow">YOUR MEDIA, YOUR STACK</span>
        <h1>把云端媒体，<span>整理成一座可播放的影栈。</span></h1>
        <p>连接 OpenList、WebDAV 或 115 网盘，直接扫描网盘并批量生成 .strm 文件。</p>
        <ul class="feature-list">
          <li><span class="feature-icon">${icon("layers", 17)}</span><span>连接 OpenList / WebDAV / 115 网盘，直接枚举文件</span></li>
          <li><span class="feature-icon">${icon("globe", 17)}</span><span>直链与 6086 播放网关，115 播放时实时换链</span></li>
          <li><span class="feature-icon">${icon("shield", 17)}</span><span>自托管数据，容器重建后配置依旧保留</span></li>
        </ul>
      </div>
      <div class="auth-foot">STRMBANK · SELF-HOSTED · DOCKER READY</div>
    </section>`;
  }

  function renderAuth() {
    const initialized = Boolean(state.boot?.initialized);
    const defaults = state.boot?.defaults || {};
    const currentName = state.settings?.site_name || state.boot?.site_name || "影栈";
    const setup = !initialized;
    const gatewayHint = defaults.gateway_public_url || "http://192.168.1.10:6086";
    const usernameValue = setup ? defaults.username || "admin" : "";
    const panel = setup
      ? `<div class="auth-card setup">
          <span class="eyebrow">FIRST RUN SETUP</span>
          <h2>建立你的影栈</h2>
          <p>创建管理员账号并为站点命名。完成后即可进入后台，添加第一个媒体库。</p>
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
            <div class="field">
              <label for="setup-site">站点名称</label>
              <input id="setup-site" name="site_name" type="text" value="${esc(defaults.site_name || currentName || "影栈")}" maxlength="40" autocomplete="off">
            </div>
            <div class="field">
              <label for="setup-gateway">播放网关公网地址 <span class="optional">可选</span></label>
              <input id="setup-gateway" name="gateway_public_url" type="text" value="${esc(defaults.gateway_public_url || "")}" placeholder="${esc(gatewayHint)}" spellcheck="false" autocomplete="off">
              <span class="help">使用「播放网关」模式时，.strm 会指向这个地址。可稍后在设置中补填。</span>
            </div>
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
      ${authShowcaseHtml()}
      <section class="auth-panel">
        ${panel}
        <p class="auth-tip">管理端口 ${state.settings?.web_port || 6060} · 播放网关 ${state.settings?.gateway_port || 6086}</p>
      </section>
    </div>`;
  }

  // ------------------------------------------------------------------ app shell

  function navHtml() {
    const items = [
      ["dashboard", "dashboard", "概览"],
      ["libraries", "film", "媒体库"],
      ["runs", "pulse", "任务记录"],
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
    return `${refresh}${add}`;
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
    if (state.view === "runs") return runsViewHtml();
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
          text: "添加一个网盘来源和播放地址，就能开始生成 STRM。",
          compact: true,
          actions: `<button class="btn btn-primary btn-sm" type="button" data-action="new-library">${icon("plus", 15)}新建媒体库</button>`,
        });
    const runList = runs.length
      ? `<div class="mini-runs">${runs.map(recentRunHtml).join("")}</div>`
      : emptyStateHtml({
          iconName: "pulse",
          title: "还没有任务记录",
          text: "生成或试运行媒体库后，结果会显示在这里。",
          compact: true,
        });
    return `<section class="hero panel">
        <div class="hero-copy">
          <span class="eyebrow">${esc(greetingLabel())}，${esc(state.user?.username || "管理员")}</span>
          <h2>把云端媒体，变成<span>可播放的 STRM 影栈。</span></h2>
          <p>连接 OpenList、WebDAV 或 115 网盘，剩下的交给影栈。每一次生成都会留下记录，每一条链接都可控。</p>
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
            <div><h3>最近任务</h3><p>正式生成与试运行的执行结果</p></div>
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
        <button class="btn btn-secondary btn-sm" type="button" data-action="run-library" data-id="${lib.id}" data-dry="true" ${running ? "disabled" : ""}>${icon("flask", 15)}试运行</button>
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
        <p>填写 OpenList、WebDAV 或 115 网盘来源，影栈会直接扫描网盘并生成 STRM。</p>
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
      <div><span class="badge ${run.dry_run ? "badge-muted" : "badge-accent"}">${run.dry_run ? "试运行" : "正式"}</span></div>
      <div class="run-action"><button class="btn btn-ghost btn-sm" type="button" data-action="view-run" data-id="${run.id}">详情 ${icon("chevronRight", 13)}</button></div>
    </div>`;
  }

  function runsViewHtml() {
    if (!state.runs.length) {
      return `<section class="panel">${emptyStateHtml({
        iconName: "pulse",
        title: "还没有任务记录",
        text: "前往媒体库点击「立即生成」或「试运行」，执行结果会出现在这里。",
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

  function settingsViewHtml() {
    const settings = state.settings;
    if (!settings) return loadingPanelHtml("正在加载设置…");
    const paths = settings.paths || {};
    const username = settings.admin_username || state.user?.username || "admin";
    const initial = Array.from(username)[0] || "A";
    const gatewayValue = settings.gateway_public_url || "";
    return `<div class="settings-grid">
      <section class="panel settings-card span-2">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("sparkles", 19)}</span>
            <div><h2>站点与播放网关</h2><p>设置后台显示名称，以及网关模式 .strm 使用的 6086 公网地址。</p></div>
          </div>
        </div>
        <form id="site-form" class="form-stack" novalidate>
          <div class="form-grid two">
            <div class="field">
              <label for="site-name">站点名称</label>
              <input id="site-name" name="site_name" type="text" maxlength="40" value="${esc(settings.site_name)}" autocomplete="off">
              <span class="help">显示在登录页、侧边栏和浏览器标题中。</span>
            </div>
            <div class="field">
              <label for="gateway-url">播放网关公网地址</label>
              <input id="gateway-url" name="gateway_public_url" type="text" value="${esc(gatewayValue)}" placeholder="http://192.168.1.10:6086" spellcheck="false" autocomplete="off">
              <span class="help">需让播放器可以访问；修改后请重新生成使用网关模式的 STRM。</span>
            </div>
          </div>
          <div class="form-error" id="site-form-error" role="alert" hidden></div>
          <div class="form-actions"><button class="btn btn-primary" type="submit">${icon("save", 16)}保存设置</button></div>
        </form>
        <div class="divider"></div>
        <div class="logo-editor">
          <div class="logo-preview">${settings.logo_url ? `<img src="${esc(settings.logo_url)}" alt="当前站点 Logo">` : logoMark("xl")}</div>
          <div class="logo-copy">
            <strong>自定义站点 Logo</strong>
            <p>支持 PNG、JPG、WebP、GIF，大小控制在 2 MB 以内。上传后会同步显示在登录页、侧边栏与这里。</p>
            <div class="inline-actions">
              <button class="btn btn-secondary btn-sm" type="button" data-action="pick-logo">${icon("upload", 15)}上传 Logo</button>
              ${settings.logo_url ? `<button class="btn btn-ghost btn-sm btn-danger-ghost" type="button" data-action="reset-logo">${icon("trash", 15)}恢复默认</button>` : ""}
            </div>
          </div>
        </div>
        <input type="file" id="logo-file" class="sr-only" accept="image/png,image/jpeg,image/webp,image/gif" tabindex="-1">
      </section>
      <section class="panel settings-card">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon mint">${icon("shield", 19)}</span>
            <div><h2>管理员与安全</h2><p>修改后其他设备上的登录会话会立即失效。</p></div>
          </div>
        </div>
        <div class="admin-summary">
          <div class="avatar" aria-hidden="true">${esc(initial)}</div>
          <div class="admin-summary-copy"><strong>${esc(username)}</strong><small>管理员 · PBKDF2 密码哈希 · 7 天会话</small></div>
        </div>
        <form id="password-form" class="form-stack" novalidate>
          <div class="field">
            <label for="current-password">当前密码</label>
            <input id="current-password" name="current_password" type="password" maxlength="128" autocomplete="current-password">
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="new-password">新密码</label>
              <input id="new-password" name="new_password" type="password" maxlength="128" autocomplete="new-password" placeholder="至少 8 位">
            </div>
            <div class="field">
              <label for="new-password2">确认新密码</label>
              <input id="new-password2" name="new_password2" type="password" maxlength="128" autocomplete="new-password" placeholder="再次输入">
            </div>
          </div>
          <span class="help">8–128 位，同时包含字母和数字，并与当前密码区分。</span>
          <div class="form-error" id="password-form-error" role="alert" hidden></div>
          <div class="form-actions"><button class="btn btn-primary" type="submit">${icon("key", 16)}更新密码</button></div>
        </form>
      </section>
      <section class="panel settings-card">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon gold">${icon("folder", 19)}</span>
            <div><h2>目录映射</h2><p>在 compose.yaml 中挂载这些目录，容器升级后数据依旧保留。</p></div>
          </div>
        </div>
        <div class="path-list">
          ${pathItemHtml("database", "配置与数据库", paths.config || "/app/config", "必须")}
          ${pathItemHtml("layers", "STRM 输出", paths.media || "/app/media", "必须")}
          ${pathItemHtml("image", "自定义 Logo", paths.logo || "/app/logo", "可选")}
        </div>
        <p class="help">运行日志直接输出到 Docker 日志，使用 <code>docker logs strmbank</code> 查看，无需额外映射目录。</p>
      </section>
    </div>`;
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
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "runs") {
      const data = await api("/api/runs?limit=100");
      state.runs = data.runs || [];
      data.runs.filter((run) => run.status === "running").forEach((run) => watchRun(run.id));
    } else if (view === "settings") {
      const settingsData = await api("/api/settings");
      setSettings(settingsData.settings);
    }
  }

  async function loadAndRender(view, showLoader = true) {
    if (!VIEW_META[view]) view = "dashboard";
    const token = ++state.loadToken;
    state.view = view;
    state.loadError = null;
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
        showToast(`「${run.library_name}」${run.dry_run ? "试运行" : "生成"}${statusText}：${run.message || "已结束"}`, toastType);
      }
      if (finishedAny && state.user && ["dashboard", "libraries", "runs"].includes(state.view)) {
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
    const site = form.elements.site_name.value.trim();
    const gateway = form.elements.gateway_public_url.value.trim();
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
    if (!site) {
      setFormError("auth-error", "请填写站点名称");
      return;
    }
    if (gateway && !/^https?:\/\/[^\s]+$/i.test(gateway)) {
      setFormError("auth-error", "播放网关地址需以 http:// 或 https:// 开头");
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
          site_name: site,
          gateway_public_url: gateway,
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
      source_password: enteredSecret,
      clear_source_password: clearChecked && !enteredSecret,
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
      const keepSavedCookies = Boolean(
        editing && editing.source_type === "p115" && editing.source_password_set
      );
      if (!enteredSecret && (!keepSavedCookies || clearChecked)) {
        return setFormError("library-form-error", "请填写 115 Cookies");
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
    setButtonBusy(button, true, dryRun ? "预演中…" : "启动中…");
    try {
      const result = await api(`/api/libraries/${libraryId}/run`, {
        method: "POST",
        body: { dry_run: dryRun },
      });
      watchRun(result.run_id);
      showToast(dryRun ? "试运行已启动" : "生成任务已启动", "info");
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

  async function submitSiteSettings(form) {
    setFormError("site-form-error", "");
    const site_name = form.elements.site_name.value.trim();
    const gateway_public_url = form.elements.gateway_public_url.value.trim();
    if (!site_name) return setFormError("site-form-error", "请填写站点名称");
    if (gateway_public_url && !/^https?:\/\/[^\s]+$/i.test(gateway_public_url)) {
      return setFormError("site-form-error", "播放网关地址需以 http:// 或 https:// 开头");
    }
    const button = form.querySelector('button[type="submit"]');
    setButtonBusy(button, true, "保存中…");
    try {
      const result = await api("/api/settings", {
        method: "PUT",
        body: { site_name, gateway_public_url },
      });
      setSettings(result.settings);
      showToast("设置已保存", "success");
      render();
    } catch (error) {
      if (error.status !== 401) {
        setFormError("site-form-error", error.message);
        setButtonBusy(button, false);
      }
    }
  }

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
      case "close-modal":
        closeModal();
        break;
      case "logout":
        await handleLogout(actionEl);
        break;
      case "new-library":
        openLibraryCreate();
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
    else if (form.id === "site-form") await submitSiteSettings(form);
    else if (form.id === "password-form") await submitPassword(form);
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.id === "library-search") {
      state.librarySearch = target.value;
      refreshLibraryResultsDom();
    }
  });

  document.addEventListener("change", async (event) => {
    const target = event.target;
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

  document.addEventListener("keydown", (event) => {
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
    if (raw && !/^#\/(dashboard|libraries|runs|settings)$/.test(raw)) {
      history.replaceState(null, "", "#/dashboard");
    }
    const next = viewFromHash();
    if (next === state.view && !state.loadingView) return;
    loadAndRender(next, true);
  });

  function viewFromHash() {
    const match = /^#\/([a-z]+)\/?$/.exec(location.hash || "");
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
