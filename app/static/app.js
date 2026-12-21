(() => {
  "use strict";

  const DEFAULT_EXTENSIONS =
    ".mp4,.mkv,.avi,.mov,.m4v,.ts,.m2ts,.wmv,.flv,.webm,.rmvb,.rm,.mpg,.mpeg,.3gp,.vob,.iso";
  const P115_PROFILE_VERSION = 2;

  const VIEW_META = {
    dashboard: { title: "概览", subtitle: "全量同步、增量同步与 STRM 生成情况" },
    subscriptions: { title: "影视订阅", subtitle: "通过 TMDB 订阅想看的电影与剧集" },
    sync: { title: "媒体同步", subtitle: "依托 115 生活日志同步媒体并生成 STRM" },
    p115: { title: "账号登陆", subtitle: "115 网盘登录与阿里云盘转存下载配置" },
    organizer: { title: "媒体整理", subtitle: "整理目录、重命名、二级分类、洗版策略与 AI 增强" },
    scraper: { title: "影视刮削", subtitle: "项目直接匹配 TMDB，生成 NFO 与海报、背景图" },
  notifications: { title: "消息通知", subtitle: "Telegram、企业微信、QQ 与 Emby 通知" },
    settings: { title: "核心设置", subtitle: "TMDB、项目代理、STRM 域名与管理员安全" },
    logs: { title: "日志", subtitle: "媒体整理、同步、生成和接口处理记录" },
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
    scraper: null,
    scraperTimer: null,
    scraperTab: "project",
    embyMedia: null,
    embyMediaLoading: false,
    embyLibraries: null,
    logs: null,
    logFilters: { level: "", source: "", query: "" },
    logsTimer: null,
    organizerTab: "directories",
    runs: [],
    p115: null,
    p115Qr: null,
    p115QrTimer: null,
    p115QrPolling: false,
    p115LoggedIn: false,
    p115Checkin: null,
    accountTab: "p115",
    aliyun: null,
    subscriptions: null,
    subscriptionMediaType: "all",
    subscriptionQuery: "",
    subscriptionResults: [],
    subscriptionPage: 1,
    subscriptionHasMore: false,
    subscriptionLoadingMore: false,
    subscriptionTotalAvailable: 0,
    subscriptionSearched: false,
    subscriptionSearching: false,
    subscriptionTrending: null,
    subscriptionHeroIndex: 0,
    subscriptionHeroTimer: null,
    subscriptionTab: "subscriptions",
    subscriptionGenre: "",
    subscriptionCountry: "",
    subscriptionYear: "",
    subscriptionLanguage: "",
    adultResults: null,
    adultQuery: "",
    adultLoading: false,
    adultSearched: false,
    adultBrowseAttempted: false,
    adultFilterYear: "",
    adultFilterGenre: "",
    adultFilterStudio: "",
    adultFilterActress: "",
    adultFilterSeries: "",
    adultFilterCensored: "",
    adultSort: "newest",
    subscriptionDiscoverRequestId: 0,
    subscriptionSort: "popularity",
    subscriptionSettings: null,
    subscriptionBrowserStatus: null,
    subscriptionBrowserDownload: null,
    subscriptionSourceKey: "",
    subscriptionAutomationSection: "check",
    subscriptionCaptcha: null,
    sourceCheckins: null,
    sourceHealth: null,
    loginDirtyProviders: new Set(),
    aliyunQr: null,
    aliyunAccount: null,
    aliyunQrTimer: null,
    aliyunQrPolling: false,
    modal: null,
    lastFocus: null,
    watchedRuns: new Set(),
    pollTimer: null,
    polling: false,
    sidebarCollapsed: false,
    scrollPositions: {},
  };

  const UI_PREFS_KEY = "strmbank_ui_prefs_v1";
  let scrollSaveTimer = null;

  function readUiPrefs() {
    try {
      const raw = window.localStorage.getItem(UI_PREFS_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === "object" ? parsed : {};
    } catch (error) {
      return {};
    }
  }

  function saveUiPrefs() {
    try {
      window.localStorage.setItem(
        UI_PREFS_KEY,
        JSON.stringify({
          sidebarCollapsed: Boolean(state.sidebarCollapsed),
          syncTab: state.syncTab,
          settingsTab: state.settingsTab,
          notificationsTab: state.notificationsTab,
          organizerTab: state.organizerTab,
          accountTab: state.accountTab,
          subscriptionTab: state.subscriptionTab,
          subscriptionSourceKey: state.subscriptionSourceKey,
          subscriptionAutomationSection: state.subscriptionAutomationSection,
          subscriptionMediaType: state.subscriptionMediaType,
          subscriptionGenre: state.subscriptionGenre,
          subscriptionCountry: state.subscriptionCountry,
      subscriptionYear: state.subscriptionYear,
      subscriptionLanguage: state.subscriptionLanguage,
          subscriptionSort: state.subscriptionSort,
          scrollPositions: state.scrollPositions || {},
        })
      );
    } catch (error) {
      /* local storage may be unavailable */
    }
  }

  function restoreUiPrefs() {
    const prefs = readUiPrefs();
    state.sidebarCollapsed = Boolean(prefs.sidebarCollapsed);
    state.syncTab = prefs.syncTab === "incremental" ? "incremental" : "full";
    state.settingsTab = typeof prefs.settingsTab === "string" ? prefs.settingsTab || "tmdb" : "tmdb";
    state.notificationsTab = typeof prefs.notificationsTab === "string" ? prefs.notificationsTab || "telegram" : "telegram";
    state.organizerTab = typeof prefs.organizerTab === "string" ? prefs.organizerTab || "directories" : "directories";
    state.accountTab = prefs.accountTab === "aliyun" ? "aliyun" : "p115";
    const subscriptionTabPref = prefs.subscriptionTab === "settings" ? "sources" : prefs.subscriptionTab;
    state.subscriptionTab = ["subscriptions", "adult", "following", "automation", "sources"].includes(subscriptionTabPref)
      ? subscriptionTabPref
      : "subscriptions";
    state.subscriptionSourceKey = typeof prefs.subscriptionSourceKey === "string" ? prefs.subscriptionSourceKey : "";
    state.subscriptionAutomationSection = ["check", "filters", "notify", "transfer"].includes(
      prefs.subscriptionAutomationSection
    )
      ? prefs.subscriptionAutomationSection
      : "check";
    state.subscriptionMediaType = ["all", "movie", "tv"].includes(prefs.subscriptionMediaType) ? prefs.subscriptionMediaType : "all";
    state.subscriptionGenre = typeof prefs.subscriptionGenre === "string" ? prefs.subscriptionGenre : "";
    state.subscriptionCountry = typeof prefs.subscriptionCountry === "string" ? prefs.subscriptionCountry : "";
    state.subscriptionYear = typeof prefs.subscriptionYear === "string" ? prefs.subscriptionYear : "";
    state.subscriptionLanguage = typeof prefs.subscriptionLanguage === "string" ? prefs.subscriptionLanguage : "";
    state.subscriptionSort = ["popularity", "rating", "newest"].includes(prefs.subscriptionSort) ? prefs.subscriptionSort : "popularity";
    state.scrollPositions = prefs.scrollPositions && typeof prefs.scrollPositions === "object" ? prefs.scrollPositions : {};
  }

  function restoreViewScroll(view) {
    const top = Number(state.scrollPositions?.[view] || 0);
    if (!Number.isFinite(top) || top <= 0) return;
    window.requestAnimationFrame(() => window.scrollTo({ top, behavior: "instant" }));
  }

  restoreUiPrefs();

  const PROVIDER_FORM_CACHE_KEY = "strmbank_provider_form_cache_v1";

  function readProviderFormCache() {
    try {
      // Older versions cached provider form values (including credentials)
      // in localStorage. Remove that data so a fresh server cannot be
      // repopulated from a previous deployment in the same browser.
      window.localStorage.removeItem(PROVIDER_FORM_CACHE_KEY);
    } catch (error) {
      /* local storage may be unavailable */
    }
    return {};
  }

  function rememberProviderFields() {
    try {
      window.localStorage.removeItem(PROVIDER_FORM_CACHE_KEY);
    } catch (error) {
      /* local storage may be unavailable */
    }
  }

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
    const controller = Number(options.timeoutMs) > 0 ? new AbortController() : null;
    const timeoutTimer = controller
      ? window.setTimeout(() => controller.abort(), Number(options.timeoutMs))
      : null;
    try {
      response = await fetch(path, { method, headers, body, credentials: "same-origin", signal: controller?.signal });
      if (
        !response.ok &&
        ["PUT", "PATCH", "DELETE"].includes(method) &&
        [405, 501].includes(response.status)
      ) {
        response = await fetch(path, {
          method: "POST",
          headers: { ...headers, "X-HTTP-Method-Override": method },
          body,
          credentials: "same-origin",
          signal: controller?.signal,
        });
      }
    } catch (error) {
      if (error && (error.name === "AbortError" || error.code === 20)) {
        throw new ApiError("请求超时，请稍后重试", 0, "timeout");
      }
      throw new ApiError("网络连接异常，请检查服务状态后重试", 0, "network_error");
    } finally {
      if (timeoutTimer) window.clearTimeout(timeoutTimer);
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
        state.lastFocus.focus({ preventScroll: true });
      } catch (error) {
        /* ignore */
      }
    }
    state.lastFocus = null;
  }

  function renderModal() {
    const root = document.getElementById("modal-root");
    if (!root) return;
    if (state.subscriptionCaptcha) {
      const captchaHtml = subscriptionCaptchaHtml(state.subscriptionCaptcha);
      if (captchaHtml) {
        root.innerHTML = `<div class="modal-backdrop subscription-captcha-backdrop">${captchaHtml}</div>`;
        document.body.classList.add("modal-open");
        const captchaInput = root.querySelector("[data-autofocus]");
        if (captchaInput) {
          window.requestAnimationFrame(() => {
            if (document.contains(captchaInput)) captchaInput.focus({ preventScroll: true });
          });
        }
        return;
      }
    }
    if (!state.modal) {
      root.innerHTML = "";
      document.body.classList.remove("modal-open");
      return;
    }
    let inner = "";
    if (state.modal.type === "confirm") inner = confirmModalHtml(state.modal);
    else if (state.modal.type === "p115-devices") inner = p115DevicesModalHtml(state.modal);
    else if (state.modal.type === "directory-browser") inner = directoryBrowserModalHtml(state.modal);
    else if (state.modal.type === "organizer-rules") inner = organizerRulesModalHtml(state.modal);
    else if (state.modal.type === "subscription-detail") inner = subscriptionDetailModalHtml(state.modal);
    const backdropClass =
      state.modal.type === "directory-browser"
        ? "modal-backdrop dir-browser-backdrop"
        : state.modal.type === "organizer-rules" || state.modal.type === "subscription-detail"
          ? "modal-backdrop rules-backdrop"
          : "modal-backdrop";
    const previousDetailBody = root.querySelector(
      ".subscription-detail-modal .modal-body"
    );
    const previousDetailScrollTop = previousDetailBody
      ? previousDetailBody.scrollTop
      : 0;
    root.innerHTML = `<div class="${backdropClass}" data-action="backdrop-close">${inner}</div>`;
    document.body.classList.add("modal-open");
    const nextDetailBody = root.querySelector(
      ".subscription-detail-modal .modal-body"
    );
    if (nextDetailBody) {
      if (state.modal?.resetModalScroll) {
        nextDetailBody.scrollTop = 0;
        state.modal.resetModalScroll = false;
      } else if (previousDetailBody) {
        nextDetailBody.scrollTop = previousDetailScrollTop;
      }
    }
    const target =
      root.querySelector("[data-autofocus]") ||
      root.querySelector(".modal input:not([type=hidden]):not([type=radio]):not([type=checkbox]), .modal select, .modal textarea") ||
      root.querySelector(".modal button");
    if (target) {
      window.requestAnimationFrame(() => {
        if (document.contains(target)) target.focus({ preventScroll: true });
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
          <p>创建管理员账号。完成后即可进入后台，配置 115 全量同步和增量同步。</p>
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
    const groups = [
      {
        label: "工作台",
        items: [
          ["dashboard", "dashboard", "概览"],
          ["subscriptions", "sparkles", "影视订阅"],
          ["p115", "user", "账号登陆"],
          ["sync", "refresh", "媒体同步"],
          ["organizer", "folder", "媒体整理"],
          ["scraper", "film", "影视刮削"],
          ["notifications", "bell", "消息通知"],
          ["settings", "sliders", "核心设置"],
        ],
      },
      {
        label: "扩展功能",
        items: [["logs", "clock", "项目日志"]],
      },
    ];
    return groups
      .map(
        (group) => `<div class="nav-group">
          <div class="nav-label">${esc(group.label)}</div>
          ${group.items
            .map(
              ([view, iconName, label]) =>
                `<a href="#/${view}" class="nav-item ${state.view === view ? "active" : ""}" ${state.view === view ? 'aria-current="page"' : ""}>${icon(iconName, 18)}<span>${label}</span></a>`
            )
            .join("")}
        </div>`
      )
      .join("");
  }

  function topbarActionsHtml() {
    const refresh = `<button class="btn btn-icon btn-secondary" type="button" data-action="refresh-view" title="刷新当前页面" aria-label="刷新当前页面">${icon("refresh", 17)}</button>`;
    const logs = `<a href="#/logs" class="btn btn-secondary btn-sm log-button" title="日志" aria-label="日志">${icon("clock", 16)}<span>日志</span></a>`;
    return `${refresh}${logs}${themeToggleHtml()}`;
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
    return `<div class="shell${state.sidebarCollapsed ? " sidebar-collapsed" : ""}">
      <aside class="sidebar">
        <div class="sidebar-head">
          <a class="brand" href="#/dashboard" aria-label="Strmbank 概览">
            ${logoMark("")}
            <div class="brand-text"><strong>Strmbank</strong><small>${esc(siteName())} · STRM 工坊</small></div>
          </a>
          <button class="sidebar-collapse-btn btn btn-icon btn-ghost" type="button" data-action="toggle-sidebar" title="${state.sidebarCollapsed ? "展开侧边栏" : "收起侧边栏"}" aria-label="${state.sidebarCollapsed ? "展开侧边栏" : "收起侧边栏"}" aria-expanded="${!state.sidebarCollapsed}">${icon("chevronRight", 16)}</button>
        </div>
        <nav class="nav" aria-label="主导航">${navHtml()}</nav>
        <div class="sidebar-spacer"></div>
        <div class="user-row">
          <div class="avatar" aria-hidden="true">${esc(initial)}</div>
          <div class="user-meta"><strong>${esc(username)}</strong><span>管理员</span></div>
          <button class="btn btn-icon btn-ghost" type="button" data-action="logout" title="退出登录" aria-label="退出登录">${icon("logout", 18)}</button>
        </div>
      </aside>
      <div class="main${state.view === "logs" ? " main-wide" : ""}">
        <header class="topbar">
          <div class="page-head"><h1>${esc(meta.title)}</h1><p>${esc(meta.subtitle)}</p></div>
          <div class="topbar-actions">${topbarActionsHtml()}</div>
        </header>
        <main id="view" class="view${state.view === "logs" ? " view-wide" : ""}">${viewHtml()}</main>
      </div>
    </div>`;
  }

  function viewHtml() {
    if (state.loadingView) return loadingPanelHtml("正在加载…");
    if (state.loadError) return errorPanelHtml(state.loadError);
    if (state.view === "sync") return syncViewHtml();
    if (state.view === "subscriptions") return subscriptionsViewHtml();
    if (state.view === "p115") return p115ViewHtml();
    if (state.view === "organizer") return organizerViewHtml();
    if (state.view === "scraper") return scraperViewHtml();
    if (state.view === "notifications") return notificationsViewHtml();
    if (state.view === "settings") return settingsViewHtml();
    if (state.view === "logs") return logsViewHtml();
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

  function dashboardViewHtml() {
    const data = state.dashboard;
    if (!data) return loadingPanelHtml("正在读取同步状态…");
    const config = data.config || {};
    const syncState = data.state || {};
    const entries = syncState.entries || {};
    const running = Boolean(data.active_run_id);
    const fullStatus = syncState.full_ok_at
      ? `最近成功：${formatDateTime(syncState.full_ok_at)}`
      : syncState.full_last_status === "failed"
        ? "上次全量同步失败"
        : "尚未完成";
    const incrementalStatus = config.cron_expression
      ? `Cron：${config.cron_expression}`
      : "尚未启用定时增量同步";
    return `<section class="hero panel">
        <div class="hero-copy">
          <span class="eyebrow">${esc(greetingLabel())}，${esc(state.user?.username || "管理员")}</span>
          <h2>直接用全量同步和增量同步，<span>生成 STRM 媒体文件。</span></h2>
          <p>全量同步读取 115 生活日志并生成媒体库文件；增量同步按 Cron 定时读取新事件。媒体库的配置和生成都在「媒体同步」中完成。</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="#/sync">前往媒体同步 ${icon("arrowRight", 17)}</a>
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
        ${statCardHtml("accent", "film", entries.video ?? 0, "已同步视频", "全量或增量同步结果")}
        ${statCardHtml("mint", "layers", entries.image ?? 0, "已同步图片", "已下载到本地媒体目录")}
        ${statCardHtml("gold", "pulse", entries.data ?? 0, "已同步数据", "NFO、字幕等媒体数据文件")}
        ${statCardHtml("blue", "refresh", running ? "同步中" : "空闲", "同步状态", running ? "后台正在处理生活日志" : "可以在媒体同步中开始")}
      </div>
      <div class="dash-grid single">
        <section class="panel">
          <div class="panel-head">
            <div><h3>媒体同步概览</h3><p>全量同步和增量同步就是媒体库的生成方式</p></div>
            <a class="text-link" href="#/sync">进入媒体同步 ${icon("arrowRight", 13)}</a>
          </div>
          <div class="panel-body">
            <div class="mini-list">
              <div class="mini-item"><span class="mini-icon">${icon("folder", 18)}</span><div class="mini-main"><div class="mini-title"><strong>115 来源路径</strong></div><div class="mini-sub">${esc(config.source_path || "尚未配置")}</div></div></div>
              <div class="mini-item"><span class="mini-icon">${icon("film", 18)}</span><div class="mini-main"><div class="mini-title"><strong>本地媒体目录</strong></div><div class="mini-sub">${esc(config.output_dir || "尚未配置")}</div></div></div>
              <div class="mini-item"><span class="mini-icon">${icon("refresh", 18)}</span><div class="mini-main"><div class="mini-title"><strong>全量同步</strong></div><div class="mini-sub">${esc(fullStatus)}</div></div></div>
              <div class="mini-item"><span class="mini-icon">${icon("clock", 18)}</span><div class="mini-main"><div class="mini-title"><strong>增量同步</strong></div><div class="mini-sub">${esc(incrementalStatus)}</div></div></div>
            </div>
          </div>
        </section>
      </div>`;
  }

  // ------------------------------------------------------------------ subscriptions

  function subscriptionPosterSrc(item) {
    if (item?.poster_proxy_url) return item.poster_proxy_url;
    const raw = String(item?.poster_url || "").trim();
    if (raw && item?.media_type === "adult" && !raw.startsWith("data:")) {
      return `/api/subscriptions/adult/image?url=${encodeURIComponent(raw)}`;
    }
    return raw;
  }

  function subscriptionPosterHtml(item, className = "subscription-poster") {
    const posterSrc = subscriptionPosterSrc(item);
    return posterSrc
      ? `<img class="${className}" src="${esc(posterSrc)}" alt="${esc(item.title || "")}" loading="lazy" referrerpolicy="no-referrer">`
      : `<div class="${className} subscription-poster-empty">${icon("film", 26)}</div>`;
  }

  function subscriptionDetailAttrs(item, id) {
    return `data-id="${esc(id)}" data-title="${esc(item.title || "")}" data-original-title="${esc(item.original_title || "")}" data-media-type="${esc(item.media_type || "")}" data-tmdb-id="${esc(item.tmdb_id || "")}" data-year="${esc(item.year || "")}" data-overview="${esc(item.overview || "")}" data-poster="${esc(item.poster_url || "")}"`;
  }

  function subscriptionResultCardHtml(item, index, source, added) {
    return `<article class="subscription-card cinema-result-card">
      ${subscriptionPosterHtml(item)}
      <div class="subscription-card-main">
        <span class="eyebrow">${item.media_type === "tv" ? "剧集" : "电影"}${item.year ? ` · ${esc(item.year)}` : ""}${item.rating ? ` · ★ ${esc(Number(item.rating).toFixed(1))}` : ""}</span>
        <h3>${esc(item.title || "")}</h3>
        ${item.original_title && item.original_title !== item.title ? `<p class="subscription-original">${esc(item.original_title)}</p>` : ""}
        <p class="subscription-overview">${esc(item.overview || "TMDB 暂无简介")}</p>
        <div class="subscription-card-actions">
          <span class="badge badge-muted">TMDB ${esc(item.tmdb_id)}</span>
          ${added
            ? `<button class="btn btn-secondary btn-sm" type="button" data-action="remove-subscription" data-id="${esc(item.media_type)}-${esc(item.tmdb_id)}">取消订阅</button>`
            : `<button class="btn btn-primary btn-sm" type="button" data-action="add-subscription" data-index="${index}" data-source="${source}">订阅</button>`}
          <button class="btn btn-secondary btn-sm" type="button" data-action="view-subscription-detail" ${subscriptionDetailAttrs(item, `${item.media_type}-${item.tmdb_id}`)}>${icon("search", 14)}查看详情</button>
        </div>
      </div>
    </article>`;
  }

  function subscriptionResourceGroupLabel(item, sourceName) {
    const type = String(item?.type || "link").toLowerCase();
    const typeLabels = {
      magnet: "磁力链接",
      "115": "115 网盘",
      "115_share": "115 网盘",
      aliyun: "阿里云盘",
      baidu: "百度网盘",
      quark: "夸克网盘",
      uc: "UC 网盘",
      xunlei: "迅雷云盘",
      tianyi: "天翼云盘",
      ed2k: "ED2K 链接",
      link: "网页链接",
    };
    const source = String(sourceName || item?.source || "");
    if (source === "盘搜" || source === "TG 频道") {
      return typeLabels[type] || String(item?.type || "其他资源").toUpperCase();
    }
    const title = String(item?.title || "");
    const low = title.toLowerCase();
    let quality = "";
    if (/2160p|\b4k\b|uhd/i.test(low)) quality = "4K";
    else if (/1080p|fhd/i.test(low)) quality = "1080P";
    else if (/720p/i.test(low)) quality = "720P";
    else if (/480p/i.test(low)) quality = "480P";
    const subtitle = /中字|中文字幕|中英|简中|繁中|简体|繁体|双语字幕|chs|cht/i.test(title) ? "中字" : "";
    if (quality && subtitle) return `${quality} · 中字`;
    if (quality) return quality;
    if (subtitle) return "中字";
    if (type !== "link") return typeLabels[type] || String(type).toUpperCase();
    return "其他资源";
  }

  function subscriptionDetailGroups(items, sourceName) {
    const groups = new Map();
    for (const item of items || []) {
      const label = subscriptionResourceGroupLabel(item, sourceName);
      if (!groups.has(label)) groups.set(label, []);
      groups.get(label).push(item);
    }
    const order = ["4K · 中字", "4K", "1080P · 中字", "1080P", "720P · 中字", "720P", "480P · 中字", "480P", "中字", "115 网盘", "百度网盘", "UC 网盘", "迅雷云盘", "天翼云盘", "磁力链接", "ED2K 链接", "网页链接", "其他资源"];
    return [...groups.entries()].sort((a, b) => {
      const ra = order.indexOf(a[0]), rb = order.indexOf(b[0]);
      return (ra < 0 ? 99 : ra) - (rb < 0 ? 99 : rb);
    });
  }

  function subscriptionResourceActionHtml(item, subscription = {}) {
    const url = String(item?.url || "").trim();
    const low = url.toLowerCase();
    const isDownload = low.startsWith("magnet:") || low.startsWith("ed2k:");
    const is115 = /^https?:\/\/([^/]+\.)?(115\.com|115cdn\.com|115vod\.com|anxia\.com)\/s\//i.test(url);
    if (item?.needs_unlock) {
      const source = String(item?.source || "").trim();
      const points = Number(item?.unlock_points || 0);
      const unlockLabel = points > 0 ? `解锁并转存（${points} 积分）` : "解锁并转存";
      const unlockButton = ["RE0", "颠影"].includes(source)
        ? `<button class="btn btn-primary btn-sm" type="button" data-action="unlock-transfer-subscription-resource" data-url="${esc(url)}" data-password="${esc(item?.password || "")}" data-title="${esc(item?.title || "")}" data-source="${esc(source)}" data-unlock-id="${esc(item?.unlock_id ?? "")}" data-unlock-key="${esc(item?.unlock_key || "")}" data-unlock-points="${esc(points)}" data-subscription-id="${esc(subscription?.id || "")}">${icon("key", 14)}${esc(unlockLabel)}</button>`
        : "";
      const jumpLink = url
        ? `<a class="btn btn-secondary btn-sm" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${icon("globe", 14)}前往来源</a>`
        : "";
      if (unlockButton) return `${unlockButton}${jumpLink}`;
      return `<span class="subscription-resource-locked">${icon("clock", 14)}需先到来源站解锁</span>${jumpLink}`;
    }
    if (isDownload || is115) {
      const label = is115 ? "转存到 115" : "磁力下载到 115";
      return `<button class="btn btn-primary btn-sm" type="button" data-action="transfer-subscription-resource" data-url="${esc(url)}" data-password="${esc(item?.password || "")}" data-title="${esc(item?.title || "")}">${icon(is115 ? "layers" : "download", 14)}${label}</button>`;
    }
    if (url) {
      const label = low.startsWith("magnet:") ? "磁力下载" : "打开来源页";
      return `<a class="btn btn-secondary btn-sm" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
    }
    return `<span class="subscription-resource-locked">暂无可用链接</span>`;
  }

  function subscriptionDetailModalHtml(modal) {
    const data = modal.data;
    if (modal.loading) {
      return `<div class="modal modal-lg rules-modal subscription-detail-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        ${modalHeader("SUBSCRIPTION DETAIL", modal.title || "订阅详情", "正在查询各资源来源…")}
        <div class="modal-body"><div class="loading-panel compact"><span class="spinner"></span><p>正在查询已启用来源的资源…</p></div></div>
        <div class="modal-footer"><button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button></div>
      </div>`;
    }
    if (modal.error || !data) {
      return `<div class="modal modal-lg rules-modal subscription-detail-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        ${modalHeader("SUBSCRIPTION DETAIL", modal.title || "订阅详情", "资源查询失败")}
        <div class="modal-body"><div class="form-error">${esc(modal.error || "没有返回订阅详情")}</div></div>
        <div class="modal-footer"><button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button></div>
      </div>`;
    }
    const subscription = data.subscription || {};
    const order = subscriptionSourceOrder();
    const sources = Array.isArray(data.sources) ? data.sources : [];
    const orderedSources = order
      .map((name) => sources.find((source) => source.name === name))
      .filter(Boolean)
      .concat(sources.filter((source) => !order.includes(source.name)));
    const statusLabels = { loading: "查询中", ok: "找到资源", empty: "没有匹配", error: "查询失败", disabled: "未启用", unavailable: "待接入" };
    const activeSourceName = orderedSources.some((source) => source.name === modal.activeSource)
      ? modal.activeSource
      : (orderedSources.find((source) => source.status === "ok" && Array.isArray(source.items) && source.items.length)?.name || orderedSources[0]?.name || "");
    const activeSource = orderedSources.find((source) => source.name === activeSourceName) || null;
    const itemHtml = (item) => `<article class="subscription-detail-resource">
      <div class="subscription-detail-resource-head">
        <strong>${esc(item.title || "")}</strong>
        <span class="badge badge-muted">${esc(String(item.type || "link").toUpperCase())}</span>
      </div>
      <div class="subscription-detail-resource-meta">
        ${item.size ? `<span>大小：${esc(item.size)}</span>` : ""}
        ${item.password ? `<span>提取码：<code>${esc(item.password)}</code></span>` : ""}
        ${item.date ? `<span>时间：${esc(item.date)}</span>` : ""}
        ${item.channel ? `<span>频道：${esc(item.channel)}</span>` : ""}
      </div>
      <div class="subscription-detail-resource-actions">${subscriptionResourceActionHtml(item, subscription)}</div>
    </article>`;
    const tabsHtml = orderedSources.map((source) => {
      const active = source.name === activeSourceName;
      const count = Array.isArray(source.items) ? source.items.length : 0;
      const status = String(source.status || "empty");
      const light = status === "loading" ? "loading" : ["ok", "empty"].includes(status) ? "done" : status === "error" ? "error" : "off";
      const statusText = status === "loading" ? "查询中…" : count > 0 ? `${count} 条` : (statusLabels[status] || "0 条");
      return `<button class="subscription-detail-tab ${active ? "active" : ""} status-${esc(source.status || "empty")}" type="button" role="tab" aria-selected="${active}" data-action="select-detail-source" data-source="${esc(source.name || "")}">
        <span class="subscription-detail-tab-top"><strong>${esc(subscriptionSourceLabel(source.name || ""))}</strong><span class="subscription-detail-tab-light ${light}" aria-hidden="true"></span></span>
        <small>${esc(statusText)}</small>
      </button>`;
    }).join("");
    let activeHtml = "";
    if (activeSource) {
      const items = Array.isArray(activeSource.items) ? activeSource.items : [];
      const groups = subscriptionDetailGroups(items, activeSource.name || "");
      const selectedQuality = String(modal.qualityFilter || "");
      const activeQuality = groups.some(
        ([label]) => label === selectedQuality
      )
        ? selectedQuality
        : "";
      const visibleGroups = activeQuality
        ? groups.filter(([label]) => label === activeQuality)
        : groups;
      if (selectedQuality && !activeQuality) {
        modal.qualityFilter = "";
      }
      const qualityTabs = groups.length > 1
        ? `<div class="subscription-detail-quality-tabs" role="group" aria-label="画质分类">
          <button class="subscription-detail-quality-tab ${activeQuality ? "" : "active"}" type="button" aria-pressed="${!activeQuality}" data-action="select-detail-quality" data-quality="">全部 <span>${items.length}</span></button>
          ${groups.map(([label, rows]) => `<button class="subscription-detail-quality-tab ${activeQuality === label ? "active" : ""}" type="button" aria-pressed="${activeQuality === label}" data-action="select-detail-quality" data-quality="${esc(label)}">${esc(label)} <span>${rows.length}</span></button>`).join("")}
        </div>`
        : "";
      if (activeSource.status === "loading") {
        activeHtml = `<div class="loading-panel compact subscription-detail-source-loading"><span class="spinner"></span><p>正在查询 ${esc(subscriptionSourceLabel(activeSource.name || ""))} 的资源…</p></div>`;
      } else {
        activeHtml = `<section class="subscription-detail-active status-${esc(activeSource.status || "empty")}">
        <div class="subscription-detail-active-head">
          <div><strong>${esc(subscriptionSourceLabel(activeSource.name || ""))}</strong><span class="badge badge-muted">${esc(statusLabels[activeSource.status] || activeSource.status || "")}</span></div>
          <span>${items.length} 条资源</span>
        </div>
        ${activeSource.message ? `<p class="subscription-detail-active-message">${esc(activeSource.message)}</p>` : ""}
        ${qualityTabs}
        ${items.length ? visibleGroups.map(([label, rows]) => `<section class="subscription-detail-group">
          <div class="subscription-detail-group-head"><h4>${esc(label)}</h4><span>${rows.length} 条</span></div>
          <div class="subscription-detail-resources">${rows.map(itemHtml).join("")}</div>
        </section>`).join("") : `<div class="empty-state compact"><span class="empty-icon">${icon("film", 22)}</span><h3>该来源暂无可用资源</h3><p>可以切换其他来源查看。</p></div>`}
      </section>`;
      }
    }
    return `<div class="modal modal-lg rules-modal subscription-detail-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader("SUBSCRIPTION DETAIL", subscription.title || "订阅详情", modal.loadingSources ? "各来源正在后台查询，结果会逐个显示" : "选择资源来源，查看分类资源并转存到 115")}
      <div class="modal-body">
        <section class="subscription-detail-media">
  ${subscriptionPosterSrc(subscription) ? `<img class="subscription-detail-poster" src="${esc(subscriptionPosterSrc(subscription))}" alt="${esc(subscription.title || "")}" referrerpolicy="no-referrer">` : ""}
          <div class="subscription-detail-media-info">
            <div class="subscription-detail-media-meta">
          <span class="badge badge-accent">${subscription.media_type === "tv" ? "剧集" : subscription.media_type === "adult" ? "小姐姐" : "电影"}</span>
              ${subscription.year ? `<span>年份：${esc(subscription.year)}</span>` : ""}
              ${subscription.tmdb_id ? `<span>TMDB：${esc(subscription.tmdb_id)}</span>` : ""}
            </div>
            <h3>${esc(subscription.title || data.query || "")}</h3>
            ${subscription.original_title && subscription.original_title !== subscription.title ? `<p class="subscription-detail-original">${esc(subscription.original_title)}</p>` : ""}
            <p class="subscription-detail-overview">${esc(subscription.overview || data.query || "暂无简介")}</p>
          </div>
        </section>
        ${orderedSources.length ? `<div class="subscription-detail-tabs" role="tablist" aria-label="资源来源">${tabsHtml}</div>` : ""}
        <div class="subscription-detail-content">${!orderedSources.length && modal.loadingSources ? `<div class="loading-panel compact"><span class="spinner"></span><p>正在读取订阅来源…</p></div>` : modal.sourceError ? `<div class="form-error">${esc(modal.sourceError)}</div>` : activeHtml}</div>
      </div>
      <div class="modal-footer"><button class="btn btn-secondary" type="button" data-autofocus data-action="close-modal">关闭</button></div>
    </div>`;
  }

  async function openSubscriptionDetail(button) {
    const id = button.dataset.id || "";
    if (!id) return;
    const base = {
      id,
      title: button.dataset.title || "",
      original_title: button.dataset.originalTitle || "",
      media_type: button.dataset.mediaType || "",
      tmdb_id: button.dataset.tmdbId || "",
      year: button.dataset.year || "",
      overview: button.dataset.overview || "",
      poster_url: button.dataset.poster || "",
    };
    state.modal = {
      type: "subscription-detail",
      id,
      title: base.title || "订阅详情",
      loading: false,
      loadingSources: true,
      sourceError: "",
      data: { subscription: base, query: base.title, total: 0, sources: [] },
      error: null,
      activeSource: "",
      qualityFilter: "",
      resetModalScroll: true,
    };
    renderModal();
    const isCurrent = () => Boolean(state.modal && state.modal.type === "subscription-detail" && state.modal.id === id);
    try {
      let settings = state.subscriptionSettings;
      if (!settings || !Array.isArray(settings.providers)) {
        settings = await api("/api/subscriptions/settings");
        state.subscriptionSettings = settings;
      }
      if (!isCurrent()) return;
      const order = subscriptionSourceOrder();
      const providers = Array.isArray(settings.providers) ? settings.providers : [];
      const ordered = order.map((name) => providers.find((item) => item.name === name)).filter(Boolean)
        .concat(providers.filter((item) => !order.includes(item.name)));
      const sources = ordered.map((provider) => ({
        name: provider.name,
        enabled: Boolean(provider.enabled),
        status: provider.enabled ? "loading" : "disabled",
        message: provider.enabled ? "正在查询该来源的资源…" : "该来源尚未启用",
        items: [],
      }));
      state.modal.data = { subscription: base, query: base.title, total: 0, sources };
      renderModal();
      const pending = sources.filter((source) => source.enabled);
      if (!pending.length) {
        state.modal.loadingSources = false;
        renderModal();
        return;
      }
      await Promise.all(pending.map(async (source) => {
        try {
          const response = await api("/api/subscriptions/detail", {
            method: "POST",
            body: { ...base, source: source.name },
            timeoutMs: 180000,
          });
          if (!isCurrent()) return;
          const loaded = (response.sources || []).find((item) => item.name === source.name);
          Object.assign(source, loaded || { status: "error", message: "来源没有返回结果", items: [] });
          source.enabled = true;
          if (
            !state.modal.activeSource &&
            source.status === "ok" &&
            Array.isArray(source.items) &&
            source.items.length
          ) {
            state.modal.activeSource = source.name;
          }
        } catch (error) {
          if (!isCurrent()) return;
          source.status = "error";
          source.message = error.message || "查询失败";
          source.items = [];
        }
        state.modal.data.total = sources.reduce((sum, item) => sum + (Array.isArray(item.items) ? item.items.length : 0), 0);
        renderModal();
      }));
      if (isCurrent()) {
        state.modal.loadingSources = false;
        renderModal();
      }
    } catch (error) {
      if (error.status === 401) return;
      if (!isCurrent()) return;
      state.modal.loadingSources = false;
      state.modal.sourceError = error.message || "读取来源设置失败";
      renderModal();
    }
  }

  async function transferSubscriptionResource(button) {
    const url = button?.dataset.url || "";
    if (!url) return;
    const subscriptionId = state.modal?.type === "subscription-detail" ? (state.modal.id || "") : "";
    const original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span>提交中…`;
    try {
      const data = await api("/api/subscriptions/transfer", {
        method: "POST",
        body: {
          url,
          password: button.dataset.password || "",
          title: button.dataset.title || "",
          subscription_id: subscriptionId,
        },
        timeoutMs: 60000,
      });
      button.innerHTML = `${icon("check", 14)}已提交`;
      button.disabled = true;
      showToast(data.message || "已提交到 115 网盘处理", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "提交到 115 失败", "error");
      if (document.body.contains(button)) {
        button.disabled = false;
        button.innerHTML = original;
      }
    }
  }

  async function unlockTransferSubscriptionResource(button) {
    const url = button?.dataset.url || "";
    if (!url) return;
    const subscriptionId = button?.dataset.subscriptionId
      || (state.modal?.type === "subscription-detail" ? (state.modal.id || "") : "");
    const original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span>解锁并提交中…`;
    try {
      const data = await api("/api/subscriptions/unlock", {
        method: "POST",
        body: {
          subscription_id: subscriptionId,
          source: button.dataset.source || "",
          url,
          password: button.dataset.password || "",
          title: button.dataset.title || "",
          unlock_id: button.dataset.unlockId || "",
          unlock_key: button.dataset.unlockKey || "",
          unlock_points: Number(button.dataset.unlockPoints || 0),
        },
        timeoutMs: 180000,
      });
      button.innerHTML = `${icon("check", 14)}已提交`;
      button.disabled = true;
      showToast(data.message || "解锁并提交成功", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "解锁并提交失败", "error");
      if (document.body.contains(button)) {
        button.disabled = false;
        button.innerHTML = original;
      }
    }
  }

  function subscriptionSourceOrder() {
    return ["观影", "TG 频道", "不太灵影视", "RE0", "颠影", "盘搜"];
  }

  function subscriptionSourceLabel(name) {
    return name === "盘搜" ? "盘搜 PanSou" : name;
  }

  function subscriptionCaptchaDotsSvg(points) {
    if (!Array.isArray(points)) return "";
    return points
      .map((point, index) => {
        const px = Number(point[0]);
        const py = Number(point[1]);
        if (!Number.isFinite(px) || !Number.isFinite(py)) return "";
        return `<g class="subscription-captcha-marker" data-x="${px}" data-y="${py}">
          <circle cx="${px}" cy="${py}" r="9"></circle>
          <text x="${px}" y="${py}" text-anchor="middle" dominant-baseline="central">${index + 1}</text>
        </g>`;
      })
      .join("");
  }

  function subscriptionCaptchaHtml(captcha) {
    if (!captcha) return "";
    const title = captcha.title || "安全验证";
    const isImage = captcha.type === "image" || (!captcha.points && captcha.image && !captcha.text_images);
    if (isImage) {
      return `<div class="modal modal-md subscription-captcha-modal" role="dialog" aria-modal="true" aria-labelledby="modal-captcha-title">
        ${modalHeader("SECURITY CHECK", title, "请手动完成图形验证")}
        <div class="modal-body">
          <section class="subscription-captcha-box">
            <div class="subscription-captcha-head">
              <strong>${esc(title)}</strong>
              <span>${esc(captcha.message || "请输入图片中的图形验证码")}</span>
            </div>
            <img class="subscription-captcha-image" src="${esc(captcha.image)}" alt="${esc(title)}" draggable="false">
            <label class="subscription-captcha-input-label" for="mukaku-captcha-code">图形验证码</label>
            <input id="mukaku-captcha-code" class="subscription-captcha-code" type="text" inputmode="text" autocomplete="off" spellcheck="false" placeholder="输入图片中的验证码" data-autofocus>
            <div class="subscription-captcha-actions">
              <button class="btn btn-ghost btn-sm" type="button" data-action="close-subscription-captcha">稍后再说</button>
              <button class="btn btn-secondary btn-sm" type="button" data-action="guanying-captcha-refresh">换一张</button>
              <button class="btn btn-primary btn-sm" type="button" data-action="guanying-captcha-verify">${icon("check", 14)}验证并登录</button>
            </div>
          </section>
        </div>
      </div>`;
    }
    const points = Array.isArray(captcha.points) ? captcha.points : [];
    const textImages = Array.isArray(captcha.text_images) ? captcha.text_images : [];
    const needed = Number(captcha.count) || String(captcha.text || "").length || textImages.length;
    const promptHtml = textImages.length
      ? `<span class="subscription-captcha-prompt">${textImages.map((src) => `<img src="${esc(src)}" alt="">`).join("")}</span>`
      : `<b>${esc(captcha.text || "")}</b>`;
    return `<div class="modal modal-lg subscription-captcha-modal" role="dialog" aria-modal="true" aria-labelledby="modal-captcha-title">
      ${modalHeader("SECURITY CHECK", title, "请按顺序手动点击验证码文字")}
      <div class="modal-body">
        <section class="subscription-captcha-box">
          <div class="subscription-captcha-head">
            <strong>${esc(title)}</strong>
            <span>请按顺序点击图片中对应的文字：${promptHtml}</span>
            <small>已点击 ${points.length}/${needed}</small>
          </div>
          <div class="guanying-captcha-stage">
            <img class="guanying-captcha-image" src="${esc(captcha.image)}" alt="验证码" draggable="false">
            <svg class="guanying-captcha-overlay" viewBox="0 0 350 200" preserveAspectRatio="none" role="img" aria-label="点击验证码中的对应文字">
              <g class="guanying-captcha-markers">${subscriptionCaptchaDotsSvg(points)}</g>
            </svg>
          </div>
          ${captcha.message ? `<p class="subscription-captcha-message">${esc(captcha.message)}</p>` : ""}
          <div class="subscription-captcha-actions">
            <button class="btn btn-ghost btn-sm" type="button" data-action="close-subscription-captcha">稍后再说</button>
            <button class="btn btn-secondary btn-sm" type="button" data-action="guanying-captcha-refresh">换一张</button>
            <button class="btn btn-primary btn-sm" type="button" data-action="guanying-captcha-verify" ${points.length < needed || needed === 0 ? "disabled" : ""}>${icon("check", 14)}验证并登录</button>
          </div>
        </section>
      </div>
    </div>`;
  }

  function subscriptionSourceHealthHtml(name, health, sourceEnabled) {
    const h = health || {
      enabled: false,
      cron: "0 4 * * *",
      cron_next_runs: [],
      last_ok: null,
      last_status: "",
      last_message: "",
      last_run_at: "",
    };
    const next = h.enabled && sourceEnabled !== false && Array.isArray(h.cron_next_runs) && h.cron_next_runs.length
      ? h.cron_next_runs[0]
      : "";
    let statusText = "等待首次自检";
    let statusTone = "muted";
    if (sourceEnabled === false) {
      statusText = "来源未启用，自检不会执行";
    } else if (!h.enabled) {
      statusText = "未开启";
    } else if (h.last_ok === true) {
      statusText = `最近正常${h.last_run_at ? `（${formatDateTime(h.last_run_at)}）` : ""}`;
      statusTone = "ok";
    } else if (h.last_ok === false) {
      statusText = `最近异常${h.last_run_at ? `（${formatDateTime(h.last_run_at)}）` : ""}`;
      statusTone = "error";
    }
    const message = h.last_ok === false && h.last_message
      ? `<p class="subscription-health-message">${icon("alert", 14)}<span>${esc(h.last_message)}</span></p>`
      : "";
    return `<section class="subscription-health" data-health-source="${esc(name)}">
      <div class="subscription-health-head">
        <div class="subscription-health-title"><strong>定时自检</strong><small>定期确认站点和账号状态；不自动重登、不处理验证码</small></div>
        <label class="subscription-provider-toggle"><span>${h.enabled ? "已开启" : "未开启"}</span><input id="source-health-toggle" data-source="${esc(name)}" type="checkbox" ${h.enabled ? "checked" : ""}><span class="switch" aria-hidden="true"></span></label>
      </div>
      <div class="subscription-health-row">
        <label for="source-health-cron">Cron</label>
        <input id="source-health-cron" data-source="${esc(name)}" type="text" value="${esc(h.cron || "")}" placeholder="0 4 * * *" spellcheck="false" autocomplete="off" aria-label="来源自检 Cron 表达式">
        <span class="subscription-health-next" id="source-health-next">下次：${next ? esc(formatDateTime(next)) : "—"}</span>
      </div>
      <div class="form-error" id="source-health-cron-error" role="alert" hidden></div>
      <div class="subscription-health-status ${statusTone}">${icon(statusTone === "error" ? "alert" : statusTone === "ok" ? "check" : "clock", 14)}<span>${esc(statusText)}</span></div>
      ${message}
      <p class="subscription-health-note">异常会通过现有通知渠道提醒；自检不会触发签到、解锁或转存。</p>
    </section>`;
  }

  function adultSourceSettingsHtml(sources = {}) {
    return `<form id="adult-sources-form" class="adult-sources-form" novalidate>
      <label class="subscription-provider-check"><input type="checkbox" name="use_existing_sources" ${sources.use_existing_sources !== false ? "checked" : ""}><span>同时使用已启用的普通订阅源（观影、不太灵、RE0、颠影、盘搜、TG 频道）</span></label>
      <div class="adult-source-site-row">
        <label class="subscription-provider-check"><input type="checkbox" name="javbus_enabled" ${sources.javbus_enabled !== false ? "checked" : ""}><span>启用 JavBus 搜索与封面补全</span></label>
        <input name="javbus_base_url" type="url" value="${esc(sources.javbus_base_url || "https://www.javbus.com")}" placeholder="https://www.javbus.com" spellcheck="false" autocomplete="off">
      </div>
      <div class="adult-source-site-row">
        <label class="subscription-provider-check"><input type="checkbox" name="javdb_enabled" ${sources.javdb_enabled !== false ? "checked" : ""}><span>启用 JavDB 搜索与封面补全</span></label>
        <input name="javdb_base_url" type="url" value="${esc(sources.javdb_base_url || "https://javdb.com")}" placeholder="https://javdb.com" spellcheck="false" autocomplete="off">
      </div>
      <div class="adult-source-site-row">
        <label class="subscription-provider-check"><input type="checkbox" name="nyaa_enabled" ${sources.nyaa_enabled ? "checked" : ""}><span>启用 Sukebei Nyaa 磁力搜索</span></label>
        <input name="nyaa_base_url" type="url" value="${esc(sources.nyaa_base_url || "https://sukebei.nyaa.si")}" placeholder="https://sukebei.nyaa.si" spellcheck="false" autocomplete="off">
      </div>
      <span class="help">JavBus / JavDB 用于小姐姐搜索和封面补全；Nyaa 用于按番号查找磁力资源。修改后失焦自动保存。</span>
    </form>`;
  }

  function subscriptionSettingsViewHtml() {
    const data = state.subscriptionSettings;
    if (!data) return loadingPanelHtml("正在读取订阅源…");
    const providers = Array.isArray(data.providers) ? data.providers : [];
    const order = subscriptionSourceOrder();
    const orderedProviders = order
      .map((name) => providers.find((provider) => provider.name === name))
      .filter(Boolean)
      .concat(providers.filter((provider) => !order.includes(provider.name)));
    let selectedName = state.subscriptionSourceKey;
    if (!orderedProviders.some((provider) => provider.name === selectedName)) {
      selectedName = orderedProviders[0]?.name || "";
    }
    state.subscriptionSourceKey = selectedName;
    const selected = orderedProviders.find((provider) => provider.name === selectedName);
    const sourceHealth = state.sourceHealth?.sources?.[selectedName] || null;
    const browser = data.browser || {};
    const browserStatus = state.subscriptionBrowserStatus;
    const download = state.subscriptionBrowserDownload || { state: "missing" };
    const downloadLabels = {
      missing: "未下载",
      downloading: "下载中",
      verifying: "校验中",
      extracting: "解压中",
      ready: "已安装",
      error: "下载失败",
      unsupported: "当前平台不支持",
    };
    const downloadBusy = ["downloading", "verifying", "extracting"].includes(download.state);
    const percent = Math.max(0, Math.min(100, Number(download.percent) || 0));
    const downloadDetail = download.state === "downloading" && download.total_bytes
      ? `${download.message || "正在下载内置浏览器…"} ${percent}%`
      : download.message || "项目不集成浏览器，需要时在运行时下载到配置目录";
    const rememberedFields = readProviderFormCache()[selectedName] || {};
    const fieldsHtml = selected
      ? (Array.isArray(selected.fields) ? selected.fields : [])
          .map((field) => {
            const key = field.key || "";
            const remembered = String(rememberedFields[key] ?? "");
            if (field.type === "checkbox") {
              return `<label class="subscription-provider-check">
                <input class="subscription-provider-input" data-key="${esc(key)}" type="checkbox" ${field.value ? "checked" : ""}>
                <span>${esc(field.label || key)}</span>
              </label>`;
            }
            if (field.type === "textarea") {
              return `<div class="field">
                <label>${esc(field.label || key)}</label>
                <textarea class="subscription-provider-input" data-key="${esc(key)}" rows="5" placeholder="${esc(field.placeholder || "")}" spellcheck="false">${esc(String(field.value ?? "") || remembered)}</textarea>
              </div>`;
            }
            const isSecret = Boolean(field.secret);
            const value = isSecret ? "" : (String(field.value ?? "") || remembered);
            const placeholder = isSecret && field.saved && !value ? "已保存，留空保持不变" : field.placeholder || "";
            const type = ["url", "password", "text", "email"].includes(field.type) ? field.type : "text";
            return `<div class="field">
              <label>${esc(field.label || key)}</label>
              <input class="subscription-provider-input" data-key="${esc(key)}" type="${type}" value="${esc(value)}" placeholder="${esc(placeholder)}" autocomplete="off" spellcheck="false">
            </div>`;
          })
          .join("")
      : "";
    return `<section class="panel settings-card settings-card-wide subscription-settings-panel">
      <div class="card-title-row">
        <div class="card-title">
          <span class="card-title-icon">${icon("sliders", 19)}</span>
          <div><h2>订阅源</h2><p>选择左侧资源来源，在右侧填写账号并点击登录。敏感信息保存后不再回显。</p></div>
        </div>
      </div>
      <form id="subscription-settings-form" class="form-stack" novalidate>
        <div class="subscription-sources-layout">
          <aside class="subscription-source-sidebar">
            <div class="subscription-source-sidebar-head">${icon("globe", 18)}<span>资源来源</span></div>
            <nav class="subscription-source-list">
              ${orderedProviders
                .map((provider) => {
                  const name = provider.name || "";
                  const active = name === selectedName;
                  return `<button class="subscription-source-item ${active ? "active" : ""}" type="button" data-action="select-subscription-source" data-source="${esc(name)}">
                    <span class="subscription-source-name">${esc(subscriptionSourceLabel(name))}</span>
                    <span class="subscription-source-dot ${provider.enabled ? "on" : "off"}" title="${provider.enabled ? "已启用" : "未启用"}"></span>
                  </button>`;
                })
                .join("")}
            </nav>
            <section class="subscription-browser-card">
              <div class="subscription-provider-head">
                <div>
                  <span class="eyebrow">BROWSER RUNTIME</span>
                  <h3>内置浏览器</h3>
                  <span class="badge ${download.state === "ready" ? "badge-success" : "badge-muted"}">${esc(downloadLabels[download.state] || "未下载")}</span>
                </div>
              </div>
              <p class="subscription-browser-status">${esc(downloadDetail)}</p>
              <progress class="p115-progress" max="100" value="${percent}" aria-label="内置浏览器下载进度">${percent}%</progress>
              <div class="subscription-browser-actions">
                <button class="btn btn-primary btn-sm" type="button" data-action="download-subscription-browser" ${downloadBusy || download.state === "unsupported" ? "disabled" : ""}>${icon("download", 15)}${downloadBusy ? "下载中…" : download.state === "ready" ? "重新下载" : "下载内置浏览器"}</button>
                <button class="btn btn-secondary btn-sm" type="button" data-action="check-subscription-browser">${icon("refresh", 15)}检查状态</button>
              </div>
            </section>
          </aside>
          <div class="subscription-source-detail">
            <div class="subscription-source-grid ${["RE0", "颠影"].includes(selectedName) ? "has-checkin" : ""}">
              ${selected ? `<section class="subscription-provider-card" data-provider-name="${esc(selected.name || "")}">
                <div class="subscription-provider-head">
                  <div>
                    <span class="eyebrow">SOURCE</span>
                    <h3>${esc(subscriptionSourceLabel(selected.name || ""))}</h3>
                    <span class="badge badge-muted subscription-provider-mode">${selected.browser_mode ? "浏览器模拟 / 账号登录" : "站点配置"}</span>
                  </div>
                  <label class="subscription-provider-toggle">
                    <span>${selected.enabled ? "已启用" : "未启用"}</span>
                    <input class="subscription-provider-enabled" type="checkbox" ${selected.enabled ? "checked" : ""}>
                    <span class="switch" aria-hidden="true"></span>
                  </label>
                </div>
                <div class="subscription-provider-fields">${fieldsHtml}</div>
                ${subscriptionSourceHealthHtml(selectedName, sourceHealth, selected.enabled)}
              </section>` : `<div class="subscription-source-empty">暂无可配置的资源来源</div>`}
              ${(() => {
                const sourceKey = selectedName === "RE0" ? "re0" : selectedName === "颠影" ? "dian" : "";
                const checkin = state.sourceCheckins?.[sourceKey];
                if (!sourceKey || !checkin) return "";
                const label = sourceKey === "re0" ? "RE0" : "颠影";
                const cronValue = checkin.cron || "0 8 * * *";
                return `<section class="subscription-checkin-card ${checkin.enabled ? "is-enabled" : ""}" data-checkin-source="${sourceKey}">
                  <div class="subscription-checkin-head">
                    <div class="subscription-checkin-title">
                      <span class="subscription-checkin-icon">${icon("clock", 18)}</span>
                      <div>
                        <span class="eyebrow">DAILY CHECK-IN</span>
                        <h3>${label} 每日签到</h3>
                      </div>
                    </div>
                    <label class="subscription-provider-toggle">
                      <span>${checkin.enabled ? "已启用" : "未启用"}</span>
                      <input id="source-checkin-toggle" data-source="${sourceKey}" type="checkbox" ${checkin.enabled ? "checked" : ""}>
                      <span class="switch" aria-hidden="true"></span>
                    </label>
                  </div>
                  <div class="subscription-checkin-time-row">
                    <span class="subscription-checkin-time-copy"><strong>Cron 表达式</strong></span>
                    <input id="source-checkin-cron" class="subscription-checkin-cron-input" data-source="${sourceKey}" type="text" value="${esc(cronValue)}" placeholder="0 8 * * *" spellcheck="false" autocomplete="off" aria-label="签到 Cron 表达式">
                  </div>
                  <div class="cron-preview">
                    <div class="cron-preview-head">${icon("clock", 15)}<span>未来 5 次运行时间</span><small>浏览器本地时区</small></div>
                    <div class="form-error" id="source-checkin-cron-error" role="alert" hidden></div>
                    <div class="cron-next-lines" id="source-checkin-cron-next-list">${cronNextRunsLinesHtml(checkin.cron_next_runs || [])}</div>
                  </div>
                  ${sourceKey === "re0" ? `<div class="subscription-checkin-mode-row">
                    <span class="subscription-checkin-mode-label">签到方式</span>
                    <div class="subscription-checkin-mode-group" role="group" aria-label="RE0 签到方式">
                      <button type="button" class="subscription-checkin-mode-btn ${checkin.mode !== "gamble" ? "active" : ""}" data-action="set-checkin-mode" data-source="re0" data-mode="normal">正常签到</button>
                      <button type="button" class="subscription-checkin-mode-btn ${checkin.mode === "gamble" ? "gamble" : ""} ${checkin.mode === "gamble" ? "active" : ""}" data-action="set-checkin-mode" data-source="re0" data-mode="gamble">赌狗签到</button>
                    </div>
                  </div>
                  ${checkin.mode === "gamble" ? `<p class="subscription-checkin-gamble-note">${icon("alert", 13)}<span>赌狗签到可能扣除积分，请确认后再使用。</span></p>` : ""}` : ""}
                  <div class="subscription-checkin-status">
                    <div class="subscription-checkin-status-head">
                      <span class="subscription-checkin-state ${checkin.done_today ? "done" : ""}">${icon(checkin.done_today ? "check" : "clock", 14)}${checkin.done_today ? "今日已签到" : "今日未签到"}</span>
                      ${checkin.last_result_at ? `<small>最近执行 ${esc(checkin.last_result_at)}</small>` : ""}
                    </div>
                    <p class="subscription-checkin-result ${checkin.last_result ? "" : "muted"}">${esc(checkin.last_result || "暂无签到记录")}</p>
                  </div>
                  ${checkin.blocked ? `<p class="subscription-checkin-blocked">${icon("alert", 14)}<span>${esc(checkin.blocked)}</span></p>` : ""}
                  <div class="subscription-checkin-actions">
                    <button class="btn btn-primary btn-sm" type="button" data-action="run-source-checkin" data-source="${sourceKey}" ${checkin.blocked ? "disabled" : ""}>${icon("check", 15)}立即签到</button>
                  </div>
                </section>`;
              })()}
            </div>
            <div class="form-error" id="subscription-settings-error" role="alert" hidden></div>
            <div class="form-actions">
              ${(() => {
                const healthFailed = Boolean(sourceHealth && (sourceHealth.last_ok === false || ["warning", "error"].includes(sourceHealth.last_status)));
                const loggedIn = Boolean(selected?.logged_in) && !state.loginDirtyProviders.has(selectedName) && !healthFailed;
                const relogin = (Boolean(selected?.logged_in) && state.loginDirtyProviders.has(selectedName)) || healthFailed;
                return `<button class="btn btn-secondary" type="button" data-action="test-subscription-source" ${loggedIn ? 'disabled aria-label="当前来源已登录"' : ""}>${icon(loggedIn ? "check" : "user", 16)}${loggedIn ? "已登录" : relogin ? "重新登录" : "登录"}</button>`;
              })()}
              <button class="btn btn-primary" type="submit">${icon("save", 16)}保存当前来源设置</button>
            </div>
          </div>
        </div>
      </form>
      <section class="adult-source-settings-card">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("film", 18)}</span>
            <div><h3>小姐姐订阅源设置</h3><p>配置小姐姐订阅使用的搜索站点、封面来源和磁力来源。</p></div>
          </div>
        </div>
        ${adultSourceSettingsHtml(data.adult_sources || {})}
      </section>
    </section>`;
  }

  function subscriptionDiscoverViewHtml(data) {
    const items = Array.isArray(data.items) ? data.items : [];
    const subscribedKeys = new Set(items.map((item) => `${item.media_type}-${item.tmdb_id}`));
    const results = Array.isArray(state.subscriptionResults) ? state.subscriptionResults : [];
    const mediaType = ["all", "movie", "tv"].includes(state.subscriptionMediaType) ? state.subscriptionMediaType : "all";
    const mediaOptions = [["all", "全部"], ["movie", "电影"], ["tv", "剧集"]];
    const movieGenres = [
      ["drama", "剧情"], ["scifi", "科幻"], ["action", "动作"], ["comedy", "喜剧"],
      ["romance", "爱情"], ["adventure", "冒险"], ["family", "家庭"], ["music", "音乐"],
      ["fantasy", "奇幻"], ["animation", "动画"], ["horror", "恐怖"], ["thriller", "惊悚"],
      ["war", "战争"], ["documentary", "纪录"], ["crime", "犯罪"], ["mystery", "悬疑"],
      ["western", "西部"], ["history", "历史"],
    ];
    const tvGenres = [
      ["drama", "剧情"], ["scifi", "科幻"], ["action", "动作"], ["comedy", "喜剧"],
      ["adventure", "冒险"], ["family", "家庭"], ["kids", "儿童"], ["animation", "动画"],
      ["war", "战争"], ["documentary", "纪录"], ["crime", "犯罪"], ["mystery", "悬疑"],
      ["western", "西部"], ["reality", "真人秀"], ["talk", "脱口秀"], ["soap", "肥皂剧"],
      ["news", "新闻"],
    ];
    const genreMap = new Map();
    if (mediaType !== "tv") movieGenres.forEach(([value, label]) => genreMap.set(value, label));
    if (mediaType !== "movie") tvGenres.forEach(([value, label]) => genreMap.set(value, label));
    const genreOptions = [["", "全部"], ...Array.from(genreMap.entries())];
    const countryOptions = [
      ["", "全部"], ["overseas", "海外"], ["west", "欧美"], ["asia", "亚洲"], ["US", "美国"], ["JP", "日本"],
      ["KR", "韩国"], ["GB", "英国"], ["FR", "法国"], ["DE", "德国"], ["IN", "印度"], ["TH", "泰国"],
      ["CN", "大陆"], ["HK", "香港"], ["TW", "台湾"], ["CA", "加拿大"], ["AU", "澳大利亚"],
      ["RU", "俄罗斯"], ["IT", "意大利"], ["ES", "西班牙"], ["BR", "巴西"], ["SE", "瑞典"],
    ];
    const currentYear = new Date().getFullYear();
    const yearOptions = [
      ["", "全部"], [`${currentYear - 2}-${currentYear}`, "近三年"],
      ...Array.from({ length: Math.max(0, currentYear - 2009) }, (_, index) => {
        const value = String(currentYear - index);
        return [value, value];
      }),
      ["2020-2029", "20年代"], ["2010-2019", "10年代"], ["2000-2009", "00年代"],
      ["1990-1999", "90年代"], ["1980-1989", "80年代"], ["1970-1979", "70年代"],
      ["1960-1969", "60年代"], ["1900-1959", "更早"],
    ];
    const languageOptions = [
      ["", "全部"], ["en", "英语"], ["fr", "法语"], ["zh", "国语"], ["cn", "粤语"], ["ja", "日语"],
      ["ko", "韩语"], ["th", "泰语"], ["de", "德语"], ["ru", "俄语"], ["hi", "印地语"],
      ["es", "西班牙语"], ["it", "意大利语"], ["pt", "葡萄牙语"], ["da", "丹麦语"], ["sv", "瑞典语"],
      ["no", "挪威语"], ["pl", "波兰语"],
    ];
    const sortOptions = [["popularity", "热门优先"], ["rating", "评分优先"], ["newest", "最新上线"]];
    const optionsHtml = (options, selected) =>
      options.map(([value, label]) => `<option value="${esc(value)}" ${String(selected) === value ? "selected" : ""}>${esc(label)}</option>`).join("");
    const resultsHtml = state.subscriptionLoading && !results.length
      ? `<div class="empty-state compact"><span class="spinner"></span><h3>正在加载影视发现…</h3><p>订阅列表已经显示，发现内容稍后自动补全。</p></div>`
      : results.length
      ? `<div class="subscription-grid">${results
          .map((item, index) =>
            subscriptionResultCardHtml(item, index, "results", subscribedKeys.has(`${item.media_type}-${item.tmdb_id}`))
          )
          .join("")}</div>
        ${!state.subscriptionQuery && state.subscriptionHasMore ? `<div class="subscription-load-more"><button class="btn btn-secondary" type="button" data-action="load-more-subscriptions" ${state.subscriptionLoadingMore ? "disabled" : ""}>${state.subscriptionLoadingMore ? `<span class="spinner"></span>加载中…` : `${icon("plus", 15)}加载更多`}</button></div>` : ""}`
      : `<div class="empty-state compact"><span class="empty-icon">${icon("search", 22)}</span><h3>没有找到匹配的影视</h3><p>可以调整地区、类型、年份或搜索关键词后再试。</p></div>`;
    return `<div class="cinema-subscriptions subscription-discover-page">
      <section class="panel settings-card settings-card-wide subscription-search-panel">
        <form id="subscription-search-form" class="subscription-top-search" novalidate>
          <span class="cinema-search-icon">${icon("search", 18)}</span>
          <input id="subscription-query" name="query" type="search" value="${esc(state.subscriptionQuery || "")}" placeholder="搜索电影、剧集（中英文均可）或 TMDB ID" autocomplete="off">
          <button type="submit" class="cinema-search-button">搜索</button>
        </form>
        <form id="subscription-filter-form" class="subscription-filter-form" novalidate>
          <div class="subscription-filter-toolbar">
            <div class="subscription-media-tabs">
              ${mediaOptions
                .map(([value, label]) => `<button type="button" class="subscription-media-tab ${mediaType === value ? "active" : ""}" data-action="subscription-filter" data-filter="${value}" data-value="${value}">${label}</button>`)
                .join("")}
            </div>
            <label class="subscription-sort-inline"><span>排序</span><select name="sort">${optionsHtml(sortOptions, state.subscriptionSort || "popularity")}</select></label>
          </div>
          ${[
            ["类型", "genre", genreOptions, state.subscriptionGenre || ""],
            ["年代", "year", yearOptions, state.subscriptionYear || ""],
            ["地区", "country", countryOptions, state.subscriptionCountry || ""],
            ["语言", "language", languageOptions, state.subscriptionLanguage || ""],
          ].map(([label, key, options, selected]) => `<div class="subscription-chip-row">
            <span class="subscription-chip-label">${label}：</span>
            <div class="subscription-chip-list">${options.map(([value, text]) => `<button type="button" class="subscription-chip ${String(selected) === value ? "active" : ""}" data-action="subscription-filter" data-filter="${key}" data-value="${esc(value)}">${esc(text)}</button>`).join("")}</div>
          </div>`).join("")}
        </form>
        <div class="form-error" id="subscription-search-error" role="alert" hidden></div>
        ${data.tmdb_configured === false ? `<div class="inline-note">${icon("info", 15)}<span>还没有配置 TMDB API Key，请先到「核心设置 → TMDB」填写。</span></div>` : ""}
      </section>
      <section class="panel settings-card settings-card-wide subscription-results-panel">
        <div class="subscription-result-head">
          <div><strong>${state.subscriptionQuery ? "搜索结果" : "影视发现"}</strong><span>${results.length} 条${!state.subscriptionQuery && state.subscriptionTotalAvailable > results.length ? ` / 共约 ${state.subscriptionTotalAvailable} 条` : ""}${state.subscriptionQuery ? ` · “${esc(state.subscriptionQuery)}”` : ""}</span></div>
          ${state.subscriptionQuery ? `<button class="btn btn-secondary btn-sm" type="button" data-action="clear-subscription-search">清除搜索</button>` : ""}
        </div>
        ${resultsHtml}
      </section>
    </div>`;
  }

  function subscriptionAutomationViewHtml(data) {
    const automation = data?.automation || {};
    const check = automation.check || {};
    const filters = automation.filters || {};
    const transfer = automation.transfer || {};
    const events = new Set(Array.isArray(automation.notify?.events) ? automation.notify.events : []);
    const sections = [
      ["check", "检查计划"],
      ["filters", "资源筛选"],
      ["notify", "通知"],
      ["transfer", "自动转存"],
    ];
    const section = sections.some(([key]) => key === state.subscriptionAutomationSection)
      ? state.subscriptionAutomationSection
      : "check";
    const toggle = (name, checked) =>
      `<label class="automation-switch"><input type="checkbox" name="${name}" ${checked ? "checked" : ""}><span class="automation-slider" aria-hidden="true"></span></label>`;
    const numberField = (name, value, min, max) =>
      `<input type="number" name="${name}" min="${min}" max="${max}" value="${esc(value)}">`;
    const chips = (items) => `<div class="automation-chips">${items
      .map(
        ([key, label, phase2]) =>
          `<label class="automation-chip${phase2 ? " is-disabled" : ""}"><input type="checkbox" name="notify_events" value="${key}" ${events.has(key) && !phase2 ? "checked" : ""} ${phase2 ? "disabled" : ""}><span>${esc(label)}${phase2 ? ` <em>第二期</em>` : ""}</span></label>`
      )
      .join("")}</div>`;
    return `<div class="cinema-subscriptions subscription-automation-page">
      <section class="panel settings-card settings-card-wide subscription-settings-panel">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("sliders", 19)}</span>
            <div><h2>订阅设置</h2><p>选择左侧设置项，在右侧修改；失焦后自动保存并对全部订阅全局生效。</p></div>
          </div>
        </div>
        <form id="subscription-automation-form" class="form-stack" novalidate>
          <div class="subscription-sources-layout">
            <aside class="subscription-source-sidebar">
              <div class="subscription-source-sidebar-head">${icon("sliders", 18)}<span>设置项</span></div>
              <nav class="subscription-source-list">
                ${sections
                  .map(
                    ([key, label]) =>
                      `<button class="subscription-source-item automation-nav-item ${section === key ? "active" : ""}" type="button" data-action="select-subscription-automation" data-section="${key}"><span class="subscription-source-name">${esc(label)}</span></button>`
                  )
                  .join("")}
              </nav>
            </aside>
            <div class="subscription-source-detail">
              <section class="subscription-provider-card automation-panel" data-automation-section="check" ${section === "check" ? "" : "hidden"}>
                <div class="automation-panel-head"><h3>检查计划</h3><p>按 Cron 定时检查全部订阅；到点后从已启用的订阅源查找新资源。是否自动转存见「自动转存」。</p></div>
          <div class="automation-row">
            <div class="automation-label">定时检查</div>
            <div class="automation-control">${toggle("check_enabled", Boolean(check.enabled))}</div>
          </div>
          <div class="automation-row">
            <div class="automation-label">Cron 表达式</div>
            <div class="automation-control">
              <input id="subscription-check-cron" name="cron" type="text" value="${esc(check.cron || "0 * * * *")}" placeholder="0 * * * *" spellcheck="false" autocomplete="off" aria-label="订阅检查 Cron 表达式">
              <div class="form-error" id="subscription-check-cron-error" role="alert" hidden></div>
              <div class="cron-next-lines" id="subscription-check-cron-next-list">${cronNextRunsLinesHtml([])}</div>
              <p class="automation-note">标准 5 字段 Cron，例如 <code>0 * * * *</code> 每小时整点，<code>*/30 * * * *</code> 每 30 分钟。服务器本地时间；开启时必须填写。</p>
              <div class="cron-presets">
                <span class="cron-presets-label">快捷方式</span>
                <button type="button" class="cron-preset" data-action="apply-subscription-cron" data-cron="0 * * * *">每小时整点</button>
                <button type="button" class="cron-preset" data-action="apply-subscription-cron" data-cron="*/30 * * * *">每 30 分钟</button>
                <button type="button" class="cron-preset" data-action="apply-subscription-cron" data-cron="0 8 * * *">每天 08:00</button>
              </div>
            </div>
          </div>
        </section>
              <section class="subscription-provider-card automation-panel" data-automation-section="filters" ${section === "filters" ? "" : "hidden"}>
                <div class="automation-panel-head"><h3>资源筛选</h3><p>自动检查时先按这些规则过滤和排序；手动查看详情不受影响。</p></div>
          <div class="automation-row">
            <div class="automation-label">资源优先级</div>
            <div class="automation-control">
              <p class="automation-note">默认始终按「媒体整理 → 洗版策略」排序；优先关键词始终生效，两者同时时先比较关键词。</p>
              <label class="automation-text-field"><span>优先关键词</span><input type="text" name="custom_priority" maxlength="500" placeholder="简繁英,中文字幕,中字,简体中文,FRDS" value="${esc(filters.custom_priority || "简繁英,中文字幕,中字,简体中文,繁体中文,简中,繁中,双语字幕,中英双字")}"></label>
            </div>
          </div>
          <div class="automation-row">
            <div class="automation-label">只要命中前 N 条</div>
            <div class="automation-control">
              <div class="automation-inline-fields">
                <label class="automation-inline-field">${numberField("top_n", filters.top_n ?? 0, 0, 100)}<span>条</span></label>
              </div>
              <p class="automation-note">0 = 不限，规则只用来排先后；设了以后只处理排在前面的 N 条。</p>
            </div>
          </div>
          <div class="automation-row">
            <div class="automation-label">单个视频大小</div>
            <div class="automation-control">
              <div class="automation-inline-fields">
                <label class="automation-inline-field">${numberField("min_size_gb", filters.min_size_gb ?? 0, 0, 1000)}<span>GB</span></label>
                <span class="automation-range-sep">到</span>
                <label class="automation-inline-field">${numberField("max_size_gb", filters.max_size_gb ?? 0, 0, 1000)}<span>GB</span></label>
              </div>
              <p class="automation-note">0 = 不限；资源没有写大小时不参与过滤。</p>
            </div>
          </div>
          <div class="automation-row">
            <div class="automation-label">排除关键词</div>
            <div class="automation-control">
              <label class="automation-text-field"><input type="text" name="exclude_words" maxlength="500" placeholder="TC,枪版,CAM" value="${esc(filters.exclude_words || "")}"></label>
              <p class="automation-note">标题包含任意一个词就跳过，逗号分隔；无论是否开启洗版、是否填写优先关键词都会生效。</p>
            </div>
          </div>
        </section>
              <section class="subscription-provider-card automation-panel" data-automation-section="notify" ${section === "notify" ? "" : "hidden"}>
                <div class="automation-panel-head"><h3>通知</h3><p>自动检查发现新资源、长期找不到等事件时推送；使用「消息通知」里已启用的渠道。</p></div>
          <div class="automation-row">
            <div class="automation-label">推送</div>
            <div class="automation-control">${chips([
              ["new_resources", "发现新资源", false],
              ["new_subscription", "新订阅", false],
              ["manual_transfer", "提交了资源", false],
              ["long_not_found", "长期找不到", false],
            ])}</div>
          </div>
        </section>
              <section class="subscription-provider-card automation-panel" data-automation-section="transfer" ${section === "transfer" ? "" : "hidden"}>
                <div class="automation-panel-head"><h3>自动转存</h3><p>发现新资源后自动提交 115；自动解锁会消耗 RE0 / 颠影 积分，必须由你设置上限。</p></div>
                <div class="automation-row">
                  <div class="automation-label">自动提交 115</div>
                  <div class="automation-control">
                    ${toggle("auto_transfer", Boolean(transfer.auto_transfer))}
                    <p class="automation-note">开启后，后台检查发现的<strong>新资源</strong>会直接提交 115；已经通知过的老资源不会自动处理。</p>
                  </div>
                </div>
                <div class="automation-row">
                  <div class="automation-label">自动解锁</div>
                  <div class="automation-control">
                    ${toggle("auto_unlock", Boolean(transfer.auto_unlock))}
                    <p class="automation-note">只在开启“自动提交 115”时生效；需要 115 已登录、对应来源已启用并在内置浏览器里保持登录。</p>
                  </div>
                </div>
                <div class="automation-row">
                  <div class="automation-label">单条资源最多积分</div>
                  <div class="automation-control">
                    <div class="automation-inline-fields">
                      <label class="automation-inline-field">${numberField("max_unlock_points", transfer.max_unlock_points ?? 0, 0, 1000)}<span>积分</span></label>
                    </div>
                    <p class="automation-note">0 = 不自动解锁需要积分的资源（免费解锁仍会执行）；积分未知时也不解锁。手动点“解锁并转存”不受此上限限制。</p>
                  </div>
                </div>
                <p class="automation-phase-note">超出上限、关闭自动解锁或 115 未登录时只通知，不会扣积分；自动解锁失败会记录原因，该资源不会在后续检查里反复尝试。</p>
              </section>
              <div class="automation-actions">
                <span class="automation-note">修改后失焦自动保存并立即生效。自动转存和自动解锁只处理之后新发现的资源；手动解锁不受积分上限限制。</span>
                <button class="btn btn-primary" type="button" data-action="save-subscription-automation">${icon("save", 15)}保存订阅设置</button>
              </div>
            </div>
          </div>
        </form>
      </section>
    </div>`;
  }

  async function saveSubscriptionAutomation(button) {
    const form = document.getElementById("subscription-automation-form");
    if (!form) return;
    const formData = new FormData(form);
    const number = (name, fallback = 0) => {
      const value = Number(formData.get(name));
      return Number.isFinite(value) ? value : fallback;
    };
    const checked = (name) => Boolean(form.querySelector(`[name="${name}"]:checked`));
    const events = [...form.querySelectorAll('input[name="notify_events"]:checked')].map((input) => input.value);
    const payload = {
      check: {
        enabled: checked("check_enabled"),
        cron: String(formData.get("cron") ?? ""),
      },
      filters: {
        top_n: number("top_n", 0),
        min_size_gb: number("min_size_gb", 0),
        max_size_gb: number("max_size_gb", 0),
        exclude_words: String(formData.get("exclude_words") ?? ""),
        custom_priority: String(formData.get("custom_priority") ?? ""),
      },
      notify: { events },
      transfer: {
        auto_transfer: checked("auto_transfer"),
        auto_unlock: checked("auto_unlock"),
        max_unlock_points: number("max_unlock_points", 0),
      },
    };
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const saved = await api("/api/subscriptions/automation", { method: "POST", body: payload });
      if (state.subscriptions) state.subscriptions.automation = saved;
      showToast("订阅设置已保存", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "订阅设置保存失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function subscriptionAdultViewHtml(data) {
    const items = (Array.isArray(data.items) ? data.items : []).filter(
      (item) => item.media_type === "adult"
    );
    const allResults = Array.isArray(state.adultResults) ? state.adultResults : [];
    const yearValue = (item) => String(item.year || item.release_date || "").slice(0, 4);
    const yearOptions = Array.from(new Set(allResults.map(yearValue).filter((value) => /^\d{4}$/.test(value))))
      .sort()
      .reverse();
    const genreValues = Array.from(new Set(allResults.flatMap((item) => Array.isArray(item.genres) ? item.genres : [])))
      .filter(Boolean)
      .slice(0, 18);
    const studioValues = Array.from(new Set(allResults.map((item) => item.studio || "").filter(Boolean))).slice(0, 12);
    const actressValues = Array.from(new Set(allResults.flatMap((item) =>
      Array.isArray(item.actresses) && item.actresses.length
        ? item.actresses
        : (item.actress ? [item.actress] : [])
    ).filter(Boolean))).slice(0, 16);
    const seriesValues = Array.from(new Set(allResults.map((item) => item.series || "").filter(Boolean))).slice(0, 12);
    const selectedYear = state.adultFilterYear || "";
    const selectedGenre = state.adultFilterGenre || "";
    const selectedStudio = state.adultFilterStudio || "";
    const selectedActress = state.adultFilterActress || "";
    const selectedSeries = state.adultFilterSeries || "";
    const selectedCensored = state.adultFilterCensored || "";
    const results = allResults.filter((item) => {
      const year = yearValue(item);
      if (selectedYear === "recent" && !(Number(year) >= new Date().getFullYear() - 2)) return false;
      if (selectedYear && selectedYear !== "recent" && year !== selectedYear) return false;
      if (selectedGenre && !(Array.isArray(item.genres) && item.genres.includes(selectedGenre))) return false;
      if (selectedStudio && item.studio !== selectedStudio) return false;
      if (selectedActress) {
        const actresses = Array.isArray(item.actresses) && item.actresses.length
          ? item.actresses
          : String(item.actress || "").split(/\s+/).filter(Boolean);
        if (!actresses.includes(selectedActress)) return false;
      }
      if (selectedSeries && item.series !== selectedSeries) return false;
      if (selectedCensored && item.adult_censored !== selectedCensored) return false;
      return true;
    }).sort((left, right) => {
      if (state.adultSort === "title") return String(left.title || "").localeCompare(String(right.title || ""), "zh-CN");
      if (state.adultSort === "score") return Number(right.score || 0) - Number(left.score || 0);
      return String(right.release_date || "").localeCompare(String(left.release_date || ""));
    });
    const adultSources = data.adult_sources || {};
    const resultCardHtml = (item) => {
      const code = item.code || "";
      const details = [item.actress, item.studio, item.release_date].filter(Boolean).join(" · ");
      const cover = subscriptionPosterSrc({ ...item, media_type: "adult" });
      return `<article class="subscription-card following-card adult-result-card">
        ${cover ? `<img class="subscription-poster" src="${esc(cover)}" alt="" referrerpolicy="no-referrer" loading="lazy">` : `<div class="subscription-poster subscription-poster-empty">${icon("film", 28)}</div>`}
        <div class="subscription-card-main">
          <span class="eyebrow">番号 ${esc(code)}</span>
          <h3>${esc(item.title || code)}</h3>
          ${details ? `<p class="subscription-original">${esc(details)}</p>` : ""}
          <div class="subscription-card-actions">
            <button class="btn btn-primary btn-sm" type="button" data-action="adult-subscribe-result" data-code="${esc(code)}" ${item.subscribed ? "disabled" : ""}>${icon(item.subscribed ? "check" : "plus", 14)}${item.subscribed ? "已订阅" : "订阅"}</button>
          </div>
        </div>
      </article>`;
    };
    const cardHtml = (item) => {
      const progress = item.progress || {};
      const code = item.code || item.title || "";
      const displayTitle = item.original_title || code;
      const details = [item.actress, item.studio, item.release_date].filter(Boolean).join(" · ");
      return `<article class="subscription-card following-card ${item.completed ? "following-card-completed" : ""}">
        ${subscriptionPosterHtml(item)}
        <div class="subscription-card-main">
          <div class="following-card-top">
            <span class="eyebrow">小姐姐 · ${esc(code)}</span>
            <span class="following-status-pill tone-${item.completed ? "green" : esc(progress.tone || "muted")}">${item.completed ? "已完成" : "订阅中"}</span>
          </div>
          <h3>${esc(displayTitle)}</h3>
          ${details ? `<p class="subscription-original">${esc(details)}</p>` : ""}
          ${item.overview && item.overview !== displayTitle ? `<p class="subscription-overview">${esc(item.overview)}</p>` : ""}
          <div class="following-meta">
            <span class="following-subscribed-badge">${icon("check", 12)}番号订阅</span>
            <span>${item.last_check_at ? `上次检查 ${esc(formatDateTime(item.last_check_at, true))}` : "尚未检查过"}</span>
            <button class="btn btn-ghost btn-sm following-complete-toggle" type="button" data-action="toggle-subscription-complete" data-id="${esc(item.id)}" data-completed="${item.completed ? "false" : "true"}">${item.completed ? "恢复订阅中" : "标记已完成"}</button>
          </div>
          ${item.last_check_message ? `<p class="following-message">${esc(item.last_check_message)}</p>` : ""}
          <div class="subscription-card-actions">
            <span class="badge badge-muted">番号 ${esc(code)}</span>
            ${item.completed ? "" : `<button class="btn btn-primary btn-sm" type="button" data-action="check-subscription-now" data-id="${esc(item.id)}">${icon("refresh", 14)}检查更新</button>`}
            <button class="btn btn-secondary btn-sm" type="button" data-action="view-subscription-detail" ${subscriptionDetailAttrs(item, item.id)}>${icon("search", 14)}查看详情</button>
            <button class="btn btn-ghost btn-danger-ghost btn-sm" type="button" data-action="remove-subscription" data-id="${esc(item.id)}">${icon("trash", 14)}取消订阅</button>
          </div>
        </div>
      </article>`;
    };
    return `<div class="cinema-subscriptions subscription-adult-page">
      <section class="panel settings-card settings-card-wide subscription-adult-panel">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("film", 19)}</span>
            <div><h2>小姐姐订阅</h2><p>输入番号订阅；MetaTube 自动补全标题、女优、片商和封面，资源检查复用已启用的订阅源。</p></div>
          </div>
        </div>
        <form id="adult-search-form" class="adult-search-form" novalidate>
          <span class="cinema-search-icon">${icon("search", 18)}</span>
          <input name="query" type="search" value="${esc(state.adultQuery || "")}" placeholder="搜索番号、女优、片商或关键词，例如 SSIS-123" autocomplete="off" aria-label="搜索小姐姐影片">
          ${state.adultQuery ? `<button type="button" class="adult-search-clear" data-action="clear-adult-search" aria-label="清空搜索">${icon("x", 15)}</button>` : ""}
          <button type="submit" class="btn btn-primary">${icon("search", 15)}搜索</button>
        </form>
        ${allResults.length ? `<div class="adult-filter-panel">
          <div class="adult-filter-head">
            <span>筛选结果</span>
            <label class="subscription-sort-inline"><span>排序</span><select id="adult-sort"><option value="newest" ${state.adultSort === "newest" ? "selected" : ""}>最新发行</option><option value="score" ${state.adultSort === "score" ? "selected" : ""}>评分优先</option><option value="title" ${state.adultSort === "title" ? "selected" : ""}>标题排序</option></select></label>
          </div>
          <div class="subscription-chip-row"><span class="subscription-chip-label">年代：</span><div class="subscription-chip-list">
            <button type="button" class="subscription-chip ${!selectedYear ? "active" : ""}" data-action="adult-filter" data-filter="year" data-value="">全部</button>
            <button type="button" class="subscription-chip ${selectedYear === "recent" ? "active" : ""}" data-action="adult-filter" data-filter="year" data-value="recent">近三年</button>
            ${yearOptions.map((value) => `<button type="button" class="subscription-chip ${selectedYear === value ? "active" : ""}" data-action="adult-filter" data-filter="year" data-value="${esc(value)}">${esc(value)}</button>`).join("")}
          </div></div>
          ${genreValues.length ? `<div class="subscription-chip-row"><span class="subscription-chip-label">类型：</span><div class="subscription-chip-list">
            <button type="button" class="subscription-chip ${!selectedGenre ? "active" : ""}" data-action="adult-filter" data-filter="genre" data-value="">全部</button>
            ${genreValues.map((value) => `<button type="button" class="subscription-chip ${selectedGenre === value ? "active" : ""}" data-action="adult-filter" data-filter="genre" data-value="${esc(value)}">${esc(value)}</button>`).join("")}
          </div></div>` : ""}
          ${studioValues.length ? `<div class="subscription-chip-row"><span class="subscription-chip-label">片商：</span><div class="subscription-chip-list">
            <button type="button" class="subscription-chip ${!selectedStudio ? "active" : ""}" data-action="adult-filter" data-filter="studio" data-value="">全部</button>
            ${studioValues.map((value) => `<button type="button" class="subscription-chip ${selectedStudio === value ? "active" : ""}" data-action="adult-filter" data-filter="studio" data-value="${esc(value)}">${esc(value)}</button>`).join("")}
          </div></div>` : ""}
          ${actressValues.length ? `<div class="subscription-chip-row"><span class="subscription-chip-label">女优：</span><div class="subscription-chip-list">
            <button type="button" class="subscription-chip ${!selectedActress ? "active" : ""}" data-action="adult-filter" data-filter="actress" data-value="">全部</button>
            ${actressValues.map((value) => `<button type="button" class="subscription-chip ${selectedActress === value ? "active" : ""}" data-action="adult-filter" data-filter="actress" data-value="${esc(value)}">${esc(value)}</button>`).join("")}
          </div></div>` : ""}
          ${seriesValues.length ? `<div class="subscription-chip-row"><span class="subscription-chip-label">系列：</span><div class="subscription-chip-list">
            <button type="button" class="subscription-chip ${!selectedSeries ? "active" : ""}" data-action="adult-filter" data-filter="series" data-value="">全部</button>
            ${seriesValues.map((value) => `<button type="button" class="subscription-chip ${selectedSeries === value ? "active" : ""}" data-action="adult-filter" data-filter="series" data-value="${esc(value)}">${esc(value)}</button>`).join("")}
          </div></div>` : ""}
          <div class="subscription-chip-row"><span class="subscription-chip-label">分类：</span><div class="subscription-chip-list">
            ${[["", "全部"], ["有码", "有码"], ["无码", "无码"]].map(([value, label]) => `<button type="button" class="subscription-chip ${selectedCensored === value ? "active" : ""}" data-action="adult-filter" data-filter="censored" data-value="${value}">${label}</button>`).join("")}
          </div></div>
        </div>` : ""}
        ${state.adultLoading
          ? `<div class="empty-state compact"><span class="spinner"></span><h3>正在搜索小姐姐影片…</h3></div>`
          : state.adultSearched
            ? results.length
              ? `<div class="subscription-grid following-grid adult-subscription-grid">${results.map(resultCardHtml).join("")}</div>`
              : `<div class="empty-state compact"><span class="empty-icon">${icon("search", 22)}</span><h3>没有找到匹配的小姐姐影片</h3><p>可以尝试输入完整番号、女优名或片商名。</p></div>`
            : `<div class="empty-state compact"><span class="empty-icon">${icon("search", 22)}</span><h3>搜索小姐姐影片</h3><p>输入番号、女优或片商名称，查看带封面的搜索结果后直接点击订阅。</p></div>`}
      </section>
    </div>`;
  }

  async function searchAdultSubscriptions(form, button = null) {
    const input = form.querySelector('input[name="query"]');
    const query = String(input?.value || "").trim();
    if (!query) {
      showToast("请输入番号、女优、片商或关键词", "warning");
      return;
    }
    if (button) setButtonBusy(button, true, "搜索中…");
    state.adultQuery = query;
    state.adultFilterYear = "";
    state.adultFilterGenre = "";
    state.adultFilterStudio = "";
    state.adultFilterActress = "";
    state.adultFilterSeries = "";
    state.adultFilterCensored = "";
    state.adultLoading = true;
    state.adultSearched = false;
    render();
    try {
      const data = await api("/api/subscriptions/adult/search", {
        method: "POST",
        body: { query },
        timeoutMs: 45000,
      });
      state.adultResults = Array.isArray(data.results) ? data.results : [];
      state.adultSearched = true;
    } catch (error) {
      state.adultResults = [];
      state.adultSearched = true;
      if (error.status !== 401) showToast(error.message || "搜索小姐姐影片失败", "error");
    } finally {
      state.adultLoading = false;
      render();
    }
  }

  function clearAdultSearch() {
    state.adultQuery = "";
    state.adultResults = null;
    state.adultSearched = false;
    state.adultBrowseAttempted = false;
    state.adultFilterYear = "";
    state.adultFilterGenre = "";
    state.adultFilterStudio = "";
    state.adultFilterActress = "";
    state.adultFilterSeries = "";
    state.adultFilterCensored = "";
    render();
  }

  async function saveAdultSourceSettings(form) {
    if (!form) return;
    const payload = {
      use_existing_sources: Boolean(form.elements.use_existing_sources?.checked),
      javbus_enabled: Boolean(form.elements.javbus_enabled?.checked),
      javbus_base_url: String(form.elements.javbus_base_url?.value || "").trim(),
      javdb_enabled: Boolean(form.elements.javdb_enabled?.checked),
      javdb_base_url: String(form.elements.javdb_base_url?.value || "").trim(),
      nyaa_enabled: Boolean(form.elements.nyaa_enabled?.checked),
      nyaa_base_url: String(form.elements.nyaa_base_url?.value || "").trim(),
    };
    try {
      const data = await api("/api/subscriptions/adult/sources", {
        method: "POST",
        body: payload,
      });
      state.subscriptions = data;
      showToast("小姐姐订阅源设置已保存", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存小姐姐订阅源设置失败", "error");
    }
  }

  function scheduleAdultBrowse() {
    if (
      state.view !== "subscriptions" ||
      state.subscriptionTab !== "adult" ||
      state.adultResults !== null ||
      state.adultLoading ||
      state.adultBrowseAttempted
    ) {
      return;
    }
    state.adultBrowseAttempted = true;
    window.setTimeout(async () => {
      state.adultLoading = true;
      render();
      try {
        const data = await api("/api/subscriptions/adult/search", {
          method: "POST",
          body: { query: "SSIS" },
          timeoutMs: 45000,
        });
        state.adultResults = Array.isArray(data.results) ? data.results : [];
        state.adultSearched = true;
      } catch (error) {
        state.adultResults = [];
        state.adultSearched = false;
        if (error.status !== 401) {
          showToast(error.message || "读取小姐姐推荐失败，可使用搜索或番号订阅", "warning");
        }
      } finally {
        state.adultLoading = false;
        render();
      }
    }, 0);
  }

  async function subscribeAdultCode(button, code) {
    if (!code) return;
    if (button) setButtonBusy(button, true, "订阅中…");
    try {
      const selected = (state.adultResults || []).find(
        (item) => String(item.code || "").toUpperCase() === String(code || "").toUpperCase()
      );
      const data = await api("/api/subscriptions/adult/add", {
        method: "POST",
        body: {
          code,
          metadata: selected
            ? {
                title: selected.title || "",
                poster_url: selected.poster_url || "",
                actress: selected.actress || "",
                studio: selected.studio || "",
                release_date: selected.release_date || "",
                year: selected.year || "",
                series: selected.series || "",
                genres: Array.isArray(selected.genres) ? selected.genres : [],
              }
            : {},
        },
        timeoutMs: 45000,
      });
      state.subscriptions = data;
      if (Array.isArray(state.adultResults)) {
        state.adultResults = state.adultResults.map((item) =>
          String(item.code || "").toUpperCase() === String(code || "").toUpperCase()
            ? { ...item, subscribed: true }
            : item
        );
      }
      showToast(data.already_subscribed ? "这个番号已经订阅过了" : "小姐姐订阅已添加", data.already_subscribed ? "warning" : "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "订阅失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function addAdultSubscription(form) {
    const input = form.querySelector("#adult-subscription-code");
    const code = String(input?.value || "").trim();
    const errorEl = document.getElementById("adult-subscription-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!code) {
      if (errorEl) {
        errorEl.textContent = "请输入影片番号";
        errorEl.hidden = false;
      }
      return;
    }
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "添加中…");
    try {
      const data = await api("/api/subscriptions/adult/add", {
        method: "POST",
        body: { code },
        timeoutMs: 45000,
      });
      state.subscriptions = data;
      showToast(
        data.already_subscribed
          ? "这个番号已经在订阅列表中"
          : data.metadata_found
            ? "小姐姐订阅已添加，MetaTube 信息已补全"
            : "小姐姐订阅已添加，MetaTube 暂未找到元数据",
        data.already_subscribed ? "warning" : "success"
      );
      render();
    } catch (error) {
      if (error.status === 401) return;
      const message = error.message || "添加小姐姐订阅失败";
      if (errorEl) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      } else {
        showToast(message, "error");
      }
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function subscriptionFollowingViewHtml(data) {
    const items = Array.isArray(data.items) ? data.items : [];
    const activeItems = items.filter((item) => !item.completed);
    const completedItems = items.filter((item) => item.completed);
    const summary = [
      ["订阅中 · 剧集", activeItems.filter((item) => item.media_type === "tv").length, "play"],
      ["订阅中 · 电影", activeItems.filter((item) => item.media_type === "movie").length, "film"],
      ["订阅中 · 小姐姐", activeItems.filter((item) => item.media_type === "adult").length, "sparkles"],
      ["已完成 · 剧集", completedItems.filter((item) => item.media_type === "tv").length, "check"],
      ["已完成 · 电影", completedItems.filter((item) => item.media_type === "movie").length, "check"],
      ["已完成 · 小姐姐", completedItems.filter((item) => item.media_type === "adult").length, "check"],
    ];
    const cardHtml = (item) => {
      const progress = item.progress || {};
      const isTv = item.media_type === "tv";
      const seasons = Array.isArray(progress.seasons) ? progress.seasons : [];
      const seasonHtml = seasons.map((season) => `<div class="following-season">
        <div class="following-season-head"><strong>第 ${esc(season.season)} 季</strong><span>已订阅 ${(season.episodes || []).length} 集</span></div>
        <div class="following-episode-grid">${(season.episodes || []).map((episode) => `<span class="following-episode-chip done" title="已订阅">${esc(episode.label)}</span>`).join("")}</div>
      </div>`).join("");
      const progressHtml = isTv
        ? `<div class="following-progress">
            <div class="following-progress-head"><span>追更进度</span><strong>${progress.latest ? esc(progress.latest) : "等待识别集数"}</strong><small>${progress.episode_count ? `共 ${esc(progress.episode_count)} 集` : "暂无已识别集数"}</small></div>
            ${seasonHtml || `<p class="following-progress-empty">检查到资源后会按季显示已订阅的集数，已订阅的集数会用绿色标记。</p>`}
          </div>`
        : `<div class="following-movie-note">${icon("film", 14)}<span>电影订阅 · ${esc(progress.status_label || "等待检查")}</span></div>`;
      return `<article class="subscription-card following-card ${isTv ? "following-card-tv" : "following-card-movie"}">
        ${subscriptionPosterHtml(item)}
        <div class="subscription-card-main">
          <div class="following-card-top">
            <span class="eyebrow">${isTv ? "剧集" : "电影"}${item.year ? ` · ${esc(item.year)}` : ""}</span>
            <span class="following-status-pill tone-${item.completed ? "green" : esc(progress.tone || "muted")}">${item.completed ? "已完成" : "订阅中"}</span>
          </div>
          <h3>${esc(item.title || "")}</h3>
          ${item.original_title && item.original_title !== item.title ? `<p class="subscription-original">${esc(item.original_title)}</p>` : ""}
          <div class="following-meta">
            <span class="following-subscribed-badge">${icon("check", 12)}已订阅</span>
            <span>${item.last_check_at ? `上次检查 ${esc(formatDateTime(item.last_check_at, true))}` : "尚未检查过"}</span>
            <button class="btn btn-ghost btn-sm following-complete-toggle" type="button" data-action="toggle-subscription-complete" data-id="${esc(item.id)}" data-completed="${item.completed ? "false" : "true"}">${item.completed ? "恢复订阅中" : "标记已完成"}</button>
          </div>
          ${item.last_check_message ? `<p class="following-message">${esc(item.last_check_message)}</p>` : ""}
          ${progressHtml}
          <div class="subscription-card-actions">
            <span class="badge badge-muted">${item.media_type === "adult" ? `番号 ${esc(item.code || item.title || "")}` : `TMDB ${esc(item.tmdb_id)}`}</span>
            ${item.completed ? "" : `<button class="btn btn-primary btn-sm" type="button" data-action="check-subscription-now" data-id="${esc(item.id)}">${icon("refresh", 14)}检查更新</button>`}
            <button class="btn btn-secondary btn-sm" type="button" data-action="view-subscription-detail" ${subscriptionDetailAttrs(item, item.id)}>${icon("search", 14)}查看详情</button>
            <button class="btn btn-ghost btn-danger-ghost btn-sm" type="button" data-action="remove-subscription" data-id="${esc(item.id)}">${icon("trash", 14)}取消订阅</button>
          </div>
        </div>
      </article>`;
    };
    return `<div class="cinema-subscriptions subscription-following-page">
      <section class="panel settings-card settings-card-wide subscription-following-panel">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("film", 19)}</span>
            <div><h2>我的订阅</h2><p>查看已订阅影视、订阅状态与追更进度；剧集按季显示已订阅集数。</p></div>
          </div>
          <div class="form-actions"><button class="btn btn-secondary btn-sm" type="button" data-action="refresh-following">${icon("refresh", 14)}刷新</button></div>
        </div>
        <div class="following-summary-grid">${summary.map(([label, value, iconName]) => `<div class="following-summary-item"><span>${icon(iconName, 16)}</span><div><strong>${esc(value)}</strong><small>${esc(label)}</small></div></div>`).join("")}</div>
        ${items.length
          ? `<div class="subscription-grid following-grid">${items.map(cardHtml).join("")}</div>`
          : `<div class="empty-state compact"><span class="empty-icon">${icon("film", 22)}</span><h3>还没有订阅任何影视</h3><p>在「影视订阅」中搜索或筛选 TMDB，找到想看的电影或剧集后点击「订阅」。</p></div>`}
      </section>
    </div>`;
  }

  async function refreshFollowingSubscriptions(button = null) {
    if (button) setButtonBusy(button, true, "刷新中…");
    try {
      state.subscriptions = await api("/api/subscriptions");
      if (state.view === "subscriptions" && state.subscriptionTab === "following") render();
      if (button) showToast("订阅列表已刷新", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "刷新订阅列表失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function checkSubscriptionNow(button, id) {
    if (!id) return;
    if (button) setButtonBusy(button, true, "检查中…");
    try {
      const data = await api("/api/subscriptions/check-now", {
        method: "POST",
        body: { id },
        timeoutMs: 180000,
      });
      if (data.subscriptions) state.subscriptions = data.subscriptions;
      showToast(data.message || "订阅检查完成", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "订阅检查失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function toggleSubscriptionCompleted(button, id, completed) {
    if (!id) return;
    if (button) setButtonBusy(button, true, completed ? "标记中…" : "恢复中…");
    try {
      const data = await api("/api/subscriptions/complete", {
        method: "POST",
        body: { id, completed: Boolean(completed) },
      });
      state.subscriptions = data;
      showToast(completed ? "订阅已标记为已完成" : "订阅已恢复为订阅中", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "更新订阅状态失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function subscriptionsViewHtml() {
    const data = state.subscriptions;
    if (!data) return loadingPanelHtml("正在读取影视订阅…");
    const tab = ["subscriptions", "adult", "following", "automation", "sources"].includes(state.subscriptionTab)
      ? state.subscriptionTab
      : "subscriptions";
    const tabs = [
      ["subscriptions", "sparkles", "影视订阅"],
      ["adult", "film", "小姐姐订阅"],
      ["following", "film", "我的订阅"],
      ["automation", "sliders", "订阅设置"],
      ["sources", "server", "订阅源"],
    ];
    const tabsHtml = `<div class="settings-tabbar subscription-tabs">${tabs
      .map(
        ([key, iconName, label]) =>
          `<button class="sync-tab settings-tab ${tab === key ? "active" : ""}" type="button" role="tab" aria-selected="${tab === key}" data-action="switch-subscription-tab" data-tab="${key}">${icon(iconName, 16)}<span><strong>${esc(label)}</strong></span></button>`
      )
      .join("")}</div>`;
    const content =
      tab === "sources"
        ? subscriptionSettingsViewHtml()
        : tab === "automation"
          ? subscriptionAutomationViewHtml(data)
          : tab === "following"
            ? subscriptionFollowingViewHtml(data)
            : tab === "adult"
              ? subscriptionAdultViewHtml(data)
            : subscriptionDiscoverViewHtml(data);
    return `<div class="subscription-page">${tabsHtml}${content}</div>`;
  }

  async function runSubscriptionDiscover(loadMore = false) {
    if (loadMore && (state.subscriptionLoadingMore || !state.subscriptionHasMore)) return;
    const requestId = (state.subscriptionDiscoverRequestId || 0) + 1;
    state.subscriptionDiscoverRequestId = requestId;
    if (!loadMore) {
      state.subscriptionQuery = "";
      state.subscriptionLoading = true;
      state.subscriptionPage = 1;
      if (state.view === "subscriptions") render();
    } else {
      state.subscriptionLoadingMore = true;
    }
    const page = loadMore ? (Number(state.subscriptionPage) || 1) + 1 : 1;
    try {
      const data = await api("/api/subscriptions/discover", {
        method: "POST",
        body: {
          media_type: state.subscriptionMediaType || "all",
          genre: state.subscriptionGenre || "",
          country: state.subscriptionCountry || "",
          year: state.subscriptionYear || "",
          language: state.subscriptionLanguage || "",
          sort: state.subscriptionSort || "popularity",
          page,
        },
      });
      if (requestId !== state.subscriptionDiscoverRequestId) return;
      const rows = Array.isArray(data.results) ? data.results : [];
      if (loadMore) {
        const seen = new Set(state.subscriptionResults.map((item) => `${item.media_type}-${item.tmdb_id}`));
        state.subscriptionResults = state.subscriptionResults.concat(rows.filter((item) => !seen.has(`${item.media_type}-${item.tmdb_id}`)));
      } else {
        state.subscriptionResults = rows;
      }
      state.subscriptionPage = Number(data.page) || page;
      state.subscriptionHasMore = Boolean(data.has_more);
      state.subscriptionTotalAvailable = Number(data.total_available) || state.subscriptionResults.length;
      state.subscriptionSearched = true;
    } catch (error) {
      if (requestId !== state.subscriptionDiscoverRequestId) return;
      if (error.status !== 401) showToast(error.message || "影视筛选失败", "error");
      if (!loadMore) {
        state.subscriptionResults = [];
        state.subscriptionHasMore = false;
        state.subscriptionTotalAvailable = 0;
      }
    } finally {
      if (requestId !== state.subscriptionDiscoverRequestId) return;
      state.subscriptionLoading = false;
      state.subscriptionLoadingMore = false;
    }
    render();
  }

  async function loadInitialSubscriptionDiscover() {
    try {
      const discover = await api("/api/subscriptions/discover", {
        method: "POST",
        body: {
          media_type: state.subscriptionMediaType || "all",
          genre: state.subscriptionGenre || "",
          country: state.subscriptionCountry || "",
          year: state.subscriptionYear || "",
          language: state.subscriptionLanguage || "",
          sort: state.subscriptionSort || "popularity",
        },
      });
      if (state.view !== "subscriptions") return;
      state.subscriptionResults = Array.isArray(discover.results) ? discover.results : [];
      state.subscriptionPage = Number(discover.page) || 1;
      state.subscriptionHasMore = Boolean(discover.has_more);
      state.subscriptionTotalAvailable = Number(discover.total_available) || state.subscriptionResults.length;
      state.subscriptionSearched = true;
    } catch (error) {
      if (error.status === 401) return;
      state.subscriptionResults = [];
      state.subscriptionHasMore = false;
      state.subscriptionTotalAvailable = 0;
      if (state.view === "subscriptions") showToast(error.message || "影视发现加载失败", "error");
    } finally {
      state.subscriptionLoading = false;
      if (state.view === "subscriptions") render();
    }
  }

  async function applySubscriptionFilters(form) {
    if (!form) return;
    state.subscriptionSort = form.querySelector('select[name="sort"]')?.value || "popularity";
    await runSubscriptionDiscover();
  }

  async function saveSubscriptionSettings(form) {
    const errorEl = document.getElementById("subscription-settings-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    const providers = {};
    form.querySelectorAll(".subscription-provider-card").forEach((card) => {
      const name = card.dataset.providerName || "";
      if (!name) return;
      const provider = {
        enabled: Boolean(card.querySelector(".subscription-provider-enabled")?.checked),
      };
      card.querySelectorAll(".subscription-provider-input").forEach((input) => {
        const key = input.dataset.key || "";
        if (!key) return;
        provider[key] = input.type === "checkbox" ? Boolean(input.checked) : input.value.trim();
      });
      providers[name] = provider;
    });
    const browser = {};
    form.querySelectorAll(".subscription-browser-input").forEach((input) => {
      const key = input.dataset.browserKey || "";
      if (!key) return;
      browser[key] = input.type === "checkbox" ? Boolean(input.checked) : input.value.trim();
    });
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const data = await api("/api/subscriptions/settings", { method: "POST", body: { providers, browser } });
      state.subscriptionSettings = data;
      showToast("订阅源设置已保存", "success");
      render();
    } catch (error) {
      if (error.status === 401) return;
      const message = error.message || "订阅源设置保存失败";
      if (errorEl) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      } else {
        showToast(message, "error");
      }
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function checkSubscriptionBrowser(button) {
    if (button) setButtonBusy(button, true, "检测中…");
    try {
      const data = await api("/api/subscriptions/browser/check", { method: "POST", body: {} });
      state.subscriptionBrowserStatus = data;
      showToast(data.message || (data.available ? "检测到可用浏览器" : "未检测到浏览器"), data.available ? "success" : "warning");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "浏览器检测失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function refreshSubscriptionSettingsState() {
    try {
      const [settings, health, browserStatus] = await Promise.all([
        api("/api/subscriptions/settings"),
        api("/api/subscriptions/health"),
        api("/api/subscriptions/browser/status"),
      ]);
      state.subscriptionSettings = settings;
      state.sourceHealth = health;
      state.subscriptionBrowserDownload = browserStatus;
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "刷新订阅登录状态失败", "error");
    }
  }

  async function saveSourceCheckin(source, enabled, input) {
    if (input) input.disabled = true;
    try {
      state.sourceCheckins = await api("/api/subscriptions/checkin/config", {
        method: "POST",
        body: { source, enabled: Boolean(enabled) },
      });
      showToast(enabled ? "已启用每日签到" : "已关闭每日签到", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存签到设置失败", "error");
      if (input && document.body.contains(input)) input.disabled = false;
    }
  }

  async function saveSourceCheckinCron(source, cron, input) {
    if (!source || !cron) return;
    if (input) input.disabled = true;
    try {
      state.sourceCheckins = await api("/api/subscriptions/checkin/config", {
        method: "POST",
        body: { source, cron },
      });
      showToast("签到 Cron 已保存", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存签到 Cron 失败", "error");
      if (input && document.body.contains(input)) input.disabled = false;
    }
  }

  async function saveSourceHealth(source, payload, input) {
    if (!source) return;
    if (input) input.disabled = true;
    try {
      state.sourceHealth = await api("/api/subscriptions/health/config", {
        method: "POST",
        body: { source, ...payload },
      });
      if ("enabled" in payload) {
        showToast(payload.enabled ? "已开启定时自检" : "已关闭定时自检", "success");
      } else {
        showToast("自检 Cron 已保存", "success");
      }
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存来源自检失败", "error");
      if (input && document.body.contains(input)) input.disabled = false;
    }
  }

  async function setSourceCheckinMode(source, mode, button) {
    if (!source || !mode) return;
    if (button) button.disabled = true;
    try {
      state.sourceCheckins = await api("/api/subscriptions/checkin/config", {
        method: "POST",
        body: { source, mode },
      });
      showToast(mode === "gamble" ? "已切换为赌狗签到" : "已切换为正常签到", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存签到方式失败", "error");
      if (button && document.body.contains(button)) button.disabled = false;
    }
  }

  async function runSourceCheckin(source, button) {
    if (!source) return;
    if (button) setButtonBusy(button, true, "签到中…");
    try {
      const data = await api("/api/subscriptions/checkin/run", {
        method: "POST",
        body: { source },
        timeoutMs: 180000,
      });
      try {
        state.sourceCheckins = await api("/api/subscriptions/checkins");
      } catch (error) {
        /* keep the operation result */
      }
      showToast(data.message || (data.ok ? "签到成功" : "签到失败"), data.ok ? "success" : "error");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "签到失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function testSubscriptionSource(button) {
    const form = button.closest("#subscription-settings-form");
    const card = form?.querySelector(".subscription-provider-card");
    const name = card?.dataset.providerName || "";
    if (!form || !name) return;
    const fields = {};
    card.querySelectorAll(".subscription-provider-input").forEach((input) => {
      const key = input.dataset.key || "";
      if (!key) return;
      fields[key] = input.type === "checkbox" ? Boolean(input.checked) : input.value.trim();
    });
    rememberProviderFields(name, fields);
    if (button) setButtonBusy(button, true, "登录中…");
    try {
      const data = await api("/api/subscriptions/providers/test", {
        method: "POST",
        body: { name, fields, browser: {} },
        timeoutMs: 45000,
      });
      if (data.need_captcha && data.captcha) {
        state.subscriptionCaptcha = { ...data.captcha, points: [], message: data.message || "" };
        render();
        return;
      }
      state.subscriptionCaptcha = null;
      if (data.ok) {
        state.loginDirtyProviders.delete(name);
        await refreshSubscriptionSettingsState();
      }
      showToast(data.message || (data.ok ? "登录成功" : "登录失败"), data.ok ? "success" : "error");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "登录失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function handleGuanyingCaptchaClick(event, overlay) {
    const captcha = state.subscriptionCaptcha;
    if (!captcha) return;
    const textImages = Array.isArray(captcha.text_images) ? captcha.text_images : [];
    const needed = Number(captcha.count) || String(captcha.text || "").length || textImages.length;
    if (!needed) return;
    const points = Array.isArray(captcha.points) ? captcha.points : [];
    if (points.length >= needed) return;
    let clientX = Number(event.clientX);
    let clientY = Number(event.clientY);
    if (!Number.isFinite(clientX) || !Number.isFinite(clientY)) {
      const touch =
        (event.changedTouches && event.changedTouches[0]) ||
        (event.touches && event.touches[0]);
      if (touch) {
        clientX = Number(touch.clientX);
        clientY = Number(touch.clientY);
      }
    }
    if (!Number.isFinite(clientX) || !Number.isFinite(clientY)) return;
    const rect = overlay.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    // The overlay uses viewBox="0 0 350 200" with preserveAspectRatio="none".
    // Convert directly from the displayed rectangle to avoid SVG CTM differences
    // when the modal is scaled by browser zoom or device pixel ratio.
    let x = ((clientX - rect.left) / rect.width) * 350;
    let y = ((clientY - rect.top) / rect.height) * 200;
    if (x < -1 || y < -1 || x > 351 || y > 201) {
      state.subscriptionCaptcha = { ...captcha, message: "请在验证码图片内部点击" };
      render();
      return;
    }
    x = Math.max(0, Math.min(350, Math.round(x)));
    y = Math.max(0, Math.min(200, Math.round(y)));
    state.subscriptionCaptcha = { ...captcha, points: [...points, [x, y]], message: "" };
    const markerLayer = overlay.querySelector(".guanying-captcha-markers");
    if (markerLayer) markerLayer.innerHTML = subscriptionCaptchaDotsSvg(state.subscriptionCaptcha.points);
    const box = overlay.closest(".subscription-captcha-box");
    const countEl = box?.querySelector(".subscription-captcha-head small");
    if (countEl) countEl.textContent = `已点击 ${state.subscriptionCaptcha.points.length}/${needed}`;
    const verifyButton = box?.querySelector('[data-action="guanying-captcha-verify"]');
    if (verifyButton) verifyButton.disabled = state.subscriptionCaptcha.points.length < needed;
  }

  async function verifyGuanyingCaptcha(button) {
    const captcha = state.subscriptionCaptcha;
    if (!captcha || !captcha.id) return;
    if (button) setButtonBusy(button, true, "验证中…");
    try {
      const data = await api("/api/subscriptions/guanying/captcha/verify", {
        method: "POST",
        body: {
          captcha_id: captcha.id,
          points: captcha.points || [],
          code: document.getElementById("mukaku-captcha-code")?.value.trim() || "",
        },
        timeoutMs: 45000,
      });
      if (data.ok) {
        state.subscriptionCaptcha = null;
        state.loginDirtyProviders.clear();
        await refreshSubscriptionSettingsState();
        showToast(data.message || "观影账号登录通过", "success");
        render();
        return;
      }
      if (data.need_captcha) {
        const failedCaptchaId = captcha.id;
        state.subscriptionCaptcha = data.captcha
          ? { ...data.captcha, points: [], message: data.message || "验证码校验未通过" }
          : { ...captcha, points: [], message: data.message || "验证码校验未通过" };
        window.setTimeout(() => {
          if (state.subscriptionCaptcha?.id === failedCaptchaId) {
            refreshGuanyingCaptcha();
          }
        }, 900);
      } else {
        state.subscriptionCaptcha = null;
      }
      renderModal();
      showToast(data.message || "验证码校验未通过", "error");
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "验证码校验失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function refreshGuanyingCaptcha(button) {
    const captcha = state.subscriptionCaptcha;
    if (!captcha) return;
    if (button) setButtonBusy(button, true, "获取中…");
    try {
      const data = await api("/api/subscriptions/guanying/captcha", {
        method: "POST",
        body: { captcha_id: captcha.id || "" },
        timeoutMs: 45000,
      });
      if (data.need_captcha && data.captcha) {
        state.subscriptionCaptcha = { ...data.captcha, points: [], message: data.message || "" };
        renderModal();
      } else if (data.ok) {
        state.subscriptionCaptcha = null;
        state.loginDirtyProviders.clear();
        await refreshSubscriptionSettingsState();
        showToast(data.message || "观影账号登录通过", "success");
        render();
      } else {
        state.subscriptionCaptcha = null;
        showToast(data.message || "获取验证码失败", "error");
        renderModal();
      }
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "获取验证码失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function scheduleSubscriptionBrowserPoll(delay = 1500) {
    window.clearTimeout(window.__subscriptionBrowserTimer);
    const download = state.subscriptionBrowserDownload;
    if (!download || !["downloading", "verifying", "extracting"].includes(download.state)) return;
    window.__subscriptionBrowserTimer = window.setTimeout(async () => {
      try {
        const data = await api("/api/subscriptions/browser/status");
        state.subscriptionBrowserDownload = data;
        if (state.view === "subscriptions" && state.subscriptionTab === "sources") render();
        if (data.state === "ready") {
          const settings = await api("/api/subscriptions/settings");
          state.subscriptionSettings = settings;
          showToast(data.message || "内置浏览器下载完成", "success");
          if (state.view === "subscriptions" && state.subscriptionTab === "sources") render();
        } else if (data.state === "error" || data.state === "unsupported") {
          showToast(data.message || "内置浏览器下载失败", "error");
        } else {
          scheduleSubscriptionBrowserPoll();
        }
      } catch (error) {
        if (error.status !== 401) scheduleSubscriptionBrowserPoll(2500);
      }
    }, delay);
  }

  async function downloadSubscriptionBrowser(button) {
    if (button) setButtonBusy(button, true, "准备下载…");
    try {
      const data = await api("/api/subscriptions/browser/download", { method: "POST", body: {} });
      state.subscriptionBrowserDownload = data;
      state.subscriptionBrowserStatus = null;
      showToast(data.message || "已开始下载内置浏览器", data.state === "ready" ? "success" : "success");
      render();
      scheduleSubscriptionBrowserPoll();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "内置浏览器下载启动失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function runSubscriptionSearch(query, mediaType, button = null) {
    const errorEl = document.getElementById("subscription-search-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!query) {
      if (errorEl) {
        errorEl.textContent = "请输入要搜索的影视名称或 TMDB ID";
        errorEl.hidden = false;
      }
      return;
    }
    state.subscriptionQuery = query;
    state.subscriptionMediaType = mediaType;
    if (button) setButtonBusy(button, true, "搜索中…");
    try {
      const data = await api("/api/subscriptions/search", {
        method: "POST",
        body: { query, media_type: mediaType },
      });
      state.subscriptionResults = Array.isArray(data.results) ? data.results : [];
      state.subscriptionHasMore = false;
      state.subscriptionTotalAvailable = state.subscriptionResults.length;
      state.subscriptionSearched = true;
      state.subscriptionHeroIndex = 0;
      render();
    } catch (error) {
      if (error.status !== 401) {
        if (errorEl) {
          errorEl.textContent = error.message || "搜索失败";
          errorEl.hidden = false;
        } else {
          showToast(error.message || "搜索失败", "error");
        }
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  async function searchSubscriptions(form) {
    const queryInput = form.querySelector("#subscription-query");
    const query = queryInput ? queryInput.value.trim() : "";
    const mediaType = ["all", "movie", "tv"].includes(state.subscriptionMediaType)
      ? state.subscriptionMediaType
      : "all";
    const button = form.querySelector('button[type="submit"]');
    await runSubscriptionSearch(query, mediaType, button);
  }

  async function addSubscription(button) {
    const index = Number(button.dataset.index);
    const source = button.dataset.source === "trending" ? "trending" : "results";
    const pool = source === "trending"
      ? state.subscriptionTrending?.items || []
      : Array.isArray(state.subscriptionResults)
        ? state.subscriptionResults
        : [];
    const item = pool[index];
    if (!item) return;
    setButtonBusy(button, true, "订阅中…");
    try {
      const data = await api("/api/subscriptions/add", {
        method: "POST",
        body: item,
      });
      state.subscriptions = data;
      showToast(data.already_subscribed ? "这部影视已经在订阅列表中" : "已添加到影视订阅", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "订阅失败", "error");
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function stopSubscriptionHero() {
    if (state.subscriptionHeroTimer) {
      window.clearTimeout(state.subscriptionHeroTimer);
      state.subscriptionHeroTimer = null;
    }
  }

  function scheduleSubscriptionHero() {
    stopSubscriptionHero();
    if (state.view !== "subscriptions" || state.subscriptionSearched) return;
    const count = Array.isArray(state.subscriptionTrending?.items)
      ? Math.min(6, state.subscriptionTrending.items.length)
      : 0;
    if (count <= 1) return;
    state.subscriptionHeroTimer = window.setTimeout(() => {
      if (state.view !== "subscriptions" || state.subscriptionSearched) return;
      state.subscriptionHeroIndex = ((Number(state.subscriptionHeroIndex) || 0) + 1) % count;
      render();
    }, 7000);
  }

  async function removeSubscription(button) {
    const id = button.dataset.id || "";
    if (!id) return;
    setButtonBusy(button, true, "取消中…");
    try {
      const data = await api("/api/subscriptions/remove", {
        method: "POST",
        body: { id },
      });
      state.subscriptions = data;
      showToast("已取消订阅", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "取消订阅失败", "error");
      if (document.body.contains(button)) setButtonBusy(button, false);
    }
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
        <span class="help">修改来源路径、本地媒体目录或后缀并失焦自动保存后，需要重新执行一次全量同步；定时增量同步会在全量同步成功后可用。</span>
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
    const isAliyun = modal.kind === "aliyun";
    const loading = Boolean(modal.loading);
    const subtitle = isP115
      ? "点击文件夹进入子目录，选择当前目录作为设置值"
      : isAliyun
        ? "点击文件夹进入子目录，选择当前阿里云盘目录作为默认目录"
        : "显示容器内全部本地目录；可浏览根目录、媒体目录和配置目录";
    const browserTitle = isP115 ? "浏览 115 目录" : isAliyun ? "浏览阿里云盘目录" : "浏览本地媒体目录";
    const browserEyebrow = isP115 ? "115 DIRECTORIES" : isAliyun ? "ALIYUN DRIVE DIRECTORIES" : "LOCAL DIRECTORIES";
    return `<div class="modal modal-lg dir-browser-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
      ${modalHeader(browserEyebrow, browserTitle, subtitle)}
      <div class="modal-body">
        <div class="dir-current"><span>${isP115 ? "当前目录" : isAliyun ? "当前阿里云盘目录" : "当前目录（容器内）"}</span><code>${esc(modal.path || "/")}</code></div>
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
    const kind = ["p115", "aliyun"].includes(button.dataset.kind)
      ? button.dataset.kind
      : "local";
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
let sourceCronPreviewTimer = null;
let sourceHealthCronPreviewTimer = null;
let subscriptionCronPreviewTimer = null;
const yamlAnalysisTimers = {};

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

  function cronNextRunsLinesHtml(runs) {
    if (!Array.isArray(runs) || !runs.length) {
      return '<span class="cron-next-lines-empty">填写 Cron 后显示未来 5 次运行时间</span>';
    }
    return runs
      .map((run) => {
        const time = formatDateTime(run);
        if (time === "—") return "";
        return `<span class="cron-next-lines-item">${esc(time)}</span>`;
      })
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
      list.innerHTML = cronNextRunsLinesHtml([]);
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

  async function refreshSubscriptionCronPreview() {
    const input = document.getElementById("subscription-check-cron");
    const list = document.getElementById(
      "subscription-check-cron-next-list"
    );
    const errorEl = document.getElementById(
      "subscription-check-cron-error"
    );
    if (!input || !list) return;
    const expression = input.value.trim();
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!expression) {
      list.innerHTML = cronNextRunsLinesHtml([]);
      return;
    }
    try {
      const data = await api(
        `/api/sync/cron/preview?expression=${encodeURIComponent(expression)}`
      );
      const current = document.getElementById("subscription-check-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsLinesHtml(data.next_runs || []);
    } catch (error) {
      const current = document.getElementById("subscription-check-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsLinesHtml([]);
      if (errorEl) {
        errorEl.textContent = error.message || "Cron 表达式格式有误";
        errorEl.hidden = false;
      }
    }
  }

  async function refreshSourceCronPreview() {
    const input = document.getElementById("source-checkin-cron");
    const list = document.getElementById("source-checkin-cron-next-list");
    const errorEl = document.getElementById("source-checkin-cron-error");
    if (!input || !list) return;
    const expression = input.value.trim();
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
      const current = document.getElementById("source-checkin-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsLinesHtml(data.next_runs || []);
    } catch (error) {
      const current = document.getElementById("source-checkin-cron");
      if (!current || current.value.trim() !== expression) return;
      list.innerHTML = cronNextRunsLinesHtml([]);
      if (errorEl) {
        errorEl.textContent = error.message || "Cron 表达式格式有误";
        errorEl.hidden = false;
      }
    }
  }

  async function refreshSourceHealthCronPreview() {
    const input = document.getElementById("source-health-cron");
    const nextEl = document.getElementById("source-health-next");
    const errorEl = document.getElementById("source-health-cron-error");
    if (!input) return;
    const expression = input.value.trim();
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    if (!expression) {
      if (nextEl) nextEl.textContent = "下次：—";
      return;
    }
    try {
      const data = await api(
        `/api/sync/cron/preview?expression=${encodeURIComponent(expression)}`
      );
      const current = document.getElementById("source-health-cron");
      if (!current || current.value.trim() !== expression) return;
      const next = Array.isArray(data.next_runs) ? data.next_runs[0] : "";
      if (nextEl) nextEl.textContent = "下次：" + (next ? formatDateTime(next) : "—");
    } catch (error) {
      const current = document.getElementById("source-health-cron");
      if (!current || current.value.trim() !== expression) return;
      if (nextEl) nextEl.textContent = "下次：—";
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

  function embyLibrariesHtml() {
    const data = state.embyLibraries;
    if (!data) return "";
    const last = data.last_run || {};
    const results = new Map(
      (Array.isArray(last.results) ? last.results : []).map((item) => [item.name, item])
    );
    const categories = Array.isArray(data.categories) ? data.categories : [];
    const statusLabels = {
      created: "已创建",
      existing: "已存在",
      missing_path: "目录不存在",
      duplicate: "名称重复",
      failed: "失败",
    };
    const rows = categories
      .map((item) => {
        const result = results.get(item.name);
        const status = result
          ? statusLabels[result.status] || result.status
          : item.duplicate
            ? "名称重复"
            : item.exists
              ? "目录已存在"
              : "目录不存在";
        const typeLabel = item.media_type === "tv" ? "剧集" : item.media_type === "adult" ? "小姐姐" : "电影";
        return `<div class="mini-item">
          <span class="mini-icon">${icon("folder", 18)}</span>
          <div class="mini-main">
            <div class="mini-title"><strong>${esc(item.name)}</strong><span class="badge badge-muted">${esc(status)}</span></div>
            <div class="mini-sub">${esc(typeLabel)} · ${esc(item.category)}${result?.message ? " · " + esc(result.message) : ""}</div>
            <div class="mini-sub"><code>${esc(item.path)}</code></div>
          </div>
        </div>`;
      })
      .join("");
    const lastSummary = last.generated_at
      ? `最近生成：新建 ${esc(last.created || 0)}，已存在 ${esc(last.existing || 0)}，跳过 ${esc(last.skipped || 0)}，失败 ${esc(last.failed || 0)}`
      : "尚未从项目生成 Emby 媒体库。";
    return `<section class="panel settings-card settings-card-wide">
      <div class="card-title-row">
        <div class="card-title"><span class="card-title-icon">${icon("server", 19)}</span><div><h2>Emby 媒体库生成</h2><p>按二级分类名称创建 Emby 媒体库；新库使用 Emby 自带刮削，默认只启用 TMDB，元数据与图片语言为中文。</p></div></div>
      </div>
      ${data.configured ? "" : `<div class="inline-note spaced">${icon("info", 15)}<span>请先在 <a href="#/settings">设置 → Emby</a> 中填写服务器地址和 API Key。</span></div>`}
      <div class="inline-note">${icon("info", 15)}<span>刮削源：<code>TheMovieDb</code>（只启用 TMDB）；语言：<code>zh</code>；国家：<code>CN</code>。同名媒体库会跳过，已有媒体库保持原样。</span></div>
      <div class="field">
        <label for="emby-media-root">Emby 可访问的媒体根目录</label>
        <input id="emby-media-root" type="text" value="${esc(data.media_root || last.media_root || "")}" placeholder="/media" spellcheck="false" autocomplete="off">
        <span class="help">这是 Emby 服务器中看到的路径。例如 Emby 容器内映射为 <code>/media</code>，则保持默认；如路径不同，请填写 Emby 实际可见的媒体根目录。</span>
      </div>
      <div class="form-actions">
        <button class="btn btn-primary" type="button" data-action="generate-emby-libraries" ${data.configured ? "" : "disabled"}>${icon("server", 16)}一键生成 Emby 媒体库</button>
      </div>
      <p class="help">${esc(lastSummary)}</p>
      <div class="mini-list">${rows || `<p class="help">当前二级分类 YAML 中没有分类。</p>`}</div>
    </section>`;
  }

  async function generateEmbyLibraries(button) {
    const input = document.getElementById("emby-media-root");
    const mediaRoot = input ? input.value.trim() : "";
    if (!mediaRoot) {
      showToast("请填写 Emby 可访问的媒体根目录", "warning");
      return;
    }
    if (button) setButtonBusy(button, true, "生成中…");
    try {
      const result = await api("/api/emby/libraries/generate", {
        method: "POST",
        body: { media_root: mediaRoot },
      });
      state.embyLibraries = result;
      const last = result.last_run || {};
      showToast(
        `Emby 媒体库生成完成：新建 ${last.created || 0}，已存在 ${last.existing || 0}，失败 ${last.failed || 0}`,
        last.failed ? "warning" : "success"
      );
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function scraperViewHtml() {
    const data = state.scraper;
    if (!data) return loadingPanelHtml("正在读取刮削状态…");
    const running = Boolean(data.running);
    const progress = data.progress || {};
    const options = data.options || {};
    const checked = (key, fallback) =>
      options[key] === undefined ? fallback : Boolean(options[key]);
    const disabled = running ? "disabled" : "";
    const progressHtml = running || data.error
      ? `<section class="panel settings-card settings-card-wide">
          <div class="card-title-row">
            <div class="card-title"><span class="card-title-icon">${icon("sparkles", 19)}</span><div><h2>${running ? "刮削进行中" : "最近一次刮削失败"}</h2><p>${running ? "后台正在匹配 TMDB 并写入媒体目录，可离开本页稍后回来查看" : esc(data.error || "请查看日志")}</p></div></div>
          </div>
          <div class="mini-list">
            <div class="mini-item"><span class="mini-icon">${icon("search", 18)}</span><div class="mini-main"><div class="mini-title"><strong>扫描进度</strong></div><div class="mini-sub">已扫描 ${esc(progress.scanned || 0)} / ${esc(progress.total || 0)}，发现 ${esc(progress.found || 0)} 个视频</div></div></div>
            <div class="mini-item"><span class="mini-icon">${icon("check", 18)}</span><div class="mini-main"><div class="mini-title"><strong>处理结果</strong></div><div class="mini-sub">完成 ${esc(progress.scraped || 0)}，跳过 ${esc(progress.skipped || 0)}，失败 ${esc(progress.failed || 0)}</div></div></div>
            ${progress.current ? `<div class="mini-item"><span class="mini-icon">${icon("film", 18)}</span><div class="mini-main"><div class="mini-title"><strong>当前文件</strong></div><div class="mini-sub">${esc(progress.current)}</div></div></div>` : ""}
          </div>
        </section>`
      : "";
    const mediaDir = data.media_dir || data.default_dir || "/media/Sync";
    const segmentHtml = (field, current, trueLabel, falseLabel) => `<div class="scraper-segment" data-segment="${field}">
      <button class="scraper-segment-btn ${current ? "active" : ""}" type="button" data-action="scraper-option" data-field="${field}" data-value="true" ${disabled}>${trueLabel}</button>
      <button class="scraper-segment-btn ${!current ? "active" : ""}" type="button" data-action="scraper-option" data-field="${field}" data-value="false" ${disabled}>${falseLabel}</button>
      <input type="checkbox" name="${field}" ${current ? "checked" : ""} hidden ${disabled}>
    </div>`;
    const projectContent = `
      <div class="scraper-layout">
        <section class="panel settings-card scraper-panel">
          <div class="scraper-card-head">
            <h2>刮削内容</h2>
            <p>按 TMDB 生成标准 NFO 与海报，写入当前本地媒体目录，不需要设置媒体库。</p>
          </div>
          ${data.tmdb_configured ? "" : `<div class="inline-note spaced">${icon("info", 15)}<span>请先在 <a href="#/settings">设置 → TMDB</a> 中填写 API Key，刮削才能匹配影视信息。</span></div>`}
          <div id="scraper-form" class="form-stack">
            <input type="hidden" id="scraper-media-dir" name="media_dir" value="${esc(mediaDir)}">
            <div class="scraper-option-row scraper-auto-row">
              <div class="scraper-option-copy"><strong>自动刮削</strong><small>${data.enabled ? "已启用：媒体同步完成并通知 Emby 后自动刮削" : "已关闭：打开开关后自动刮削"}</small></div>
              <label class="scraper-auto-switch" title="${data.enabled ? "关闭自动刮削" : "启用自动刮削"}">
                <input id="scraper-enabled-toggle" type="checkbox" ${data.enabled ? "checked" : ""} ${disabled}>
                <span class="switch" aria-hidden="true"></span>
              </label>
            </div>
            <div class="scraper-option-row scraper-upload-toggle-row">
              <div class="scraper-option-copy"><strong>刮削后上传到 115 网盘</strong><small>${options.upload_to_115 ? "已启用：刮削生成的 NFO 与图片按相对路径上传到当前 115 媒体库目录" : "已关闭：刮削完成后只保留在本地媒体目录"}${data.upload_available === false ? " · 请先登录 115 网盘" : ""}</small></div>
              <label class="scraper-auto-switch" title="${options.upload_to_115 ? "关闭刮削后上传" : "启用刮削后上传"}">
                <input id="scraper-upload-toggle" type="checkbox" ${options.upload_to_115 ? "checked" : ""} ${disabled}>
                <span class="switch" aria-hidden="true"></span>
              </label>
            </div>
            <div class="scraper-option-row">
              <div class="scraper-option-copy"><strong>NFO 元数据</strong><small>写入片名、年份、TMDB 编号、简介、类型、演员和评分。</small></div>
              ${segmentHtml("write_nfo", checked("write_nfo", true), "生成", "跳过")}
            </div>
            <div class="scraper-option-row">
              <div class="scraper-option-copy"><strong>图片海报</strong><small>保存 poster.jpg 与 fanart.jpg，图片来自 TMDB。</small></div>
              ${segmentHtml("download_images", checked("download_images", true), "生成", "跳过")}
            </div>
            <div class="scraper-option-row">
              <div class="scraper-option-copy"><strong>覆盖模式</strong><small>只补缺失时跳过已有文件；强制覆盖会重写已有 NFO 和图片。</small></div>
              ${segmentHtml("overwrite", checked("overwrite", true), "强制覆盖", "只补缺失")}
            </div>
          </div>
        </section>
        <section class="panel settings-card scraper-panel scraper-destination-panel">
          <div class="scraper-card-head">
            <h2>去向与注意事项</h2>
            <p>刮削结果直接写入当前本地媒体目录，不读取 Emby 媒体库配置。</p>
          </div>
          <div class="scraper-destination-list">
            <div class="scraper-destination-row">
              <span class="scraper-destination-icon">${icon("folder", 18)}</span>
              <div><small>写到本地</small><code>${esc(mediaDir)}</code></div>
            </div>
            <div class="scraper-destination-row">
              <span class="scraper-destination-icon">${icon("sparkles", 18)}</span>
              <div><small>元数据来源</small><strong>TMDB / MetaTube</strong></div>
            </div>
            <div class="scraper-destination-row">
              <span class="scraper-destination-icon">${icon("film", 18)}</span>
              <div><small>生成文件</small><strong>NFO、海报、背景图</strong></div>
            </div>
          </div>
          <div class="scraper-notes">
            <p>${icon("info", 15)}电影与剧集使用 TMDB 生成 NFO、poster.jpg / fanart.jpg；成人内容使用 MetaTube 元数据。</p>
            <p>只处理本地媒体目录中已存在的视频或 STRM 文件；媒体同步输出目录修改后，这里会自动使用新目录。</p>
            <p>已有文件是否覆盖由左侧「覆盖模式」决定；强制覆盖会替换已有 NFO 和图片。</p>
          </div>
        </section>
      </div>
      ${progressHtml}`;
    return `<div class="settings-page">${projectContent}${embyMediaPanelHtml()}${embyLibrariesHtml()}</div>`;
  }

  function watchScraper() {
    window.clearTimeout(state.scraperTimer);
    state.scraperTimer = window.setTimeout(async () => {
      if (state.view !== "scraper") return;
      try {
        const data = await api("/api/scraper");
        state.scraper = data;
        if (data.running) {
          render();
          watchScraper();
        } else {
          render();
          if (data.last_run?.finished_at && !data.error) {
            const upload = data.last_run?.upload;
            const message = upload
              ? `影视刮削已完成，115 上传成功 ${upload.uploaded || 0} / ${upload.total || 0}`
              : "影视刮削已完成";
            showToast(message, data.last_run.failed || upload?.failed ? "warning" : "success");
          }
        }
      } catch (error) {
        if (error.status !== 401) showToast(error.message, "error");
      }
    }, 1500);
  }

  function scraperFormOptions(form) {
    if (!form) return {};
    const field = (name) => form.querySelector(`[name="${name}"]`);
    return {
      overwrite: Boolean(field("overwrite")?.checked),
      write_nfo: Boolean(field("write_nfo")?.checked),
      download_images: Boolean(field("download_images")?.checked),
      upload_to_115: Boolean(field("upload_to_115")?.checked),
    };
  }

  async function saveScraperOptions(form, enabled = null, button = null, notify = false) {
    if (!form) return;
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const data = await api("/api/scraper/config", {
        method: "POST",
        body: {
          enabled: enabled === null ? Boolean(state.scraper?.enabled) : Boolean(enabled),
          options: scraperFormOptions(form),
        },
      });
      state.scraper = data;
      if (notify) {
        showToast(enabled ? "已启用自动刮削" : "已关闭自动刮削", "success");
        render();
      }
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "保存刮削设置失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function toggleScraperEnabled(button) {
    const form = document.getElementById("scraper-form");
    if (!form) return;
    await saveScraperOptions(form, !Boolean(state.scraper?.enabled), button);
  }

  async function startScraperRun(form, button) {
    if (!form) return;
    const mediaDir = form.elements.media_dir.value.trim();
    if (!mediaDir) {
      showToast("请填写媒体目录", "warning");
      return;
    }
    if (button) setButtonBusy(button, true, "启动中…");
    try {
      const data = await api("/api/scraper/run", {
        method: "POST",
        body: {
          media_dir: mediaDir,
          limit: 0,
          overwrite: form.elements.overwrite.checked,
          write_nfo: form.elements.write_nfo.checked,
          download_images: form.elements.download_images.checked,
          upload_to_115: Boolean(form.elements.upload_to_115?.checked),
        },
      });
      state.scraper = data;
      showToast("影视刮削已开始", "info");
      render();
      watchScraper();
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function loadEmbyMediaInfo(showFeedback = false) {
    if (state.embyMediaLoading) return;
    state.embyMediaLoading = true;
    try {
      const data = await api("/api/emby/media-info", { timeoutMs: 90000 });
      state.embyMedia = data;
      if (showFeedback) {
        showToast(
          data.configured === false ? "尚未配置 Emby 连接" : `Emby 检测完成：${data.missing_total || 0} 项信息缺失`,
          data.configured === false ? "warning" : "success"
        );
      }
    } catch (error) {
      if (error.status === 401) return;
      state.embyMedia = { configured: true, error: error.message || "读取 Emby 媒体信息失败" };
      if (showFeedback) showToast(error.message || "读取 Emby 媒体信息失败", "error");
    } finally {
      state.embyMediaLoading = false;
      if (state.view === "scraper") render();
    }
  }

  async function completeEmbyMedia(button, action) {
    if (!action) return;
    if (button) setButtonBusy(button, true, action === "fill_missing" ? "提交补全中…" : "刷新中…");
    try {
      const data = await api("/api/emby/media-info/complete", {
        method: "POST",
        body: { action },
        timeoutMs: 180000,
      });
      showToast(data.message || "Emby 操作已提交", data.ok ? "success" : "warning");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
      if (state.view === "scraper") {
        window.setTimeout(() => loadEmbyMediaInfo(false), action === "fill_missing" ? 2500 : 1500);
      }
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "Emby 操作失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  function embyMediaPanelHtml() {
    const media = state.embyMedia;
    const loading = state.embyMediaLoading;
    const header = `<div class="card-title-row">
      <div class="card-title"><span class="card-title-icon">${icon("server", 19)}</span><div><h2>Emby 媒体信息与补全</h2><p>${loading ? "正在读取 Emby 媒体库信息…" : "查看 Emby 媒体统计和信息完整度，补全缺失的元数据与图片"}</p></div></div>
      ${media && media.configured !== false && !media.error ? `<button class="btn btn-secondary btn-sm" type="button" data-action="emby-media-reload" ${loading ? "disabled" : ""}>${loading ? '<span class="spinner"></span>检测中…' : `${icon("refresh", 14)}重新检测`}</button>` : ""}
    </div>`;
    if (!media) {
      return `<section class="panel settings-card settings-card-wide emby-media-panel">${header}<div class="loading-panel compact"><span class="spinner"></span><p>正在读取 Emby 媒体信息…</p></div></section>`;
    }
    if (media.configured === false) {
      return `<section class="panel settings-card settings-card-wide emby-media-panel">${header}<div class="inline-note">${icon("info", 15)}<span>${esc(media.message || "尚未配置 Emby，请先填写服务器地址和 API Key。")} <a href="#/settings">前往核心设置 → Emby</a></span></div></section>`;
    }
    if (media.error) {
      return `<section class="panel settings-card settings-card-wide emby-media-panel">${header}<div class="form-error">${esc(media.error)}</div><div class="form-actions"><button class="btn btn-secondary" type="button" data-action="emby-media-reload">${icon("refresh", 14)}重试检测</button></div></section>`;
    }
    const counts = media.counts || {};
    const server = media.server || {};
    const libraries = Array.isArray(media.libraries) ? media.libraries : [];
    const missingItems = Array.isArray(media.missing_items) ? media.missing_items : [];
    const missingTotal = Number(media.missing_total) || 0;
    const stats = [
      ["电影", counts.movies || 0],
      ["剧集", counts.series || 0],
      ["单集", counts.episodes || 0],
      ["已检测项目", Number(media.scanned_items) || 0],
      ["信息完整", Number(media.complete_items) || 0],
      ["信息缺失", missingTotal],
    ];
    const statsHtml = stats.map(([label, value]) => `<div class="emby-media-stat"><strong>${esc(value)}</strong><span>${esc(label)}</span></div>`).join("");
    const missingHtml = missingItems.length
      ? missingItems.map((item) => {
          const typeLabel = item.type === "Series" ? "剧集" : "电影";
          const badges = (Array.isArray(item.missing) ? item.missing : []).map((label) => `<span class="emby-missing-badge">${esc(label)}</span>`).join("");
          return `<div class="mini-item">
            <span class="mini-icon">${icon("film", 18)}</span>
            <div class="mini-main">
              <div class="mini-title"><strong>${esc(item.name || "未命名项目")}</strong>${badges}</div>
              <div class="mini-sub">${esc(typeLabel)}${item.year ? ` · ${esc(item.year)}` : ""}${item.path ? ` · ${esc(item.path)}` : ""}</div>
            </div>
          </div>`;
        }).join("")
      : `<div class="emby-media-complete">${icon("check", 16)}<span>Emby 中已检测到的影视元数据与图片完整。</span></div>`;
    const limitedNote = media.scan_limited
      ? `<div class="inline-note">${icon("info", 15)}<span>Emby 共 ${esc(media.total_items || 0)} 个项目，本次检测了 ${esc(media.scanned_items || 0)} 个；补全时会继续检测和处理。</span></div>`
      : "";
    const serverLine = [server.name, server.version ? `版本 ${server.version}` : ""].filter(Boolean).join(" · ");
    return `<section class="panel settings-card settings-card-wide emby-media-panel">
      ${header}
      <div class="emby-media-server">${serverLine ? `<span>${esc(serverLine)}</span>` : ""}<span>${libraries.length} 个媒体库</span>${loading ? `<span class="emby-media-status"><span class="spinner"></span>检测中…</span>` : ""}</div>
      <div class="emby-media-stats">${statsHtml}</div>
      ${limitedNote}
      <div class="emby-media-subhead"><strong>信息缺失项目</strong><span>${missingTotal ? `共 ${missingTotal} 项${missingItems.length < missingTotal ? `，显示前 ${missingItems.length} 项` : ""}` : "无"}</span></div>
      <div class="mini-list emby-media-missing">${missingHtml}</div>
      <div class="emby-media-actions">
        <button class="btn btn-primary" type="button" data-action="emby-media-complete" ${missingTotal && !loading ? "" : "disabled"}>${icon("sparkles", 16)}补全缺失信息${missingTotal ? `（${missingTotal}）` : ""}</button>
        <button class="btn btn-secondary" type="button" data-action="emby-media-refresh" ${loading ? "disabled" : ""}>${icon("refresh", 16)}刷新 Emby 媒体库</button>
      </div>
      <p class="help">补全只刷新缺失的元数据和图片，保留 Emby 中已有的信息与图片；批量补全会在后台执行，可能需要稍后重新检测。</p>
    </section>`;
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
      : "直接读取 115 网盘的生活操作日志，按设置的来源路径生成 STRM 与媒体文件；媒体同步统一通过 115 网盘完成。";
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
            <span class="help">快捷方式只会填入 Cron 表达式，离开定时设置区域后自动保存生效。</span>
            ${
              config.saved
                ? ""
                : `<div class="inline-note spaced">${icon("info", 15)}<span>请先在「全量同步」页签保存同步设置，并完成一次全量同步。</span></div>`
            }
            <div class="sync-form-actions">
              <button class="btn btn-primary" type="button" data-action="save-sync-cron" ${running || !config.saved ? "disabled" : ""}>${icon("save", 16)}保存定时设置</button>
              <button class="btn btn-secondary" type="button" data-action="start-sync-run" data-mode="incremental" ${running || !config.saved || !p115Ready || !data.state?.full_ok_at ? "disabled" : ""}>${icon("play", 16)}开始增量同步</button>
            </div>
          </div>
        </section>`
      : `<section class="panel sync-config-panel sync-single-panel">
          <div class="sync-panel-heading">
            <div><span class="eyebrow">FULL SYNC</span><h3>115 网盘同步设置</h3><p>保存后直接读取 115 网盘生活日志并生成 STRM 文件；全量同步和增量同步就是媒体库的生成方式。</p></div>
          </div>
          ${syncConfigFormHtml(config, { running, p115Ready })}
        </section>`;
    return `<div class="sync-tabbar" role="tablist" aria-label="媒体同步模式">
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
        <form id="metatube-form" class="form-stack" novalidate>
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
            <button class="btn btn-secondary" type="button" data-action="test-metatube">${icon("pulse", 16)}测试连接</button>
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
            <span class="help">用于播放网关模式与 115 媒体同步生成的 STRM；直链模式仍使用媒体同步配置的媒体源地址。留空时根据当前后台访问地址和端口映射自动识别。</span>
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
    first_letter: "G",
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
    resource_team: "TnT",
    code: "",
    studio: "",
    number: "",
    actress: "",
    original_name: "钢铁侠.Iron.Man.2008.BluRay.DV.HDR.2160p.H265.10bit.TrueHD.7.1.mkv",
    ext: ".mkv",
  };

  const ORGANIZER_RENAME_DEFAULTS = {
    "organizer-movie-folder": "{first_letter}-{title}-{year}-(tmdb = {tmdb_id})",
    "organizer-movie-file": "{title}<.{year}>.{resource_pix}<.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect.replace('.', ' ')}><.{video_encode}><.{audio_encode}><-{resource_team}>{ext}",
    "organizer-tv-folder": "{first_letter}-{title}-{year}-(tmdb = {tmdb_id})",
    "organizer-tv-file": "{title}<.{year}>.{season_episode}<.{resource_pix}><.{fps}><.{resource_version}><.{resource_source}><.{resource_type}><.{resource_effect.replace('.', ' ')}><.{video_encode}><.{audio_encode}><-{resource_team}>{ext}",
    "organizer-adult-folder": "{code}",
    "organizer-adult-file": "{code}<.{title}><.{resource_type}><.{resource_pix}><.{video_encode}>{ext}",
  };

  const ORGANIZER_RENAME_TOKENS = [
    ["{title}", "片名", "钢铁侠"],
    ["{first_letter}", "片名首字母", "G"],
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
    ["{resource_team}", "制作或发布团队", "TnT"],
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

  const ORGANIZER_MOVIE_RENAME_TOKENS = ORGANIZER_RENAME_TOKENS.filter(
    ([token]) => !["{season:02d}", "{episode:02d}", "{season_episode}", "{season_num}"].includes(token)
  );
  const ORGANIZER_TV_RENAME_TOKENS = ORGANIZER_RENAME_TOKENS;

  function organizerTemplateHasToken(value, token) {
    const normalize = (text) => String(text || "").replace(/\s+/g, "");
    const expected = normalize(String(token || "").replace(/^\{|\}$/g, ""));
    if (!expected) return false;
    const expressions = [...String(value || "").matchAll(/\{([^{}]+)\}/g)].map((match) => normalize(match[1]));
    return expressions.some((expression) => {
      if (expression === expected) return true;
      if (/[.()]/.test(expected) || expected.includes(":")) return false;
      const base = /^([a-zA-Z_][a-zA-Z0-9_]*)/.exec(expression);
      return Boolean(base && base[1] === expected);
    });
  }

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

  function organizerTokenMenu(targetId, isAdult = false, value = "", isTv = false) {
    const tokens = isAdult ? ORGANIZER_ADULT_RENAME_TOKENS : isTv ? ORGANIZER_TV_RENAME_TOKENS : ORGANIZER_MOVIE_RENAME_TOKENS;
    const kindLabel = isAdult ? "小姐姐专用变量" : isTv ? "剧集变量" : "电影变量";
    const currentValue = String(value || "");
    const buttons = tokens
      .map(([token, label, example]) => {
        const exists = organizerTemplateHasToken(currentValue, token);
        return `<button type="button" class="token-chip${exists ? " is-used" : ""}" data-action="insert-rename-token" data-target="${targetId}" data-token="${esc(token)}" data-example="示例：${esc(example)}" title="${exists ? `已存在：${esc(label)}（${esc(token)}）` : `插入${esc(label)}（${esc(token)}）`}" ${exists ? "disabled" : ""}><span class="token-name">${esc(label)}</span><code>${esc(token)}</code><small>${exists ? "已添加" : `示例：${esc(example)}`}</small></button>`;
      })
      .join("");
    return `<details class="insert-variable">
      <summary>${icon("plus", 14)}插入变量</summary>
      <div class="insert-variable-panel">
        <div class="insert-variable-head"><strong>${kindLabel}</strong><span>点击变量或函数，插入到当前输入框光标位置</span></div>
        <div class="insert-variable-grid">${buttons}</div>
      </div>
    </details>`;
  }

  function organizerRenameFieldHtml({ id, label, value, isTv, isFile, help, isAdult = false }) {
    const example = organizerRenamePreview(value, isTv, isFile, false, isAdult);
    return `<div class="field rename-field">
      <div class="rename-label-line">
        <span class="rename-label-left"><label for="${id}">${esc(label)}</label><span class="rename-help-icon" title="${esc(help)}">?</span></span>
      </div>
      <input id="${id}" class="rename-template-input" name="${id.replace("organizer-", "").replace(/-/g, "_")}" type="text" value="${esc(value || "")}" spellcheck="false" autocomplete="off">
      <div class="rename-toolbar">
        ${organizerTokenMenu(id, isAdult, value, isTv)}
        <button class="rename-reset" type="button" data-action="reset-rename-template" data-target="${id}">恢复默认</button>
      </div>
      <div class="rename-preview-list" data-preview-for="${id}">
        <div class="rename-preview"><span class="rename-preview-label">示例</span><code>${esc(example)}</code></div>
      </div>
    </div>`;
  }

  function updateRenameTokenAvailability(input) {
    const field = input.closest(".rename-field") || input.closest(".field");
    if (!field) return;
    field.querySelectorAll(".token-chip").forEach((button) => {
      const token = button.dataset.token || "";
      const exists = Boolean(token) && organizerTemplateHasToken(input.value, token);
      button.disabled = exists;
      button.classList.toggle("is-used", exists);
      const label = button.querySelector(".token-name")?.textContent || "";
      button.title = exists
        ? `已存在：${label}（${token}）`
        : `插入${label}（${token}）`;
      const small = button.querySelector("small");
      if (small) small.textContent = exists ? "已添加" : button.dataset.example || "";
    });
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
      const preview = document.querySelector(`[data-preview-for="${id}"] .rename-preview code`);
      if (input && preview) preview.textContent = organizerRenamePreview(input.value, isTv, isFile, false, isAdult);
      if (input) updateRenameTokenAvailability(input);
    }
  }

  function resetOrganizerRenameTemplate(button) {
    const target = document.getElementById(button.dataset.target || "");
    if (!target) return;
    const key = String(button.dataset.target || "").replace(/^organizer-/, "");
    target.value = state.organizer?.defaults?.rename?.[key] || ORGANIZER_RENAME_DEFAULTS[target.id] || "";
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
    showToast(kind === "wash" ? "已恢复默认洗版策略，离开后自动保存" : "已恢复默认二级分类，离开后自动保存", "success");
  }

  function yamlAnalysisHtml(result) {
    const ok = Boolean(result && result.ok);
    const issues = Array.isArray(result?.issues) ? result.issues : [];
    const sections = Array.isArray(result?.sections) ? result.sections : [];
    const issueHtml = issues.length
      ? `<ul class="yaml-issue-list">${issues
          .map(
            (issue) =>
              `<li class="yaml-issue yaml-issue-${esc(issue.level || "warning")}">${esc(issue.message || "")}</li>`
          )
          .join("")}</ul>`
      : "";
    const outlineHtml = sections.length
      ? sections
          .map(
            (section) => `<div class="yaml-outline-section">
              <div class="yaml-outline-section-head"><strong>${esc(section.title || "")}</strong><small>${esc(section.subtitle || "")}</small></div>
              ${(section.items || [])
                .map(
                  (item) => `<div class="yaml-outline-item">
                    <span class="yaml-outline-index">${esc(item.index)}.</span>
                    <div class="yaml-outline-main">
                      <div class="yaml-outline-title">${esc(item.title || "")}</div>
                      ${(item.tags || []).length
                        ? `<div class="yaml-outline-tags">${item.tags
                            .map((tag) => `<span class="yaml-outline-tag">${esc(tag)}</span>`)
                            .join("")}</div>`
                        : ""}
                      ${(item.details || []).length
                        ? `<div class="yaml-outline-details">${item.details
                            .map((detail) => `<div>${esc(detail)}</div>`)
                            .join("")}</div>`
                        : ""}
                    </div>
                  </div>`
                )
                .join("")}
            </div>`
          )
          .join("")
      : `<div class="yaml-outline-empty">保存有效规则后会在这里显示匹配顺序和条件说明。</div>`;
    return `<div class="yaml-analysis-card yaml-health ${ok ? "is-ok" : "is-error"}">
      <div class="yaml-analysis-head"><strong>规则体检</strong><span class="yaml-status">${ok ? "没发现问题" : "发现错误"}</span></div>
      <p class="yaml-health-note">${issues.length ? "请根据下面的提示修正 YAML；带警告的内容可以保存，但可能不会按预期生效。" : "语法、字段名和顺序都没有发现问题。最终以保存时后端的解析结果为准。"}</p>
      ${issueHtml}
    </div>
    <div class="yaml-analysis-card yaml-outline">
      <div class="yaml-analysis-head"><strong>规则大纲</strong><span class="yaml-summary">${esc(result?.summary || "")}</span></div>
      ${outlineHtml}
    </div>`;
  }

  function renderYamlAnalysisError(message) {
    return `<div class="yaml-analysis-card yaml-health is-error">
      <div class="yaml-analysis-head"><strong>规则体检</strong><span class="yaml-status">检查失败</span></div>
      <p class="yaml-health-note">${esc(message || "YAML 检查接口请求失败，请稍后重试")}</p>
    </div>
    <div class="yaml-analysis-card yaml-outline"><div class="yaml-analysis-head"><strong>规则大纲</strong></div><div class="yaml-outline-empty">暂时无法生成规则大纲。</div></div>`;
  }

  async function analyzeOrganizerYaml(kind) {
    const normalized = kind === "wash" ? "wash" : "category";
    const textarea = document.getElementById(`organizer-${normalized}-yaml`);
    const container = document.getElementById(`organizer-${normalized}-analysis`);
    if (!textarea || !container) return;
    const source = textarea.value;
    try {
      const result = await api("/api/organizer/yaml/check", {
        method: "POST",
        body: { kind: normalized, yaml: source },
      });
      const current = document.getElementById(`organizer-${normalized}-yaml`);
      const currentContainer = document.getElementById(`organizer-${normalized}-analysis`);
      if (!current || !currentContainer || current.value !== source) return;
      currentContainer.innerHTML = yamlAnalysisHtml(result);
    } catch (error) {
      const current = document.getElementById(`organizer-${normalized}-yaml`);
      const currentContainer = document.getElementById(`organizer-${normalized}-analysis`);
      if (!current || !currentContainer || current.value !== source) return;
      currentContainer.innerHTML = renderYamlAnalysisError(error.message);
    }
  }

  function scheduleOrganizerYamlAnalysis(kind, delay = 350) {
    const normalized = kind === "wash" ? "wash" : "category";
    window.clearTimeout(yamlAnalysisTimers[normalized]);
    yamlAnalysisTimers[normalized] = window.setTimeout(
      () => analyzeOrganizerYaml(normalized),
      delay
    );
  }

  function autoResizeYamlEditor(textarea) {
    if (!(textarea instanceof HTMLTextAreaElement)) return;
    textarea.style.height = "auto";
    const minHeight = window.innerWidth <= 980 ? 340 : 380;
    textarea.style.height = `${Math.max(minHeight, textarea.scrollHeight + 4)}px`;
  }

  function autoResizeYamlEditors() {
    document
      .querySelectorAll(".yaml-workbench .yaml-editor")
      .forEach((textarea) => autoResizeYamlEditor(textarea));
  }


﻿  function organizerRulesModalHtml(modal) {
    const rule = modal.rule || "category";
    let title = "";
    let subtitle = "";
    let body = "";
    if (rule === "rename") {
      title = "重命名规则说明";
      subtitle = "模板作用、变量、语法与默认命名";
      body = `<div class="rule-doc">
        <section><h3>一、模板作用范围</h3><ul>
          <li>电影、剧集和小姐姐分别有「文件夹命名规则」和「文件命名规则」共六项设置。</li>
          <li>文件夹模板可以使用 <code>/</code> 创建子目录，例如 <code>{title}/Season {season:02d}</code>。</li>
          <li>文件模板只填写文件名；建议在末尾写 <code>{ext}</code>。即使没有写扩展名，系统也会自动补上原视频扩展名。</li>
          <li>模板按识别到的影视信息生成新名称。缺失的变量写为空，空的可选块会自动省略。</li>
        </ul></section>
        <section><h3>二、变量与书写语法</h3><ul>
          <li>基本变量写成 <code>{变量名}</code>，例如 <code>{title}</code>。花括号内的空格不影响解析，<code>{ title }</code> 与 <code>{title}</code> 等价。</li>
          <li>两位数字格式：<code>{season:02d}</code> 输出 <code>01</code>，<code>{episode:02d}</code> 输出 <code>01</code>。</li>
          <li>支持直接接函数：<code>.upper()</code> 转大写、<code>.lower()</code> 转小写、<code>.replace('旧', '新')</code> 替换字符，可连续使用，例如 <code>{title.lower().replace(' ', '.')}</code>。</li>
          <li><code>&lt;...&gt;</code> 是可选块：块内所有变量都有值时保留；任一变量为空时整块省略。例如 <code>{title}&lt;.{year}&gt;</code>，年份存在时输出 <code>钢铁侠.2008</code>，年份为空时输出 <code>钢铁侠</code>。</li>
          <li><code>[[...]]</code> 用于保留最终文件名中的字面花括号；普通变量占位符不要用它包裹。</li>
          <li>每个输入框的变量菜单只显示适合该类型的变量；点击变量会插入到光标位置，已存在的变量会标记为「已添加」。</li>
        </ul></section>
        <section><h3>三、电影变量</h3><p>电影文件只应使用电影变量；不要添加季号、集号。</p><div class="rule-token-table">${ORGANIZER_MOVIE_RENAME_TOKENS.map(([token, label, example]) => `<div><code>${esc(token)}</code><span>${esc(label)}</span><em>${esc(example)}</em></div>`).join("")}</div></section>
        <section><h3>四、剧集变量</h3><p>剧集在电影通用变量之外，还支持季号、集号和季集编号。</p><div class="rule-token-table">${ORGANIZER_TV_RENAME_TOKENS.map(([token, label, example]) => `<div><code>${esc(token)}</code><span>${esc(label)}</span><em>${esc(example)}</em></div>`).join("")}</div></section>
        <section><h3>五、小姐姐专用变量</h3><p>小姐姐使用番号和 MetaTube 信息，不查询 TMDB；变量菜单与电影、剧集完全独立。</p><div class="rule-token-table">${ORGANIZER_ADULT_RENAME_TOKENS.map(([token, label, example]) => `<div><code>${esc(token)}</code><span>${esc(label)}</span><em>${esc(example)}</em></div>`).join("")}</div></section>
        <section><h3>六、默认重命名规则</h3><p><b>电影与剧集文件夹：</b></p><pre><code>{first_letter}-{title}-{year}-(tmdb = {tmdb_id})</code></pre><p>示例：<code>G-钢铁侠-2008-(tmdb = 1726)</code>。片段之间用连字符，不添加额外空格；年份或 TMDB 缺失时会自动清理空段。</p>
          <p><b>电影文件：</b></p><pre><code>{title}&lt;.{year}&gt;.{resource_pix}&lt;.{fps}&gt;&lt;.{resource_version}&gt;&lt;.{resource_source}&gt;&lt;.{resource_type}&gt;&lt;.{resource_effect.replace('.', ' ')}&gt;&lt;.{video_encode}&gt;&lt;.{audio_encode}&gt;&lt;-{resource_team}&gt;{ext}</code></pre><p>示例：<code>钢铁侠.2008.2160p.60FPS.IMAX.TnT.BluRay.DV HDR.H265.TrueHD.7.1-TnT.mkv</code>。</p>
          <p><b>剧集文件：</b></p><pre><code>{title}&lt;.{year}&gt;.{season_episode}&lt;.{resource_pix}&gt;&lt;.{fps}&gt;&lt;.{resource_version}&gt;&lt;.{resource_source}&gt;&lt;.{resource_type}&gt;&lt;.{resource_effect.replace('.', ' ')}&gt;&lt;.{video_encode}&gt;&lt;.{audio_encode}&gt;&lt;-{resource_team}&gt;{ext}</code></pre><p>示例：<code>长安的荔枝.2025.S01E02.2160p.60FPS.IMAX.TnT.WEB-DL.DV HDR.H265.TrueHD.7.1-TnT.mkv</code>。</p>
          <ul><li>文件各技术片段用点号分隔；只有制作组前使用连字符，例如 <code>-TnT</code>。</li><li>剧集用 <code>{season_episode}</code> 表示第几集，例如 <code>S01E02</code>，不再额外输出「第几集」文字。</li><li>可选标签缺失时自动省略，不会留下多余的点号或空格；<code>DV HDR</code> 这类画面特效本身的空格会保留。</li></ul></section>
        <section><h3>七、小姐姐命名方案</h3><p>小姐姐内容不查询 TMDB，先按番号识别，例如 <code>SSIS-123</code>、<code>IPX-456</code>、<code>FC2-PPV-1234567</code>。番号统一大写并去掉数字前导零，作为判重和洗版依据。启用 MetaTube 后可用女优、片商、标题、标签等信息补全名称。</p><p><b>默认文件夹：</b><code>{code}</code></p><p><b>默认文件：</b></p><pre><code>{code}&lt;.{title}&gt;&lt;.{resource_type}&gt;&lt;.{resource_pix}&gt;&lt;.{video_encode}&gt;{ext}</code></pre><p>示例：<code>SSIS-123/SSIS-123.三上悠亚 作品名.WEB-DL.1080p.x264.mkv</code>。标题为空时可选块自动省略；文件夹和文件规则均可在本页自定义。</p></section>
        <section><h3>八、恢复默认与保存</h3><ul><li>每项规则旁都有「恢复默认」，点击后会把输入框替换为当前版本的内置规则，并立即刷新示例。</li><li>修改规则或恢复默认后，离开表单区域即自动保存。</li><li>之前版本的内置默认规则会在读取配置时自动迁移；自定义模板不会被覆盖。</li><li>修改只影响之后整理的文件，不会批量重命名已经入库的文件。</li></ul></section>
      </div>`;
    } else if (rule === "wash") {
      title = "洗版策略说明";
      subtitle = "策略选择、洗版模式、优先级与落选规则";
      body = `<div class="rule-doc">
        <section><h3>一、洗版的作用与匹配对象</h3><ul>
          <li>整理时，如果目标媒体库中已经存在同一部电影、同一集剧集或同一番号的小姐姐，就会按洗版策略决定：保留新版替换旧版、保留旧版跳过新版，或让两个版本共存。</li>
          <li>电影按「片名 + 年份」判断同一作品；剧集按「片名 + 季号 + 集号」判断同一集；小姐姐按规范化后的番号判断同一作品。</li>
          <li>新版和旧版文件的名称、清晰度、片源、画面特效和体积会参与比较。旧版被替换、新版被跳过或被挡下时，落选文件会进入 <code>old_version_target</code> 指定的目录。</li>
        </ul></section>
        <section><h3>二、YAML 结构与策略选择顺序</h3><ul>
          <li>顶层可以写多个命名策略的映射（键名就是策略名），也可以写策略列表；列表项需要 <code>name</code> 字段。</li>
          <li>每条策略可以先用 <code>media_type</code> 和 <code>category</code> 过滤适用范围，只有适配当前影视的策略才参与选择。</li>
          <li><code>media_type</code> 支持 <code>movie</code>、<code>tv</code>、<code>adult</code>；省略或 <code>all</code> 表示全部。</li>
          <li><code>category</code> 可写二级分类完整路径或任意一级目录名，例如 <code>华语电影</code>、<code>电影/华语电影</code>；也可用列表或逗号分隔多个分类。</li>
          <li>选择顺序：优先选择 <code>priority_level</code> 能匹配当前文件的适用策略；其次选择没有 <code>priority_level</code> 的适用策略；如果都没有，则使用第一条适用策略，再回退到没有限定媒体类型和分类的策略。</li>
          <li>建议最后保留一条不限定 <code>media_type</code> 和 <code>category</code> 的兜底策略，避免新分类没有规则可用。</li>
        </ul></section>
        <section><h3>三、mode 洗版模式</h3><div class="rule-token-table">
          <div><code>replace</code><span>默认模式。有优先级时先按优先级；优先级相同或没有优先级时按内置画质评分；评分仍相同则按 <code>prefer.size</code></span><em>replace 或省略 mode</em></div>
          <div><code>better</code><span>旧版兼容写法，按内置画质评分洗版；等价于没有优先级的 replace</span><em>better</em></div>
          <div><code>always</code><span>不考虑画质，新版总是替换旧版</span><em>always</em></div>
          <div><code>coexist</code><span>保留多个版本，自动处理重名并共存入库</span><em>coexist</em></div>
          <div><code>skip</code><span>只要已有同一作品或同一集，新版直接跳过并进入落选目录</span><em>skip</em></div>
          <div><code>max_size</code><span>先比较优先级；优先级相同时保留体积更大的版本</span><em>max_size</em></div>
          <div><code>min_size</code><span>先比较优先级；优先级相同时保留体积更小的版本</span><em>min_size</em></div>
        </div></section>
        <section><h3>四、priority_level 优先级</h3><ul>
          <li><code>priority_level</code> 是从上到下的列表，越靠前优先级越高；第一条命中的条件决定优先级，命中越靠前越优先，未命中任何条件的优先级为 0。</li>
          <li>同一行写多个字段时是 AND，必须全部满足；同一字段多个值用英文逗号分隔，是 OR；值前加 <code>!</code> 表示排除。</li>
          <li>每个优先级必须是非空映射，字段名必须是受支持的重命名变量或 MetaTube 字段，条件不能为空。</li>
          <li>条件按包含匹配处理，并兼容常见别名：<code>4k</code> / <code>2160</code> → <code>2160p</code>、<code>1080</code> → <code>1080p</code>、<code>blu-ray</code> → <code>bluray</code>、<code>webdl</code> → <code>web-dl</code>。</li>
          <li>常用字段：<code>resource_team</code> 制作组、<code>resource_source</code> 来源/发布组、<code>resource_pix</code> 分辨率、<code>resource_type</code> 片源类型、<code>resource_effect</code> 画面特效、<code>resource_version</code> 版本、<code>video_encode</code> 视频编码、<code>audio_encode</code> 音频编码、<code>fps</code> 帧率、<code>title</code> 片名、<code>year</code> 年份、<code>season</code> 季号、<code>episode</code> 集号、<code>season_episode</code> 季集。</li>
          <li>小姐姐还可使用 <code>adult_censored</code>、<code>actress</code>、<code>performers</code>、<code>studio</code>、<code>series</code>、<code>genres</code>、<code>tags</code>、<code>meta_provider</code>、<code>meta_id</code> 等 MetaTube 字段；未返回的字段不会命中。</li>
        </ul><pre><code>电影优先:
  media_type: movie
  mode: replace
  priority_level:
    - resource_team: "WiKi"
      resource_effect: "!DV"
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
    - resource_pix: "2160p,1080p"</code></pre></section>
        <section><h3>五、prefer 画质与体积偏好</h3><div class="rule-token-table">
          <div><code>prefer.max_pix</code><span>分辨率偏好；默认 max。设为 1080p 时最高按 1080p 评分，2160p 反而降到最低档</span><em>max / 1080p / 1080 / 4k / 2160 / 2160p</em></div>
          <div><code>prefer.dv</code><span>杜比视界偏好；默认 prefer 加分，any 不加不减，avoid 出现 DV 时减分</span><em>prefer / any / avoid</em></div>
          <div><code>prefer.size</code><span>优先级和画质评分都相同时的体积偏好；默认 any，此时同分保留旧版</span><em>small / large / any</em></div>
          <div><code>old_version_target</code><span>落选版本去向；默认 existing</span><em>existing：存在目录 / redundant：冗余目录</em></div>
        </div><p>内置画质评分只看分辨率、片源和是否杜比视界：分辨率权重高于片源，片源高于 DV 加减分。编码、音频和帧率不会被内置评分直接加权，如需严格比较请写进 <code>priority_level</code>。</p></section>
        <section><h3>六、scope 比较范围</h3><ul>
          <li><code>scope: all</code>：同一作品或同一集的所有版本放在一起比较，是默认值。</li>
          <li><code>scope: group</code>：按分辨率分档比较，例如 2160p、1080p 各自保留一个最优版本。</li>
          <li><code>coexist</code> 会直接保留新旧版本，不再比较画质和体积。</li>
          <li><code>skip</code> 会直接保留旧版，不因新版分数更高而替换。</li>
          <li><code>always</code> 会直接让新版替换旧版，不再比较优先级和大小。</li>
        </ul></section>
        <section><h3>七、小姐姐与 MetaTube 洗版</h3><ul>
          <li>小姐姐默认按规范化番号识别，同一番号才参与洗版比较，不以标题相近作为判重依据。</li>
          <li>没有 MetaTube 数据时仍可比较清晰度、片源、分辨率、体积和制作组。</li>
          <li>启用 MetaTube 后，可以在 <code>priority_level</code> 中使用女优、片商、系列、有码/无码和标签等字段。例如：</li>
        </ul><pre><code>小姐姐优先:
  media_type: adult
  mode: replace
  priority_level:
    - actress: "三上悠亚"
      tags: "!无码,!無碼,!uncensored"
    - adult_censored: "有码"
    - resource_pix: "2160p,1080p"</code></pre></section>
        <section><h3>八、默认配置、兼容与保存</h3><ul>
          <li>默认规则使用 <code>replace</code>、最高分辨率优先、优先杜比视界、同分优先更小体积，落选版本进入存在目录。</li>
          <li>旧版兼容字段 <code>prefer_resolution</code>、<code>prefer_dv</code>、<code>tie_size</code> 来自历史配置，新配置推荐统一使用 <code>prefer</code> 映射。</li>
          <li>非法 mode、scope、media_type、prefer 值或空优先级条件会阻止保存；未知字段会在规则检查中提示。</li>
        <li>点击「恢复默认」会把编辑器恢复为内置洗版 YAML，离开编辑器后自动保存。之前的自定义策略在恢复默认时会被替换，请先备份需要保留的规则。</li>
        </ul><p>默认配置按电影、剧集、小姐姐分别提供画质优先级策略，并各自配有 <code>max_size</code> 兜底策略。下面以电影为例：</p><pre><code>电影洗版策略:
  mode: replace
  media_type: movie
  priority_level:
    - resource_team: "WiKi"
      resource_effect: "!DV"
    - resource_pix: "2160p,4k"
      resource_type: "BluRay"
      resource_effect: "!DV"
    - resource_pix: "1080p"
      resource_type: "BluRay"
    - resource_pix: "2160p,4k"
      resource_type: "WEB-DL"
      resource_effect: "!DV"
    - resource_pix: "1080p"

电影兜底策略:
  media_type: movie
  mode: max_size</code></pre></section>
      </div>`;
    } else {
      title = "二级分类 YAML 说明";
      subtitle = "MoviePilot 二级分类配置说明、匹配规则与完整字典";
      body = `<div class="rule-doc">
        <section><h3>一、配置说明</h3><ul>
          <li>该配置文件用于配置电影和电视剧的分类策略。配置后程序会按照配置的分类策略名称从上到下依次匹配确定分类；配置文件采用 YAML 格式，需要严格符合语法规则。</li>
          <li>配置文件中的一级分类名称 <code>movie</code>、<code>tv</code> 为固定名称，不可修改；二级分类名称同时也是目录名称，会按先后顺序匹配，匹配后程序按该名称建立二级目录。</li>
          <li>本工具在 MoviePilot 规范基础上扩展了 <code>adult</code>（小姐姐）分类，用于番号识别与 MetaTube 元数据分类。</li>
          <li>同一个分类名称下的多个判定条件为「与」的关系；一个判定条件内的多个值用英文逗号连接，为「或」的关系；值前加 <code>!</code> 表示排除该值。</li>
          <li>排除条件一般用于把分类中的某个子类单独拆出来，同时不用考虑分类先后顺序。例如 <code>genres: '动画,!恐怖'</code> 表示包含动画且不包含恐怖。</li>
        </ul></section>
        <section><h3>二、支持的判定条件</h3><div class="rule-token-table">
          <div><code>original_language</code><span>语种代码，支持逗号 OR 和 ! 排除；别名 lang、language</span><em>zh,en,ja,ko</em></div>
          <div><code>production_countries</code><span>国家或地区代码，主要用于电影；与 origin_country 一起参与匹配</span><em>CN,US,JP</em></div>
          <div><code>origin_country</code><span>国家或地区代码，主要用于电视剧；别名 country、countries</span><em>CN,HK,TW,US,JP,KR</em></div>
          <div><code>genre_ids</code><span>TMDB 内容类型数字 ID，支持逗号 OR 和 ! 排除</span><em>16,99,18,878</em></div>
          <div><code>release_year</code><span>发行年份；电影取 release_date，电视剧取 first_air_date；支持单年、YYYY-YYYY 范围和 ! 排除；别名 year</span><em>2026,2020-2024,!2022</em></div>
          <div><code>genres</code><span>中文类型名称；别名 genre；逗号 OR、! 排除</span><em>动画,科幻,!恐怖</em></div>
          <div><code>themoviedb</code><span>TMDB 详情 API 返回的其它一级字段，本工具映射为 genres、origin_country、production_countries、release_year 等条件；未映射的字段不参与匹配</span><em>genres / countries / language</em></div>
        </div><p>例如：<code>release_year: '2020-2024,2026,!2022'</code> 匹配 2020 到 2024 年或 2026 年，但排除 2022 年。</p></section>
        <section><h3>三、MoviePilot 默认分类</h3><p><b>电影：</b>动画电影 → 华语电影 → 外语电影。</p><p><b>剧集：</b>国漫 → 日番 → 纪录片 → 儿童 → 综艺 → 国产剧 → 欧美剧 → 日韩剧 → 未分类。</p><pre><code>movie:
  动画电影:
    genre_ids: '16'
  华语电影:
    original_language: 'zh,cn,bo,za'
  外语电影:

tv:
  国漫:
    genre_ids: '16'
    origin_country: 'CN,TW,HK'
  日番:
    genre_ids: '16'
    origin_country: 'JP'
  纪录片:
    genre_ids: '99'
  儿童:
    genre_ids: '10762'
  综艺:
    genre_ids: '10764,10767'
  国产剧:
    origin_country: 'CN,TW,HK'
  欧美剧:
    origin_country: 'US,FR,GB,DE,ES,IT,NL,PT,RU,UK'
  日韩剧:
    origin_country: 'JP,KP,KR,TH,IN,SG'
  未分类:</code></pre><p>二级分类键名推荐直接写分类名；也支持 <code>/电影/动画电影</code>、<code>电影/动画电影</code> 等写法，系统会统一归一为 <code>电影/动画电影</code>。无条件分类作为兜底，必须放在该媒体类型最后。</p></section>
        <section><h3>四、小姐姐分类字段</h3><div class="rule-token-table">
          <div><code>code_prefix</code><span>番号前缀；别名 code；包含匹配</span><em>FC2,IDPC,SSIS</em></div>
          <div><code>title_keywords</code><span>标题或原文件名关键词；别名 keywords</span><em>无码,中文字幕,女优名</em></div>
          <div><code>adult_censored</code><span>MetaTube 有码/无码结果；别名 censored、meta_class</span><em>有码,无码</em></div>
          <div><code>actress</code><span>MetaTube 女优；别名 actors、performer、performers</span><em>三上悠亚,河北彩花</em></div>
          <div><code>studio</code><span>MetaTube 片商或厂牌；别名 maker、label；包含匹配</span><em>S1 NO.1 STYLE,MOODYZ</em></div>
          <div><code>series</code><span>MetaTube 系列名称；包含匹配</span><em>某系列</em></div>
          <div><code>tags</code><span>MetaTube 标签；别名 tag、meta_tags</span><em>中文字幕,剧情</em></div>
          <div><code>meta_provider</code><span>MetaTube 来源；别名 provider</span><em>javbus,javdb</em></div>
          <div><code>meta_id</code><span>MetaTube 作品 ID</span><em>movie-1</em></div>
        </div></section>
        <section><h3>五、小姐姐与 MetaTube</h3><ul>
          <li>小姐姐不查询 TMDB；先按文件名识别番号，再由 MetaTube 确认和补全元数据。</li>
          <li><code>adult_censored</code> 由 MetaTube 的标题、系列、片商和标签生成：出现「无码」「無碼」「uncensored」「无修正」时为「无码」，否则为「有码」。</li>
          <li>默认顺序：<code>FC2</code> → <code>无码</code> → <code>日本有码</code> → <code>其他小姐姐</code>。细分分类写在有码、无码和兜底分类之前。</li>
          <li>常用写法：<code>actress: '三上悠亚'</code>、<code>studio: 'S1 NO.1 STYLE'</code>、<code>tags: '中文字幕'</code>、<code>adult_censored: '无码'</code>。MetaTube 未返回对应字段时，该条件不会命中。</li>
        </ul></section>
        <section><h3>六、genre_ids 内容类型字典</h3><details class="rule-dictionary"><summary>展开完整类型 ID 字典</summary><pre><code>28   Action / 动作
12   Adventure / 冒险
16   Animation / 动画
35   Comedy / 喜剧
80   Crime / 犯罪
99   Documentary / 纪录
18   Drama / 剧情
10751  Family / 家庭
14   Fantasy / 奇幻
36   History / 历史
27   Horror / 恐怖
10402 Music / 音乐
9648 Mystery / 悬疑
10749 Romance / 爱情
878  Science Fiction / 科幻
10770 TV Movie / 电视电影
53   Thriller / 惊悚
10752 War / 战争
37   Western / 西部
10759 Action & Adventure / 动作冒险（剧集）
10762 Kids / 儿童（剧集）
10763 News / 新闻（剧集）
10764 Reality / 综艺（剧集）
10765 Sci-Fi & Fantasy / 科幻奇幻（剧集）
10766 Soap / 肥皂剧（剧集）
10767 Talk / 脱口秀（剧集）
10768 War & Politics / 战争与政治（剧集）</code></pre></details><p class="mini-sub">电影和剧集的部分类型 ID 不完全相同，例如动作冒险在剧集中使用 10759。</p></section>
        <section><h3>七、original_language 语种字典</h3><details class="rule-dictionary"><summary>展开完整语种代码字典</summary><pre><code>af 南非语 · ar 阿拉伯语 · az 阿塞拜疆语 · be 比利时语 · bg 保加利亚语 · ca 加泰隆语
cs 捷克语 · cy 威尔士语 · da 丹麦语 · de 德语 · dv 第维埃语 · el 希腊语 · en 英语
eo 世界语 · es 西班牙语 · et 爱沙尼亚语 · eu 巴士克语 · fa 法斯语 · fi 芬兰语 · fo 法罗语
fr 法语 · gl 加里西亚语 · gu 古吉拉特语 · he 希伯来语 · hi 印地语 · hr 克罗地亚语
hu 匈牙利语 · hy 亚美尼亚语 · id 印度尼西亚语 · is 冰岛语 · it 意大利语 · ja 日语
ka 格鲁吉亚语 · kk 哈萨克语 · kn 卡纳拉语 · ko 朝鲜语 · kok 孔卡尼语 · ky 吉尔吉斯语
lt 立陶宛语 · lv 拉脱维亚语 · mi 毛利语 · mk 马其顿语 · mn 蒙古语 · mr 马拉地语 · ms 马来语
mt 马耳他语 · nb 挪威语(伯克梅尔) · nl 荷兰语 · ns 北梭托语 · pa 旁遮普语 · pl 波兰语
pt 葡萄牙语 · qu 克丘亚语 · ro 罗马尼亚语 · ru 俄语 · sa 梵文 · se 北萨摩斯语
sk 斯洛伐克语 · sl 斯洛文尼亚语 · sq 阿尔巴尼亚语 · sv 瑞典语 · sw 斯瓦希里语 · syr 叙利亚语
ta 泰米尔语 · te 泰卢固语 · th 泰语 · tl 塔加路语 · tn 茨瓦纳语 · tr 土耳其语 · ts 宗加语
tt 鞑靼语 · uk 乌克兰语 · ur 乌都语 · uz 乌兹别克语 · vi 越南语 · xh 班图语
zh 中文 · cn 中文 · zu 祖鲁语</code></pre></details></section>
        <section><h3>八、origin_country / production_countries 国家地区字典</h3><details class="rule-dictionary"><summary>展开完整国家地区代码字典</summary><pre><code>AR 阿根廷 · AU 澳大利亚 · BE 比利时 · BR 巴西 · CA 加拿大 · CH 瑞士 · CL 智利
CO 哥伦比亚 · CZ 捷克 · DE 德国 · DK 丹麦 · EG 埃及 · ES 西班牙 · FR 法国 · GR 希腊
HK 香港 · IL 以色列 · IN 印度 · IQ 伊拉克 · IR 伊朗 · IT 意大利 · JP 日本 · MM 缅甸
MO 澳门 · MX 墨西哥 · MY 马来西亚 · NL 荷兰 · NO 挪威 · PH 菲律宾 · PK 巴基斯坦 · PL 波兰
RU 俄罗斯 · SE 瑞典 · SG 新加坡 · TH 泰国 · TR 土耳其 · US 美国 · VN 越南 · CN 中国内地
GB 英国 · TW 中国台湾 · NZ 新西兰 · SA 沙特阿拉伯 · LA 老挝 · KP 朝鲜/北朝鲜
KR 韩国/南朝鲜 · PT 葡萄牙 · MN 蒙古国/蒙古</code></pre></details></section>
        <section><h3>九、匹配顺序与校验</h3><ul>
          <li>同一媒体类型内从上到下匹配，命中第一条后停止；不同媒体类型之间互不影响。</li>
          <li>同一分类多个字段为 AND；同一字段多个值为 OR；值前 <code>!</code> 表示排除。</li>
          <li>未知字段不会生效；空值、错误年份、非法 genre_id 和 YAML 格式错误会在右侧规则检查中提示，需要修正后才能保存。</li>
        <li>点击标题右侧「恢复默认」会填入当前内置的 MoviePilot 风格默认分类；失焦后自动保存生效。旧版内置默认分类会自动迁移，自定义分类不会被覆盖；已有文件不会自动移动。</li>
        </ul></section>
      </div>`;
    }
    return `<div class="modal modal-lg rules-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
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
    const AIMode = ["off", "assist", "force"].includes(ai.mode)
      ? ai.mode
      : ai.enabled
        ? "assist"
        : "off";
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
          <div class="field">
            <label for="organizer-min-video-size">最小视频大小（MB）</label>
            <input id="organizer-min-video-size" name="min_video_size_mb" type="number" min="0" max="1000000" step="1" value="${esc(dirs.min_video_size_mb ?? 0)}" inputmode="numeric" autocomplete="off">
            <span class="help">小于该大小的视频按小视频移入冗余目录。填写 <code>0</code> 表示不限制，不启用小视频判断。</span>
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
            <div><h2>重命名规则</h2><p>按电影、剧集和小姐姐分别设置文件夹与文件命名规则，实时显示当前模板的示例结果。</p></div>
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
            <p>每个规则下方点击「插入变量」可直接把变量或函数插入输入框光标位置，点击「恢复默认」恢复内置规则；输入时实时显示当前模板示例。电影和剧集共用一套变量，小姐姐使用独立变量；点击菜单外的空白处会关闭菜单。输入框支持 Ctrl+Z 撤销，Ctrl+Y 或 Ctrl+Shift+Z 重做。</p>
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
          <button class="btn btn-secondary btn-sm" type="button" data-action="reset-organizer-yaml" data-kind="category">${icon("refresh", 14)}恢复默认</button>
          </div>
          <form id="organizer-category-form" class="form-stack" novalidate>
            <label for="organizer-category-yaml" class="yaml-main-label">二级分类规则（YAML）</label>
            <div class="yaml-workbench">
              <div class="field yaml-editor-column">
                <textarea id="organizer-category-yaml" class="yaml-editor" name="yaml" rows="24" spellcheck="false">${esc(category.yaml || data.defaults?.category_yaml || "")}</textarea>
                <span class="help">顶层支持 <code>movie</code>、<code>tv</code>、<code>adult</code>（小姐姐），下一层键名就是二级分类目录名。从上到下命中第一条；同一分类多个条件需同时满足，同一条件多个值用英文逗号分隔并命中任意一个，值前加 <code>!</code> 表示排除；空条件可作为兜底分类。</span>
              </div>
              <div class="yaml-analysis" id="organizer-category-analysis"><div class="yaml-analysis-loading">正在检查规则…</div></div>
            </div>

          <div class="form-error" id="organizer-category-error" role="alert" hidden></div>
          <div class="form-actions">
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
            <label for="organizer-wash-yaml" class="yaml-main-label">洗版策略（YAML）</label>
            <div class="yaml-workbench">
              <div class="field yaml-editor-column">
                <textarea id="organizer-wash-yaml" class="yaml-editor" name="yaml" rows="24" spellcheck="false">${esc(wash.yaml || data.defaults?.wash_yaml || "")}</textarea>
                <span class="help">按从上到下顺序匹配策略。<code>mode</code> 支持 <code>replace</code>、<code>max_size</code>、<code>min_size</code>、<code>coexist</code>、<code>skip</code>；<code>priority_level</code> 从上到下匹配，多个字段同时满足，多个值任选其一，<code>!</code> 表示排除。<code>scope</code> 支持 <code>all</code> 或 <code>group</code>。</span>
              </div>
              <div class="yaml-analysis" id="organizer-wash-analysis"><div class="yaml-analysis-loading">正在检查规则…</div></div>
            </div>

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
            <div><h2>AI 增强</h2><p>选择禁用、辅助或强制三种方式；默认使用 DeepSeek API 和 deepseek-flash 模型。</p></div>
          </div>
        </div>
        <form id="organizer-ai-form" class="form-stack" novalidate>
          <div class="field">
            <label>AI 使用方式</label>
            <div class="ai-mode-switch" role="radiogroup" aria-label="AI 使用方式">
              <label class="ai-mode-option">
                <input type="radio" name="mode" value="off" ${AIMode === "off" ? "checked" : ""}>
                <span><strong>禁用</strong><small>不使用 AI，只按 TMDB 和文件名规则识别。</small></span>
              </label>
              <label class="ai-mode-option">
                <input type="radio" name="mode" value="assist" ${AIMode === "assist" ? "checked" : ""}>
                <span><strong>辅助</strong><small>TMDB 识别失败或信息不完整时，再用 AI 补全。</small></span>
              </label>
              <label class="ai-mode-option">
                <input type="radio" name="mode" value="force" ${AIMode === "force" ? "checked" : ""}>
                <span><strong>强制</strong><small>直接使用 AI 识别片名、年份、类型和分类依据。</small></span>
              </label>
            </div>
            <span class="help">辅助模式优先使用项目本身和 TMDB 的识别结果，识别不准时由 AI 补全；强制模式直接调用 AI 识别，AI 请求失败时才回退到文件名或 TMDB。小姐姐内容仍使用番号识别和 MetaTube。</span>
          </div>
          <div class="form-grid two">
            <div class="field">
              <label for="organizer-ai-api-url">API 地址</label>
              <input id="organizer-ai-api-url" name="api_url" type="url" value="${esc(ai.api_url || "https://api.deepseek.com")}" placeholder="https://api.deepseek.com" spellcheck="false" autocomplete="off">
              <span class="help">默认 DeepSeek API：<code>https://api.deepseek.com</code>；也支持其他 OpenAI 兼容接口或完整的 <code>/chat/completions</code> 地址。</span>
            </div>
            <div class="field">
              <label for="organizer-ai-model">模型名称</label>
              <input id="organizer-ai-model" name="model" type="text" value="${esc(ai.model || "deepseek-flash")}" placeholder="deepseek-flash" spellcheck="false" autocomplete="off">
              <span class="help">默认使用 DeepSeek 的 <code>deepseek-flash</code> 模型，也可以填写其他兼容模型名称。</span>
            </div>
          </div>
          <div class="field">
            <label for="organizer-ai-api-key">API 密钥</label>
            <div class="input-wrap">
              <input id="organizer-ai-api-key" name="api_key" type="password" maxlength="512" value="${esc(ai.api_key || "")}" autocomplete="off" placeholder="DeepSeek API Key">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="organizer-ai-api-key" aria-label="显示 AI API 密钥">${icon("eye", 17)}</button>
            </div>
            <span class="help">填写 DeepSeek 控制台创建的 API Key；使用本地 Ollama / vLLM 时可以留空或填写占位串。</span>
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
        <div class="form-grid two wecom-form-grid">
          <div class="field">
            <label for="wecom-corp-id">企业 ID（CorpID）</label>
            <input id="wecom-corp-id" name="corp_id" type="text" value="${esc(cfg.corp_id || "")}" placeholder="ww 开头的企业 ID" spellcheck="false" autocomplete="off">
            <span class="help">企业微信管理后台「企业信息」中的企业 ID。</span>
          </div>
          <div class="field">
            <label for="wecom-agent-id">应用 Agent ID</label>
            <input id="wecom-agent-id" name="agent_id" type="text" value="${esc(cfg.agent_id || "")}" placeholder="自建应用的 Agent ID" spellcheck="false" autocomplete="off">
            <span class="help">自建应用详情页中的 Agent ID。</span>
          </div>
          <div class="field">
            <label for="wecom-to-user">接收用户</label>
            <input id="wecom-to-user" name="to_user" type="text" value="${esc(cfg.to_user || "@all")}" placeholder="@all 或用户 ID" spellcheck="false" autocomplete="off">
            <span class="help">填写 <code>@all</code> 或用逗号分隔的用户 ID。</span>
          </div>
          <div class="field">
            <label for="wecom-secret">应用 Secret</label>
            <div class="input-wrap">
              <input id="wecom-secret" name="secret" type="password" maxlength="512" value="${esc(cfg.secret || "")}" autocomplete="off" placeholder="自建应用的 Secret">
              <button class="input-affix" type="button" data-action="toggle-password" data-target="wecom-secret" aria-label="显示企业微信应用 Secret">${icon("eye", 17)}</button>
            </div>
            <span class="help">自建应用详情页中的 Secret，用于获取接口凭证。</span>
          </div>
          <div class="field">
            <label for="wecom-api-url">企业微信 API 地址</label>
            <input id="wecom-api-url" name="api_url" type="url" value="${esc(cfg.api_url || "https://qyapi.weixin.qq.com")}" placeholder="https://qyapi.weixin.qq.com" spellcheck="false" autocomplete="off">
            <span class="help">使用企业微信官方地址即可；私有化部署可修改。</span>
          </div>
          <div class="field">
            <label for="wecom-token">回调 Token</label>
            <input id="wecom-token" name="token" type="text" maxlength="256" value="${esc(cfg.token || "")}" placeholder="接收消息服务器配置的 Token" spellcheck="false" autocomplete="off">
            <span class="help">仅配置通知时可留空；互动需要填写。</span>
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
              <span class="toggle-copy"><strong>启用 Emby 事件通知</strong><small>开启后才会转发 Emby 事件通知；下方删除联动单独控制文件清理。</small></span>
              <input id="emby-notify-enabled" name="enabled" type="checkbox" ${cfg.enabled ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>Emby 删除联动</strong><small>收到 Emby 删除事件后，自动删除本地 STRM、相关本地目录和 115 源文件；115 文件进入回收站。</small></span>
              <input id="emby-notify-delete-files" name="delete_files" type="checkbox" ${cfg.delete_files ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="inline-note">${icon("info", 15)}<span>删除联动开启后，Emby 的媒体库移除、扫描删除等 delete 事件也会触发清理。只处理当前同步记录中可以精确匹配的路径，不删除未纳入 Strmbank 管理的文件。</span></div>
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
            <span class="help">在 Emby 的 Webhooks 插件中直接填写此地址；通知事件完全由 Emby 的 Webhooks 插件设置，本页接收该地址发送的事件。保存时 Token 留空会自动生成。</span>
          </div>
          <div class="emby-notify-guide">
            <h3>在 Emby 中设置通知</h3>
            <ol>
              <li>登录 Emby 管理后台，进入「控制台 → 高级 → 插件」，安装并启用 <strong>Webhooks</strong> 插件。</li>
              <li>打开 Webhooks 插件设置，点击添加 Webhook，名称填写 <code>Strmbank</code>，请求方法选择 <code>POST</code>。</li>
              <li>将上方「Emby Webhook 地址」完整复制到 URL 输入框，地址中的 <code>?token=...</code> 需要保留。</li>
              <li>在 Emby Webhooks 插件的 Events / 通知事件中勾选希望发送的事件类型；本项目不再另外设置事件筛选。</li>
              <li>保存插件设置。Emby 发送事件后，本项目会转发到已经启用的 Telegram、企业微信或 QQ 通知渠道。</li>
            </ol>
            <h4>支持的事件类型</h4>
            <div class="emby-event-guide">
              <div><code>library.new</code><span>入库：新电影或剧集加入媒体库</span></div>
              <div><code>playback.start</code> / <code>playback.unpause</code><span>播放：开始播放或继续播放</span></div>
              <div><code>playback.pause</code> / <code>playback.stop</code><span>暂停或停止播放</span></div>
              <div><code>library.deleted</code><span>删除：媒体从媒体库移除；开启删除联动时会同时删除本地 STRM、目录和 115 源文件</span></div>
              <div><code>webhook.test</code> / <code>test</code><span>测试 Emby 到本项目的通知链路</span></div>
            </div>
            <p>未列出的 Emby 事件会被忽略。事件名称可能随 Emby 版本略有差异，以 Webhooks 插件提供的选项为准。</p>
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
          <div><h2>扫码登录说明</h2><p>登录一次后，所有 115 同步任务都会使用这个账号。</p></div>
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

  function p115CheckinCardHtml() {
    const config = state.p115Checkin?.config || {};
    const statusLabels = {
      success: "签到成功",
      already: "今日已签到",
      failed: "签到失败",
    };
    const lastStatus = statusLabels[config.last_status] || "尚未签到";
    const lastTime = config.last_run_at ? formatDateTime(config.last_run_at) : "—";
    const extraMessage = config.last_message && config.last_message !== lastStatus
      ? ` · ${String(config.last_message).slice(0, 48)}`
      : "";
    return `<div class="p115-checkin-compact">
      <div class="p115-checkin-compact-head">
        <div class="p115-checkin-compact-title">
          ${icon("check", 15)}
          <strong>115 每日签到</strong>
          <span class="badge ${config.enabled ? "badge-success" : "badge-muted"}">${config.enabled ? "已开启" : "已关闭"}</span>
        </div>
        <span class="p115-checkin-compact-last">上次：${esc(lastStatus)} · ${esc(lastTime)}${esc(extraMessage)}</span>
      </div>
      <form id="p115-checkin-form" class="p115-checkin-form" novalidate>
        <label class="p115-checkin-toggle" title="开启后按 Cron 计划自动签到">
          <input id="p115-checkin-enabled" name="enabled" type="checkbox" ${config.enabled ? "checked" : ""}>
          <span class="switch" aria-hidden="true"></span>
          <span>每日自动签到</span>
        </label>
        <label class="p115-checkin-time-field" for="p115-checkin-cron">
          <span>签到 Cron</span>
          <input id="p115-checkin-cron" name="cron" type="text" value="${esc(config.cron || "0 8 * * *")}" placeholder="0 8 * * *" autocomplete="off" spellcheck="false" title="标准 5 位 Cron，使用服务器本地时区">
        </label>
        <span class="p115-checkin-cron-next">${config.cron_next_runs?.length ? `下次：${esc(formatDateTime(config.cron_next_runs[0], true))}` : "Cron：分 时 日 月 周"}</span>
        <button class="btn btn-secondary btn-sm" type="button" data-action="run-p115-checkin">${icon("check", 14)}手动签到</button>
      </form>
      <div class="form-error" id="p115-checkin-error" role="alert" hidden></div>
    </div>`;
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
          <button class="btn btn-secondary btn-sm p115-logout-btn" type="button" data-action="logout-p115-account">${icon("logout", 15)}退出账号</button>
        </div>
      </div>
      <div class="p115-info-grid">
        <div><span>USER ID</span><strong>${esc(account.user_id || "—")}</strong></div>
        <div><span>会员类型</span><strong>${esc(vipLabel)}</strong></div>
        <div><span>会员到期</span><strong>${esc(expireText)}</strong></div>
        <div><span>登录设备</span><strong>${esc(account.device_label || account.app || "—")}</strong></div>
      </div>
      ${p115CheckinCardHtml()}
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

  function aliyunAccountBodyHtml(accountData) {
    const account = accountData?.account || {};
    const name = account.nick_name || account.user_name || "阿里云盘用户";
    const initial = Array.from(name)[0] || "阿";
    const avatarUrl = String(account.avatar || "");
    const avatar = avatarUrl.startsWith("https://")
      ? `<img src="${esc(avatarUrl)}" alt="" referrerpolicy="no-referrer">`
      : `<span>${esc(initial)}</span>`;
    const capacity = account.capacity;
    const capacityHtml = capacity && Number(capacity.total) > 0
      ? (() => {
          const percent = Math.max(0, Math.min(100, Number(capacity.used_percent) || 0));
          return `<div class="aliyun-profile-capacity">
            <div class="aliyun-profile-capacity-head">
              <strong>${esc(capacity.used_text || "0 B")}</strong>
              <span>已用 / 共 ${esc(capacity.total_text || "0 B")}</span>
            </div>
            <progress class="p115-progress" max="100" value="${percent}" aria-label="阿里云盘空间使用率">${percent}%</progress>
            <div class="aliyun-profile-capacity-stats">
              <span>已用 ${esc(capacity.used_text || "0 B")}</span>
              <span>剩余 ${esc(capacity.remaining_text || "0 B")}</span>
            </div>
          </div>`;
        })()
      : `<p class="aliyun-profile-hint">容量信息暂不可用</p>`;
    const warning = accountData?.message
      ? `<p class="form-error aliyun-qr-error">${esc(accountData.message)}</p>`
      : "";
    return `<div class="aliyun-profile">
      <div class="aliyun-profile-main">
        <div class="aliyun-profile-avatar">${avatar}</div>
        <div class="aliyun-profile-copy">
          <span class="eyebrow">ALIYUN DRIVE</span>
          <strong>${esc(name)}</strong>
          <small>UID ${esc(account.user_id || "—")}</small>
        </div>
      </div>
      ${capacityHtml}
      ${warning}
      <div class="aliyun-qr-actions">
        <button class="btn btn-secondary btn-sm" type="button" data-action="refresh-aliyun-account">${icon("refresh", 15)}刷新资料</button>
        <button class="btn btn-secondary btn-sm" type="button" data-action="start-aliyun-qr">${icon("qrCode", 15)}重新扫码</button>
      </div>
    </div>`;
  }

  function aliyunConfigViewHtml() {
    const data = state.aliyun;
    if (!data) return loadingPanelHtml("正在读取阿里云盘配置…");
    const config = data.config || {};
    const qr = state.aliyunQr;
    const accountData = state.aliyunAccount;
    const account = accountData?.logged_in ? accountData.account : null;
    const qrActive = qr && ["waiting", "scanned"].includes(qr.status);
    const showProfile = Boolean(account && !qrActive);
    const profileData = account
      ? {
          ...accountData,
          message: [
            accountData?.message,
            qr && !qrActive ? qr.message : "",
          ]
            .filter(Boolean)
            .join("；"),
        }
      : accountData;
    const qrImage = qr
      ? qr.qr_image ||
        (qr.qr_link
          ? `<img src="https://api.qrserver.com/v1/create-qr-code/?size=240x240&data=${encodeURIComponent(qr.qr_link)}" alt="阿里云盘登录二维码">`
          : "")
      : "";
    const errorMessage = accountData?.message || qr?.message || "";
    let qrBody = "";
    if (qrActive) {
      qrBody = `<div class="p115-qr-image aliyun-qr-image">${qrImage}</div>
        <p class="aliyun-qr-status">${esc(qr.message || "请使用阿里云盘 App 扫码登录")}</p>
        <div class="aliyun-qr-actions">
          <button class="btn btn-secondary btn-sm" type="button" data-action="start-aliyun-qr">重新生成二维码</button>
          <button class="btn btn-ghost btn-sm" type="button" data-action="cancel-aliyun-qr">取消</button>
        </div>`;
    } else if (showProfile) {
      qrBody = aliyunAccountBodyHtml(profileData);
    } else {
      qrBody = `<div class="aliyun-qr-placeholder">${icon("qrCode", 56)}</div>
        ${errorMessage ? `<p class="form-error aliyun-qr-error">${esc(errorMessage)}</p>` : ""}
        <p class="aliyun-qr-status">${config.refresh_token_set ? "已保存阿里云盘登录凭据，可重新扫码更换账号。" : "使用阿里云盘 App 扫描二维码登录，登录成功后自动保存 Refresh Token。"}</p>
        <div class="aliyun-qr-actions">
          <button class="btn btn-primary" type="button" data-action="start-aliyun-qr">${icon("qrCode", 16)}${config.refresh_token_set ? "重新扫码" : "生成登录二维码"}</button>
        </div>`;
    }
    return `<div class="aliyun-account-layout">
      <div class="aliyun-grid">
      <section class="panel settings-card aliyun-qr-card">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("qrCode", 19)}</span>
            <div><h2>${showProfile ? "阿里云盘账号" : "阿里云盘扫码登录"}</h2><p>${showProfile ? "当前登录账号与空间使用情况" : "扫码确认后自动获取并保存 Refresh Token"}</p></div>
          </div>
          <span class="badge ${config.refresh_token_set ? "badge-success" : "badge-muted"}">${config.refresh_token_set ? "已配置" : "未配置"}</span>
        </div>
        <div class="aliyun-qr-body">${qrBody}</div>
      </section>
      <section class="panel settings-card settings-card-wide">
        <div class="card-title-row">
          <div class="card-title">
            <span class="card-title-icon">${icon("download", 19)}</span>
            <div><h2>转存下载配置</h2><p>配置 115 转存目标与自动整理选项，也可以手动填写 Refresh Token。</p></div>
          </div>
        </div>
        <form id="aliyun-config-form" class="form-stack" novalidate>
          <div class="field">
            <label for="aliyun-default-folder">阿里云盘默认目录</label>
            <div class="path-input-row">
              <input id="aliyun-default-folder" name="default_folder" type="text" value="${esc(config.default_folder || "")}" placeholder="/影视资源" spellcheck="false" autocomplete="off">
              <button class="btn btn-secondary path-browse-btn" type="button" data-action="browse-directory" data-kind="aliyun" data-target="aliyun-default-folder">${icon("folder", 15)}<span>浏览</span></button>
            </div>
            <span class="help">用于查找待转存的阿里云盘文件或目录。</span>
          </div>
          <div class="field">
            <label for="aliyun-target-path">115 转存目标路径</label>
            <input id="aliyun-target-path" name="target_path" type="text" value="${esc(config.target_path || "")}" placeholder="/影视整理/等待整理" spellcheck="false" autocomplete="off">
            <span class="help">阿里云盘内容转存到 115 后再由媒体整理识别。</span>
          </div>
          <div class="toggle-group">
            <label class="toggle-row">
              <span class="toggle-copy"><strong>转存后自动整理</strong><small>转入 115 后自动触发媒体整理，识别并归档到媒体库。</small></span>
              <input id="aliyun-auto-transfer" name="auto_transfer" type="checkbox" ${config.auto_transfer ? "checked" : ""}>
              <span class="switch" aria-hidden="true"></span>
            </label>
          </div>
          <div class="form-error" id="aliyun-config-error" role="alert" hidden></div>
          <div class="form-actions">
            <button class="btn btn-primary" type="submit">${icon("save", 16)}保存转存配置</button>
          </div>
        </form>
      </section>
      </div>
    </div>`;
  }

  function p115ViewHtml() {
    const tab = state.accountTab === "aliyun" ? "aliyun" : "p115";
    const tabs = [
      ["p115", "user", "115 网盘"],
      ["aliyun", "download", "转存下载"],
    ];
    const tabsHtml = tabs
      .map(
        ([key, iconName, label]) =>
          `<button class="sync-tab settings-tab ${tab === key ? "active" : ""}" type="button" role="tab" aria-selected="${tab === key}" data-action="switch-account-tab" data-tab="${key}">${icon(iconName, 16)}<span><strong>${esc(label)}</strong></span></button>`
      )
      .join("");
    let content = "";
    if (tab === "aliyun") {
      content = aliyunConfigViewHtml();
    } else {
      const account = state.p115;
      if (!account) content = loadingPanelHtml("正在读取 115 账号信息…");
      else if (!account.logged_in) {
        content = `<div class="p115-grid">${p115LoginCardHtml(account)}${p115GuideCardHtml()}</div>`;
      } else {
        content = `<div class="p115-grid">${p115ProfileCardsHtml(account)}</div>`;
      }
    }
    return `<div class="account-page"><div class="settings-tabbar account-tabs">${tabsHtml}</div>${content}</div>`;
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
      html: `退出后，115 同步扫描和 6086 播放网关换链会暂停，已生成的 <code>.strm</code> 文件仍会保留。之后可以重新扫码登录。`,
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

  function stopAliyunPolling() {
    if (state.aliyunQrTimer) {
      window.clearTimeout(state.aliyunQrTimer);
      state.aliyunQrTimer = null;
    }
    state.aliyunQrPolling = false;
  }

  function scheduleAliyunPolling(delay = 1600) {
    if (
      !state.user ||
      state.view !== "p115" ||
      state.accountTab !== "aliyun" ||
      !state.aliyunQr ||
      !["waiting", "scanned"].includes(state.aliyunQr.status)
    ) {
      return;
    }
    window.clearTimeout(state.aliyunQrTimer);
    state.aliyunQrTimer = window.setTimeout(pollAliyunQr, delay);
  }

  let aliyunAccountRequest = 0;

  async function refreshAliyunAccount(options = {}) {
    const requestId = ++aliyunAccountRequest;
    let result;
    try {
      result = await api("/api/aliyun/account");
    } catch (error) {
      result = {
        logged_in: false,
        account: null,
        message: error.message || "读取阿里云盘账号资料失败",
      };
    }
    if (requestId !== aliyunAccountRequest) return null;
    state.aliyunAccount = result;
    if (
      options.render &&
      state.view === "p115" &&
      state.accountTab === "aliyun" &&
      state.user
    ) {
      render();
    }
    return result;
  }

  async function pollAliyunQr() {
    state.aliyunQrTimer = null;
    const qr = state.aliyunQr;
    if (
      !qr ||
      state.aliyunQrPolling ||
      state.view !== "p115" ||
      state.accountTab !== "aliyun" ||
      !state.user
    ) {
      return;
    }
    state.aliyunQrPolling = true;
    try {
      const result = await api(`/api/aliyun/qrcode/${qr.session_id}`);
      if (state.aliyunQr !== qr) return;
      if (result.status === "logged_in") {
        stopAliyunPolling();
        state.aliyunQr = null;
        state.aliyun = result.config || state.aliyun;
        state.aliyunAccount = null;
        showToast(result.message || "阿里云盘登录成功", "success");
        render();
        refreshAliyunAccount({ render: true });
        return;
      }
      const nextStatus = result.status || "error";
      const nextQr = { ...qr, status: nextStatus, message: result.message || qr.message || "" };
      state.aliyunQr = nextQr;
      if (["waiting", "scanned"].includes(nextStatus)) {
        if (nextStatus !== qr.status) render();
        scheduleAliyunPolling(1600);
        return;
      }
      render();
    } catch (error) {
      if (error.status === 401) return;
      if (state.aliyunQr === qr) {
        state.aliyunQr = { ...qr, status: "error", message: error.message || "阿里云盘登录状态查询失败" };
        render();
      }
    } finally {
      state.aliyunQrPolling = false;
    }
  }

  async function startAliyunQr(button) {
    if (button) setButtonBusy(button, true, "生成中…");
    try {
      const result = await api("/api/aliyun/qrcode", { method: "POST", body: {} });
      stopAliyunPolling();
      state.aliyunQr = {
        ...(result.qr || {}),
        status: "waiting",
        message: result.qr?.message || "请使用阿里云盘 App 扫码登录",
      };
      render();
      scheduleAliyunPolling(1500);
    } catch (error) {
      if (error.status !== 401) {
        showToast(error.message || "阿里云盘二维码生成失败", "error");
        if (button && document.body.contains(button)) setButtonBusy(button, false);
      }
    }
  }

  async function saveP115CheckinConfig(form) {
    const enabled = Boolean(form.querySelector("#p115-checkin-enabled")?.checked);
    const cron = String(form.querySelector("#p115-checkin-cron")?.value || "").trim() || "0 8 * * *";
    const errorEl = document.getElementById("p115-checkin-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    try {
      const data = await api("/api/p115/checkin/config", {
        method: "POST",
        body: { enabled, cron },
      });
      state.p115Checkin = data;
      showToast(enabled ? "115 每日签到已开启" : "115 每日签到已关闭", "success");
      render();
    } catch (error) {
      if (error.status === 401) return;
      const message = error.message || "115 签到设置保存失败";
      if (errorEl) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      } else {
        showToast(message, "error");
      }
      render();
    }
  }

  async function runP115Checkin(button) {
    if (button) setButtonBusy(button, true, "签到中…");
    try {
      const result = await api("/api/p115/checkin/run", { method: "POST", body: {} });
      try {
        state.p115Checkin = await api("/api/p115/checkin/config");
      } catch (error) {
        if (error.status === 401) return;
      }
      showToast(
        result.message || (result.success ? "115 签到成功" : "115 签到失败"),
        result.success ? "success" : "error"
      );
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message || "115 签到失败", "error");
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  async function saveAliyunConfig(form) {
    const autoTransfer = Boolean(form.querySelector("#aliyun-auto-transfer")?.checked);
    const defaultFolder = form.querySelector("#aliyun-default-folder")?.value.trim() || "";
    const targetPath = form.querySelector("#aliyun-target-path")?.value.trim() || "";
    const errorEl = document.getElementById("aliyun-config-error");
    if (errorEl) {
      errorEl.textContent = "";
      errorEl.hidden = true;
    }
    const button = form.querySelector('button[type="submit"]');
    if (button) setButtonBusy(button, true, "保存中…");
    try {
      const data = await api("/api/aliyun/config", {
        method: "POST",
        body: {
          auto_transfer: autoTransfer,
          default_folder: defaultFolder,
          target_path: targetPath,
        },
      });
      state.aliyun = data;
      const hasAliyunToken = Boolean(data?.config?.refresh_token_set);
      if (!hasAliyunToken) {
        aliyunAccountRequest += 1;
        state.aliyunAccount = null;
      }
      showToast("阿里云盘转存配置已保存", "success");
      render();
      if (hasAliyunToken) {
        refreshAliyunAccount({ render: true });
      }
    } catch (error) {
      if (error.status === 401) return;
      const message = error.message || "阿里云盘转存配置保存失败";
      if (errorEl) {
        errorEl.textContent = message;
        errorEl.hidden = false;
      } else {
        showToast(message, "error");
      }
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
  }

  // ------------------------------------------------------------------ view data

  async function loadViewData(view) {
    if (view === "dashboard") {
      const data = await api("/api/sync");
      state.dashboard = data;
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "sync") {
      const data = await api("/api/sync");
      state.sync = data;
      state.p115LoggedIn = Boolean(data.p115_logged_in);
      if (data.active_run_id) watchRun(data.active_run_id);
    } else if (view === "p115") {
      const [data, aliyunData, checkinData] = await Promise.all([
        api("/api/p115/account"),
        api("/api/aliyun/config"),
        api("/api/p115/checkin/config"),
      ]);
      state.p115 = data.account;
      state.aliyun = aliyunData;
      state.p115Checkin = checkinData;
      if (aliyunData?.config?.refresh_token_set) {
        refreshAliyunAccount({ render: true });
      } else {
        aliyunAccountRequest += 1;
        state.aliyunAccount = null;
      }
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
    } else if (view === "subscriptions") {
      const [subscriptionsData, subscriptionSettings, sourceCheckins, sourceHealth, browserStatus] = await Promise.all([
        api("/api/subscriptions"),
        api("/api/subscriptions/settings"),
        api("/api/subscriptions/checkins"),
        api("/api/subscriptions/health"),
        api("/api/subscriptions/browser/status"),
      ]);
      state.subscriptions = subscriptionsData;
      state.subscriptionSettings = subscriptionSettings;
      state.sourceCheckins = sourceCheckins;
      state.sourceHealth = sourceHealth;
      state.subscriptionBrowserDownload = browserStatus;
      state.subscriptionCaptcha = null;
      state.subscriptionSearched = false;
      state.subscriptionResults = [];
      state.subscriptionQuery = "";
      if (state.subscriptions.tmdb_configured) {
        state.subscriptionLoading = true;
        window.setTimeout(() => loadInitialSubscriptionDiscover(), 0);
      }
    } else if (view === "settings") {
      const settingsData = await api("/api/settings");
      setSettings(settingsData.settings);
    } else if (view === "notifications") {
      const data = await api("/api/notifications");
      state.notifications = data;
    } else if (view === "organizer") {
      const data = await api("/api/organizer");
      state.organizer = data;
    } else if (view === "scraper") {
      const [data, embyData] = await Promise.all([
        api("/api/scraper"),
        api("/api/emby/libraries"),
      ]);
      state.scraper = data;
      state.embyLibraries = embyData;
      state.embyMedia = null;
      window.setTimeout(() => loadEmbyMediaInfo(false), 0);
      if (data.running) watchScraper();
    } else if (view === "logs") {
      const data = await api("/api/logs?limit=300");
      state.logs = data;
      startLogsPolling();
    }
  }

  async function loadAndRender(view, showLoader = true) {
      if (!VIEW_META[view]) view = "dashboard";
      if (view !== "logs") stopLogsPolling();
      if (view !== "subscriptions") stopSubscriptionHero();
      if (state.user && state.view && state.view !== view && !state.loadingView) {
        state.scrollPositions = state.scrollPositions || {};
        state.scrollPositions[state.view] = Math.round(window.scrollY || 0);
      }
      const token = ++state.loadToken;
    state.view = view;
    state.loadError = null;
      if (view !== "p115" && state.p115Qr) {
        stopP115Polling();
        state.p115Qr = null;
      }
      if (view !== "p115") {
        stopAliyunPolling();
        state.aliyunQr = null;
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
    restoreViewScroll(view);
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
        const isSyncRun =
          run.mode === "sync_full" || run.mode === "sync_incremental";
        if (!isSyncRun) {
          showToast(`「${run.library_name}」${modeLabel(run)}${statusText}：${run.message || "已结束"}`, toastType);
        }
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
    state.runs = [];
    state.p115 = null;
    state.p115Qr = null;
    state.p115LoggedIn = false;
    if (state.boot) state.boot.initialized = true;
    history.replaceState(null, "", location.pathname);
    render();
    showToast("已退出登录", "info");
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
      ["metatube_server", "metatube_token"],
      "metatube-form-error",
      "MetaTube 设置已保存"
    );
  }

  async function testMetatubeSettings(button) {
    const form = document.getElementById("metatube-form");
    if (!form) return;
    const metatube_server = form.elements.metatube_server.value.trim();
    const metatube_token = form.elements.metatube_token.value.trim();
    if (!metatube_server) {
      showToast("请先填写 MetaTube 服务地址", "warning");
      return;
    }
    if (button) setButtonBusy(button, true, "测试中…");
    try {
      const result = await api("/api/settings/metatube/test", {
        method: "POST",
        body: { metatube_server, metatube_token },
      });
      const saved = await api("/api/settings");
      setSettings(saved.settings);
      showToast(result.message || "MetaTube 连接成功", "success");
      render();
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    } finally {
      if (button && document.body.contains(button)) setButtonBusy(button, false);
    }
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
      section.delete_files = form.elements.delete_files?.checked === true;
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
        min_video_size_mb: value("min_video_size_mb") || "0",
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
      mode: form.querySelector('input[name="mode"]:checked')?.value || "off",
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
        method: "POST",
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
        state.organizer = result.organizer || await api("/api/organizer");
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
    updateRenameTokenAvailability(input);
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
    if (target.value.includes(token)) return;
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

  const LOG_SOURCE_LABELS = {
    organizer: "媒体整理",
    transfer: "资源转存",
    p115: "115 网盘",
    aliyun: "阿里云盘",
    alist: "AList",
    scraper: "影视刮削",
    subscription: "影视订阅",
    checkin: "影视签到",
    generate: "生成任务",
    sync: "媒体同步",
    notifications: "消息通知",
    emby: "Emby",
    settings: "系统设置",
    system: "系统",
    web: "接口",
    api: "接口",
  };
  const LOG_LEVEL_LABELS = {
    info: "信息",
    success: "成功",
    warning: "警告",
    error: "错误",
  };
  const LOG_CONSOLE_LEVELS = {
    info: "INFO",
    success: "SUCCESS",
    warning: "WARN",
    error: "ERROR",
  };

  function compactLogLine(line) {
    const text = String(line || "").trim();
    if (!text) return "";
    const arrowIndex = text.indexOf("→");
    const body = arrowIndex >= 0 ? text.slice(0, arrowIndex) : text;
    const tail = arrowIndex >= 0 ? text.slice(arrowIndex) : "";
    const compact = body.replace(/\s+/g, "").toLowerCase();
    if (/^(s\d{1,2}e\d{1,3})(,s\d{1,2}e\d{1,3}){2,}$/.test(compact)) {
      const seasons = new Map();
      for (const part of compact.split(",")) {
        const match = part.match(/^s(\d+)e(\d+)$/);
        if (!match) continue;
        const season = Number(match[1]);
        if (!seasons.has(season)) seasons.set(season, new Set());
        seasons.get(season).add(Number(match[2]));
      }
      const rendered = [];
      for (const [season, values] of [...seasons.entries()].sort((a, b) => a[0] - b[0])) {
        const episodes = [...values].sort((a, b) => a - b);
        const ranges = [];
        let start = episodes[0];
        let previous = episodes[0];
        for (const value of episodes.slice(1)) {
          if (value === previous + 1) {
            previous = value;
            continue;
          }
          ranges.push([start, previous]);
          start = value;
          previous = value;
        }
        ranges.push([start, previous]);
        const pad = (value) => String(value).padStart(2, "0");
        const rangeText = ranges.map(([from, to]) => from === to ? `E${pad(from)}` : `E${pad(from)}–E${pad(to)}`).join("、");
        const gaps = [];
        for (let index = 1; index < ranges.length; index += 1) {
          const previousEnd = ranges[index - 1][1];
          const nextStart = ranges[index][0];
          if (nextStart > previousEnd + 1) gaps.push([previousEnd + 1, nextStart - 1]);
        }
        const gapText = gaps.map(([from, to]) => from === to ? `E${pad(from)}` : `E${pad(from)}–E${pad(to)}`).join("、");
        const count = episodes.length;
        const info = count > 1 ? `共 ${count} 集${gaps.length ? `；缺少 ${gapText}` : ""}` : (gaps.length ? `缺少 ${gapText}` : "");
        rendered.push(`第 ${season} 季 ${rangeText}${info ? `（${info}）` : ""}`);
      }
      return rendered.join(" / ") + tail;
    }
    return text;
  }

  function logMatchesFilters(log) {
    const filters = state.logFilters || {};
    const level = ["info", "success", "warning", "error"].includes(log.level) ? log.level : "info";
    if (filters.level && level !== filters.level) return false;
    const source = String(log.source || "system");
    if (filters.source && source !== filters.source) return false;
    const query = String(filters.query || "").trim().toLowerCase();
    if (query) {
      const sourceLabel = LOG_SOURCE_LABELS[source] || source;
      const haystack = [log.message, log.detail, source, sourceLabel, LOG_LEVEL_LABELS[level]].join(" ").toLowerCase();
      if (!haystack.includes(query)) return false;
    }
    return true;
  }

  function logConsoleLineHtml(log) {
    const level = ["info", "success", "warning", "error"].includes(log.level) ? log.level : "info";
    const sourceKey = String(log.source || "system");
    const source = LOG_SOURCE_LABELS[sourceKey] || sourceKey;
    const detailText = String(log.detail || "").trim();
    const lines = detailText.split(/\r?\n/).map(compactLogLine).filter(Boolean);
    const detailHtml = lines.length
      ? `<div class="log-console-detail">${lines.map((line) => `<div class="log-console-detail-line">${esc(line)}</div>`).join("")}</div>`
      : "";
    return `<div class="log-console-line log-console-${level}" data-log-id="${esc(log.id || "")}"><span class="log-console-time">${esc(formatDateTime(log.created_at, true))}</span> <span class="log-console-level">${esc(LOG_CONSOLE_LEVELS[level] || String(level).toUpperCase())}</span> <span class="log-console-source">[${esc(source)}]</span> <span class="log-console-message">${esc(log.message || "")}</span>${detailHtml}</div>`;
  }

  function logsTextHtml(logs) {
    if (!logs.length) {
      return `<div class="log-empty"><span class="log-empty-icon">${icon("clock", 22)}</span><strong>暂无日志</strong><p>项目的处理开始后会显示在这里。</p></div>`;
    }
    const filtered = logs.filter(logMatchesFilters);
    if (!filtered.length) {
      return `<div class="log-empty"><span class="log-empty-icon">${icon("search", 22)}</span><strong>没有匹配的日志</strong><p>可以调整级别、来源或搜索关键词。</p><button class="btn btn-secondary btn-sm" type="button" data-action="clear-log-filters">清除筛选</button></div>`;
    }
    return filtered.map(logConsoleLineHtml).join("");
  }

  function updateLogsDom(data) {
    state.logs = data;
    if (state.view !== "logs") return;
    const textEl = document.getElementById("logs-text");
    const metaEl = document.getElementById("logs-meta");
    const summaryEl = document.getElementById("logs-summary");
    const logs = Array.isArray(data.logs) ? data.logs : [];
    const filtered = logs.filter(logMatchesFilters);
    const renderKey = JSON.stringify([logs.map((log) => [log.id, log.level, log.message, log.detail]), state.logFilters]);
    if (textEl && state.logRenderKey !== renderKey) {
      const scrollTop = textEl.scrollTop;
      textEl.innerHTML = logsTextHtml(logs);
      textEl.scrollTop = scrollTop;
      state.logRenderKey = renderKey;
    }
    if (metaEl) {
      metaEl.textContent = `控制台模式，共 ${data.total ?? logs.length} 条，实时刷新，显示最近 ${logs.length} 条，最新在前`;
    }
    if (summaryEl) {
      const active = state.logFilters.level || state.logFilters.source || state.logFilters.query;
      summaryEl.textContent = active ? `筛选结果 ${filtered.length} / ${logs.length} 条` : `当前显示 ${logs.length} 条`;
    }
    document.querySelectorAll("[data-log-count]").forEach((el) => {
      const key = el.dataset.logCount || "";
      el.textContent = key === "all" ? String(logs.length) : String(logs.filter((log) => (["info", "success", "warning", "error"].includes(log.level) ? log.level : "info") === key).length);
    });
  }

  function stopLogsPolling() {
    if (state.logsTimer) {
      window.clearTimeout(state.logsTimer);
      state.logsTimer = null;
    }
  }

  function startLogsPolling() {
    stopLogsPolling();
    const tick = async () => {
      if (state.view !== "logs") return;
      try {
        const data = await api("/api/logs?limit=300");
        if (state.view !== "logs") return;
        updateLogsDom(data);
      } catch (error) {
        if (error.status === 401) return;
      }
      if (state.view === "logs") {
        state.logsTimer = window.setTimeout(tick, 1500);
      }
    };
    state.logsTimer = window.setTimeout(tick, 1500);
  }

  async function openLogs() {
    if (state.view === "logs") {
      await refreshLogsPage();
      return;
    }
    location.hash = "#/logs";
  }

  async function refreshLogsPage() {
    try {
      const data = await api("/api/logs?limit=300");
      updateLogsDom(data);
      if (state.view === "logs" && !document.getElementById("logs-text")) render();
      showToast("日志已刷新", "success");
    } catch (error) {
      if (error.status !== 401) showToast(error.message, "error");
    }
  }

  function clearLogs() {
    openConfirm({
      title: "清空日志",
      html: `将删除全部日志记录，清空后页面会从空白开始实时接收新日志。`,
      confirmLabel: "清空日志",
      danger: true,
      onConfirm: async () => {
        await api("/api/logs/clear", { method: "POST", body: {} });
        updateLogsDom({ logs: [], total: 0 });
        showToast("日志已清空", "success");
      },
    });
  }

  function logsViewHtml() {
    const data = state.logs;
    if (!data) return loadingPanelHtml("正在加载日志…");
    state.logRenderKey = "";
    const logs = Array.isArray(data.logs) ? data.logs : [];
    const levelOptions = [["all", "全部"], ["info", "信息"], ["success", "成功"], ["warning", "警告"], ["error", "错误"]];
    const activeLevel = state.logFilters.level || "all";
    const sourceOptions = Object.entries(LOG_SOURCE_LABELS).map(([key, label]) => `<option value="${esc(key)}" ${state.logFilters.source === key ? "selected" : ""}>${esc(label)}</option>`).join("");
    return `<section class="panel settings-card settings-card-wide logs-page">
      <div class="card-title-row">
        <div class="card-title">
          <span class="card-title-icon">${icon("clock", 19)}</span>
          <div><h2>日志</h2><p id="logs-meta">控制台模式，共 ${esc(data.total ?? logs.length)} 条，实时刷新，显示最近 ${esc(logs.length)} 条，最新在前</p></div>
        </div>
        <div class="form-actions">
          <button class="btn btn-secondary btn-sm" type="button" data-action="refresh-logs">${icon("refresh", 14)}刷新</button>
          <button class="btn btn-danger btn-sm" type="button" data-action="clear-logs">${icon("trash", 14)}清空</button>
        </div>
      </div>
      <div class="log-toolbar">
        <label class="log-search-box">${icon("search", 15)}<input id="logs-search" type="search" placeholder="搜索日志内容、来源或详情…" value="${esc(state.logFilters.query || "")}" autocomplete="off"></label>
        <label class="log-source-select"><span>来源</span><select id="logs-source-filter" aria-label="按来源筛选"><option value="">全部来源</option>${sourceOptions}</select></label>
      </div>
      <div class="log-level-filters" role="group" aria-label="按级别筛选">
        ${levelOptions.map(([key, label]) => `<button class="log-filter-chip ${activeLevel === key ? "active" : ""}" type="button" data-action="filter-logs-level" data-level="${key === "all" ? "" : key}">${label}<span data-log-count="${key}">${key === "all" ? logs.length : logs.filter((log) => (["info", "success", "warning", "error"].includes(log.level) ? log.level : "info") === key).length}</span></button>`).join("")}
      </div>
      <div class="log-summary" id="logs-summary"></div>
      <div class="log-text log-timeline" id="logs-text">${logsTextHtml(logs)}</div>
    </section>`;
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

  document.addEventListener("pointerdown", (event) => {
    const target = event.target instanceof Element ? event.target : null;
    const overlay = target?.closest(".guanying-captcha-overlay");
    if (!overlay || !(event instanceof PointerEvent)) return;
    event.preventDefault();
    handleGuanyingCaptchaClick(event, overlay);
  });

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
      case "toggle-sidebar":
        state.sidebarCollapsed = !state.sidebarCollapsed;
        saveUiPrefs();
        render();
        break;
      case "close-modal":
        state.subscriptionCaptcha = null;
        closeModal();
        renderModal();
        break;
      case "logout":
        await handleLogout(actionEl);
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
      case "switch-account-tab":
        state.accountTab = actionEl.dataset.tab === "aliyun" ? "aliyun" : "p115";
        if (state.accountTab !== "aliyun") {
          stopAliyunPolling();
          state.aliyunQr = null;
        }
        render();
        break;
      case "add-subscription":
        await addSubscription(actionEl);
        break;
      case "remove-subscription":
        await removeSubscription(actionEl);
        break;
      case "subscription-filter": {
        const filterKey = actionEl.dataset.filter || "all";
        const filterValue = actionEl.dataset.value || "";
        if (["all", "movie", "tv"].includes(filterKey)) {
          state.subscriptionMediaType = filterKey;
        } else if (["genre", "country", "year", "language"].includes(filterKey)) {
          const stateKey = {
            genre: "subscriptionGenre",
            country: "subscriptionCountry",
            year: "subscriptionYear",
            language: "subscriptionLanguage",
          }[filterKey];
          state[stateKey] = filterValue;
        }
        await runSubscriptionDiscover();
        break;
      }
      case "switch-subscription-tab": {
        const nextTab = ["subscriptions", "adult", "following", "automation", "sources"].includes(actionEl.dataset.tab)
          ? actionEl.dataset.tab
          : "subscriptions";
        state.subscriptionTab = nextTab;
        render();
        break;
      }
      case "refresh-following":
        await refreshFollowingSubscriptions(actionEl);
        break;
      case "check-subscription-now":
        await checkSubscriptionNow(actionEl, actionEl.dataset.id || "");
        break;
      case "toggle-subscription-complete":
        await toggleSubscriptionCompleted(
          actionEl,
          actionEl.dataset.id || "",
          actionEl.dataset.completed === "true"
        );
        break;
      case "adult-subscribe-result":
        await subscribeAdultCode(actionEl, actionEl.dataset.code || "");
        break;
      case "adult-filter": {
        const key = actionEl.dataset.filter || "";
        const value = actionEl.dataset.value || "";
        if (key === "year") state.adultFilterYear = value;
        else if (key === "genre") state.adultFilterGenre = value;
        else if (key === "studio") state.adultFilterStudio = value;
        else if (key === "actress") state.adultFilterActress = value;
        else if (key === "series") state.adultFilterSeries = value;
        else if (key === "censored") state.adultFilterCensored = value;
        render();
        break;
      }
      case "clear-adult-search":
        clearAdultSearch();
        break;
      case "select-subscription-automation": {
      const nextSection = ["check", "filters", "notify", "transfer"].includes(
          actionEl.dataset.section
        )
          ? actionEl.dataset.section
          : "check";
        state.subscriptionAutomationSection = nextSection;
        const form = actionEl.closest("#subscription-automation-form");
        if (form) {
          form.querySelectorAll("[data-automation-section]").forEach((panel) => {
            panel.hidden = panel.dataset.automationSection !== nextSection;
          });
          form.querySelectorAll(".automation-nav-item").forEach((item) => {
            item.classList.toggle("active", item.dataset.section === nextSection);
          });
        }
        break;
      }
      case "check-subscription-browser":
        await checkSubscriptionBrowser(actionEl);
        break;
      case "download-subscription-browser":
        await downloadSubscriptionBrowser(actionEl);
        break;
      case "select-subscription-source":
        state.subscriptionSourceKey = actionEl.dataset.source || "";
        if (state.subscriptionSourceKey !== "观影") state.subscriptionCaptcha = null;
        render();
        break;
      case "test-subscription-source":
        await testSubscriptionSource(actionEl);
        break;
      case "run-source-checkin":
        await runSourceCheckin(actionEl.dataset.source || "", actionEl);
        break;
      case "set-checkin-mode":
        await setSourceCheckinMode(actionEl.dataset.source || "", actionEl.dataset.mode || "", actionEl);
        break;
      case "close-subscription-captcha":
        state.subscriptionCaptcha = null;
        renderModal();
        break;
      case "guanying-captcha-verify":
        await verifyGuanyingCaptcha(actionEl);
        break;
      case "guanying-captcha-refresh":
        await refreshGuanyingCaptcha(actionEl);
        break;
      case "view-subscription-detail":
        await openSubscriptionDetail(actionEl);
        break;
      case "select-detail-source":
        if (state.modal?.type === "subscription-detail") {
          state.modal.activeSource = actionEl.dataset.source || "";
          state.modal.qualityFilter = "";
          state.modal.resetModalScroll = true;
          renderModal();
        }
        break;
      case "select-detail-quality":
        if (state.modal?.type === "subscription-detail") {
          const quality = actionEl.dataset.quality || "";
          state.modal.qualityFilter = quality;
          renderModal();
          window.requestAnimationFrame(() => {
            const button = [
              ...document.querySelectorAll(
                ".subscription-detail-quality-tab"
              ),
            ].find((item) => (item.dataset.quality || "") === quality);
            if (button) button.focus({ preventScroll: true });
          });
        }
        break;
      case "transfer-subscription-resource":
        await transferSubscriptionResource(actionEl);
        break;
      case "unlock-transfer-subscription-resource":
        await unlockTransferSubscriptionResource(actionEl);
        break;
      case "save-subscription-automation":
        await saveSubscriptionAutomation(actionEl);
        break;
      case "subscription-hero-prev":
      case "subscription-hero-next": {
        const count = Math.min(6, state.subscriptionTrending?.items?.length || 0);
        if (count > 0) {
          const step = actionEl.dataset.action === "subscription-hero-prev" ? -1 : 1;
          state.subscriptionHeroIndex = ((Number(state.subscriptionHeroIndex) || 0) + step + count) % count;
          render();
        }
        break;
      }
      case "subscription-hero-index": {
        const count = Math.min(6, state.subscriptionTrending?.items?.length || 0);
        const index = Number(actionEl.dataset.index);
        if (count > 0 && Number.isFinite(index)) {
          state.subscriptionHeroIndex = Math.max(0, Math.min(count - 1, index));
          render();
        }
        break;
      }
      case "clear-subscription-search":
        state.subscriptionQuery = "";
        await runSubscriptionDiscover();
        break;
      case "load-more-subscriptions":
        await runSubscriptionDiscover(true);
        break;
      case "scroll-trending": {
        const row = document.querySelector(".cinema-trend-row");
        if (row) row.scrollBy({ left: Number(actionEl.dataset.dir || 1) * 520, behavior: "smooth" });
        break;
      }
      case "open-aliyun-transfer":
        state.accountTab = "aliyun";
        if (state.view === "p115") render();
        else location.hash = "#/p115";
        break;
      case "start-aliyun-qr":
        await startAliyunQr(actionEl);
        break;
      case "refresh-aliyun-account":
        if (actionEl) setButtonBusy(actionEl, true, "刷新中…");
        await refreshAliyunAccount();
        render();
        if (state.aliyunAccount?.message) {
          showToast(
            state.aliyunAccount.message,
            state.aliyunAccount.logged_in ? "warning" : "error"
          );
        } else if (state.aliyunAccount?.logged_in) {
          showToast("阿里云盘账号资料已刷新", "success");
        }
        break;
      case "cancel-aliyun-qr":
        stopAliyunPolling();
        state.aliyunQr = null;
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
      case "apply-subscription-cron": {
        const input = document.getElementById("subscription-check-cron");
        if (input) {
          input.value = actionEl.dataset.cron || "";
          refreshSubscriptionCronPreview();
        }
        break;
      }
      case "start-sync-run":
        await startSyncRun(actionEl);
        break;
      case "start-scraper":
        await startScraperRun(
          document.getElementById("scraper-form"),
          actionEl
        );
        break;
      case "generate-emby-libraries":
        await generateEmbyLibraries(actionEl);
        break;
      case "emby-media-reload":
        await loadEmbyMediaInfo(true);
        break;
      case "emby-media-refresh":
        await completeEmbyMedia(actionEl, "refresh_libraries");
        break;
      case "emby-media-complete":
        await completeEmbyMedia(actionEl, "fill_missing");
        break;
      case "switch-scraper-tab":
        state.scraperTab = actionEl.dataset.tab === "emby" ? "emby" : "project";
        render();
        break;
      case "scraper-option": {
        const field = actionEl.dataset.field || "";
        const value = actionEl.dataset.value === "true";
        const form = actionEl.closest("#scraper-form");
        const input = form?.querySelector(`input[name="${field}"]`);
        if (input) input.checked = value;
        actionEl.closest(".scraper-segment")?.querySelectorAll(".scraper-segment-btn").forEach((button) => {
          button.classList.toggle("active", button === actionEl);
        });
        if (form) await saveScraperOptions(form, Boolean(state.scraper?.enabled));
        break;
      }
      case "toggle-scraper-enabled":
        await toggleScraperEnabled(actionEl);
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
      case "run-p115-checkin":
        await runP115Checkin(actionEl);
        break;
      case "retry-boot":
        state.bootError = null;
        state.boot = null;
        render();
        boot();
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
      case "test-metatube":
        await testMetatubeSettings(actionEl);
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
        await refreshLogsPage();
        break;
      case "clear-logs":
        clearLogs();
        break;
      case "filter-logs-level":
        state.logFilters.level = actionEl.dataset.level || "";
        render();
        break;
      case "clear-log-filters":
        state.logFilters = { level: "", source: "", query: "" };
        render();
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
    else if (form.id === "subscription-search-form")
      await searchSubscriptions(form);
    else if (form.id === "subscription-filter-form")
      await applySubscriptionFilters(form);
    else if (form.id === "subscription-settings-form")
      await saveSubscriptionSettings(form);
    else if (form.id === "adult-subscription-form")
      await addAdultSubscription(form);
    else if (form.id === "adult-search-form")
      await searchAdultSubscriptions(form, form.querySelector('button[type="submit"]'));
    else if (form.id === "adult-sources-form")
      await saveAdultSourceSettings(form);
    else if (form.id === "aliyun-config-form")
      await saveAliyunConfig(form);
    else if (form.id === "p115-checkin-form")
      await saveP115CheckinConfig(form);
    else if (form.id === "scraper-form")
      await startScraperRun(form, form.querySelector('button[type="submit"]'));
    else if (form.id === "password-form") await submitPassword(form);
    else if (form.id === "p115-qr-form") await submitP115Qr(form);
  });

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (target instanceof HTMLTextAreaElement && target.id === "organizer-category-yaml") {
      autoResizeYamlEditor(target);
      scheduleOrganizerYamlAnalysis("category");
      return;
    }
    if (target instanceof HTMLTextAreaElement && target.id === "organizer-wash-yaml") {
      autoResizeYamlEditor(target);
      scheduleOrganizerYamlAnalysis("wash");
      return;
    }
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
    if (target instanceof HTMLInputElement && target.id === "logs-search") {
      state.logFilters.query = target.value;
      updateLogsDom(state.logs || { logs: [], total: 0 });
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
    if (target instanceof HTMLInputElement && target.id === "source-checkin-cron") {
      window.clearTimeout(sourceCronPreviewTimer);
      sourceCronPreviewTimer = window.setTimeout(() => refreshSourceCronPreview(), 350);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "source-health-cron") {
      window.clearTimeout(sourceHealthCronPreviewTimer);
      sourceHealthCronPreviewTimer = window.setTimeout(
        () => refreshSourceHealthCronPreview(),
        350
      );
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      target.id === "subscription-check-cron"
    ) {
      window.clearTimeout(subscriptionCronPreviewTimer);
      subscriptionCronPreviewTimer = window.setTimeout(
        () => refreshSubscriptionCronPreview(),
        400
      );
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "strm-direct-domain") {
      updateStrmExample();
      return;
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

  document.addEventListener("input", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement)) return;
    if (!target.classList.contains("subscription-provider-input")) return;
    const card = target.closest(".subscription-provider-card");
    const name = card?.dataset.providerName || "";
    if (!name) return;
    const fields = {};
    card.querySelectorAll(".subscription-provider-input").forEach((input) => {
      const key = input.dataset.key || "";
      if (!key) return;
      fields[key] = input.type === "checkbox" ? Boolean(input.checked) : input.value.trim();
    });
    rememberProviderFields(name, fields);
    state.loginDirtyProviders.add(name);
    const loginButton = target.closest(".subscription-source-detail")?.querySelector('[data-action="test-subscription-source"]');
    if (loginButton) {
      loginButton.disabled = false;
      loginButton.removeAttribute("aria-label");
      loginButton.innerHTML = `${icon("user", 16)}重新登录`;
    }
  });

  document.addEventListener("change", async (event) => {
    const target = event.target;
    if (
      target instanceof HTMLSelectElement &&
      target.closest("#subscription-filter-form") &&
      target.name === "sort"
    ) {
      state.subscriptionSort = target.value || "popularity";
      await runSubscriptionDiscover();
      return;
    }
    if (target instanceof HTMLSelectElement && target.id === "adult-sort") {
      state.adultSort = ["title", "score", "newest"].includes(target.value) ? target.value : "newest";
      render();
      return;
    }
    if (target instanceof HTMLSelectElement && target.id === "logs-source-filter") {
      state.logFilters.source = target.value;
      updateLogsDom(state.logs || { logs: [], total: 0 });
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "source-checkin-toggle") {
      await saveSourceCheckin(target.dataset.source || "", target.checked, target);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "source-checkin-cron") {
      await saveSourceCheckinCron(target.dataset.source || "", target.value.trim(), target);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "source-health-toggle") {
      await saveSourceHealth(target.dataset.source || "", { enabled: target.checked }, target);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "source-health-cron") {
      await saveSourceHealth(target.dataset.source || "", { cron: target.value.trim() }, target);
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      (target.id === "p115-checkin-enabled" || target.id === "p115-checkin-cron")
    ) {
      await saveP115CheckinConfig(target.closest("#p115-checkin-form"));
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "scraper-enabled-toggle") {
      await saveScraperOptions(target.closest("#scraper-form"), target.checked, null, true);
      return;
    }
    if (target instanceof HTMLInputElement && target.id === "scraper-upload-toggle") {
      const form = target.closest("#scraper-form");
      await saveScraperOptions(form, Boolean(state.scraper?.enabled));
      showToast(target.checked ? "已启用刮削后上传到 115" : "已关闭刮削后上传到 115", "success");
      render();
      return;
    }
    if (
      target instanceof HTMLInputElement &&
      target.classList.contains("subscription-provider-enabled")
    ) {
      const card = target.closest(".subscription-provider-card");
      const providerName = card?.dataset.providerName || "";
      const toggle = target.closest(".subscription-provider-toggle");
      const label = toggle?.querySelector("span:not(.switch)");
      if (label) label.textContent = target.checked ? "已启用" : "未启用";
      document.querySelectorAll(".subscription-source-item").forEach((item) => {
        if ((item.dataset.source || "") !== providerName) return;
        const dot = item.querySelector(".subscription-source-dot");
        if (!dot) return;
        dot.classList.toggle("on", target.checked);
        dot.classList.toggle("off", !target.checked);
        dot.title = target.checked ? "已启用" : "未启用";
      });
      if (state.subscriptionSettings?.providers) {
        const provider = state.subscriptionSettings.providers.find(
          (item) => item.name === providerName
        );
        if (provider) provider.enabled = target.checked;
      }
      return;
    }
    if (target instanceof HTMLElement && target.closest("#strm-form")) {
      updateStrmExample();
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
    if (
      event.key === "Enter" &&
      event.target instanceof HTMLInputElement &&
      event.target.id === "source-checkin-cron"
    ) {
      event.preventDefault();
      event.target.blur();
      return;
    }
    if (
      event.key === "Enter" &&
      event.target instanceof HTMLInputElement &&
      event.target.id === "source-health-cron"
    ) {
      event.preventDefault();
      event.target.blur();
      return;
    }
    if (
      event.key === "Enter" &&
      event.target instanceof HTMLInputElement &&
      event.target.id === "subscription-check-cron"
    ) {
      event.preventDefault();
      event.target.blur();
      return;
    }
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
      if (raw && !/^#\/(dashboard|subscriptions|organizer|scraper|sync|p115|notifications|settings|logs)$/.test(raw)) {
      history.replaceState(null, "", "#/dashboard");
    }
    const next = viewFromHash();
    if (next === state.view && !state.loadingView) return;
    loadAndRender(next, true);
  });

  window.addEventListener("resize", () => {
    if (
      state.view === "organizer" &&
      (state.organizerTab === "category" || state.organizerTab === "wash")
    ) {
      autoResizeYamlEditors();
    }
  });

  window.addEventListener(
    "scroll",
    () => {
      if (!state.user || state.loadingView) return;
      window.clearTimeout(scrollSaveTimer);
      scrollSaveTimer = window.setTimeout(() => {
        if (!state.user || state.loadingView) return;
        state.scrollPositions = state.scrollPositions || {};
        state.scrollPositions[state.view] = Math.round(window.scrollY || 0);
        saveUiPrefs();
      }, 180);
    },
    { passive: true }
  );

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

  function readBootCache() {
    try {
      const raw = window.sessionStorage.getItem("strmbank_boot_cache_v1");
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (!data || Date.now() - Number(data.saved_at || 0) > 30 * 60 * 1000) return null;
      return data;
    } catch (error) {
      return null;
    }
  }

  function writeBootCache(bootstrap, me) {
    try {
      window.sessionStorage.setItem(
        "strmbank_boot_cache_v1",
        JSON.stringify({ bootstrap, me, saved_at: Date.now() })
      );
    } catch (error) {
      /* session storage may be unavailable */
    }
  }

  function clearBootCache() {
    try {
      window.sessionStorage.removeItem("strmbank_boot_cache_v1");
    } catch (error) {
      /* ignore */
    }
  }

  async function boot() {
    render();
    const cached = readBootCache();
    if (cached?.bootstrap?.initialized && cached?.me?.user) {
      state.boot = cached.bootstrap;
      applySession(cached.me);
      state.view = viewFromHash();
      state.loadingView = true;
      state.loadError = null;
      render();
    }
    try {
      const bootstrap = await api("/api/bootstrap", { skipAuth: true });
      state.boot = bootstrap;
      if (bootstrap.initialized) {
        try {
          const me = await api("/api/me", { skipAuth: true });
          applySession(me);
          writeBootCache(bootstrap, me);
        } catch (error) {
          if (error.status !== 401) throw error;
          state.user = null;
          state.csrf = null;
          clearBootCache();
        }
      } else {
        clearBootCache();
      }
      if (!state.user) {
        state.loadingView = false;
        render();
        return;
      }
      const initialView = viewFromHash();
      if (location.hash !== `#/${initialView}`) {
        history.replaceState(null, "", `#/${initialView}`);
      }
      state.view = initialView;
      state.loadingView = true;
      state.loadError = null;
      render();
      await loadAndRender(initialView, false);
    } catch (error) {
      state.bootError = error.message || "服务数据加载异常，请检查服务状态后重试";
      render();
    }
  }

  const AUTO_SAVE_SUBMIT_FORMS = new Set([
    "tmdb-form",
    "metatube-form",
    "proxy-form",
    "strm-form",
    "emby-form",
    "telegram-form",
    "wecom-form",
    "qq-form",
    "emby-notify-form",
    "organizer-directories-form",
    "organizer-rename-form",
    "organizer-category-form",
    "organizer-wash-form",
    "organizer-ai-form",
    "subscription-settings-form",
    "aliyun-config-form",
  ]);

  function wireAutoSaveScope(scope, save) {
    if (!scope || scope.dataset.autosaveBound === "1") return;
    scope.dataset.autosaveBound = "1";
    let dirty = false;
    const markDirty = () => {
      dirty = true;
    };
    scope.addEventListener("input", markDirty);
    scope.addEventListener("change", (event) => {
      markDirty();
      const target = event.target;
      const instant =
        target instanceof HTMLSelectElement ||
        (target instanceof HTMLInputElement &&
          (target.type === "checkbox" || target.type === "radio"));
      if (instant && scope.isConnected) {
        dirty = false;
        save();
      }
    });
    scope.addEventListener("click", (event) => {
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest("button")) markDirty();
    });
    scope.addEventListener("focusout", (event) => {
      const next = event.relatedTarget;
      if (next instanceof Node && scope.contains(next)) return;
      window.setTimeout(() => {
        if (!dirty || !scope.isConnected) return;
        dirty = false;
        save();
      }, 0);
    });
  }

  function setupAutoSaveForms(root) {
    root.querySelectorAll("form").forEach((form) => {
      if (AUTO_SAVE_SUBMIT_FORMS.has(form.id)) {
        form.querySelectorAll('button[type="submit"]').forEach((button) => button.remove());
        wireAutoSaveScope(form, () => form.requestSubmit());
        return;
      }
      if (form.id === "subscription-automation-form") {
        form.querySelector('[data-action="save-subscription-automation"]')?.remove();
        wireAutoSaveScope(form, () => saveSubscriptionAutomation(null));
        return;
      }
      if (form.id === "sync-config-form") {
        form.querySelector('[data-action="save-sync-config"]')?.remove();
        wireAutoSaveScope(form, () => saveSyncConfig({ showSuccess: true, rerender: true }));
        return;
      }
      if (form.id === "adult-sources-form") {
        wireAutoSaveScope(form, () => saveAdultSourceSettings(form));
      }
    });
    const cronButton = root.querySelector('[data-action="save-sync-cron"]');
    if (cronButton) {
      const scope = cronButton.closest(".sync-config-panel") || cronButton.parentElement;
      cronButton.remove();
      if (scope) wireAutoSaveScope(scope, () => saveSyncCron());
    }
  }

  function render() {
    const app = document.getElementById("app");
    if (!app) return;
    saveUiPrefs();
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
    setupAutoSaveForms(app);
    scheduleAdultBrowse();
    if (document.getElementById("subscription-check-cron")) {
      window.setTimeout(() => refreshSubscriptionCronPreview(), 0);
    }
    if (window.matchMedia("(max-width: 980px)").matches) {
      const nav = app.querySelector(".nav");
      const activeNav = nav?.querySelector(".nav-item.active");
      if (nav && activeNav) {
        nav.scrollLeft = Math.max(0, activeNav.offsetLeft - (nav.clientWidth - activeNav.clientWidth) / 2);
      }
    }
    if (
      state.view === "organizer" &&
      (state.organizerTab === "category" || state.organizerTab === "wash")
    ) {
      const yamlKind = state.organizerTab;
      window.setTimeout(() => {
        autoResizeYamlEditors();
        analyzeOrganizerYaml(yamlKind);
      }, 0);
    }
    if (state.view === "subscriptions") {
      window.setTimeout(scheduleSubscriptionHero, 0);
    }
    renderModal();
  }

  boot();
})();
