# Subscription Detail Quality Filter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 订阅详情弹窗后台加载其他来源时保持滚动位置，并让当前来源的画质分类可以点击筛选。

**Architecture:** 全部修改集中在 `app/static/app.js` 和 `app/static/styles.css`。在订阅详情弹窗状态中保存当前画质筛选值；渲染时只渲染选中的画质分组；`renderModal()` 在重绘前保存、重绘后恢复订阅详情内容区的 `scrollTop`，来源切换时显式回到顶部。

**Tech Stack:** 原生 JavaScript、现有 `renderModal()` / `subscriptionDetailModalHtml()`、现有分组函数 `subscriptionDetailGroups()`。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-quality-filter-design.md`

## Global Constraints

- 不改后端、API 和资源查询逻辑。
- 不改变来源优先级、资源操作按钮、其他弹窗的滚动行为。
- 继续使用现有 `subscriptionDetailGroups()` 的标签、排序和数量。
- 只有当前来源实际存在的画质分类才会生成按钮。
- 前端没有自动浏览器测试框架，验证命令为 `node --check app/static/app.js` 加手动检查。

## Review Focus

- 一个来源在后台查询完成、触发整个弹窗重绘时，用户已经滚动到的 `.modal-body` 位置必须保留。
- 用户切换来源时必须回到弹窗顶部，并把画质筛选重置为「全部」。
- 其他来源加载完成时，当前来源、当前画质筛选必须保留。
- 画质筛选按钮只列出当前来源实际存在的分类，带数量；只有一个分类时不显示筛选栏。
- 点击画质分类只显示该分类；选中的分类在来源数据更新后不存在时，回退到「全部」。

---

### Task 1: 详情弹窗画质筛选与滚动保持

**Files:**
- Modify: `app/static/app.js`
- Modify: `app/static/styles.css`

**Interfaces:**
- `state.modal.qualityFilter: string`，空字符串表示「全部」。
- `state.modal.resetModalScroll: boolean`，仅用于用户主动切换来源或新开弹窗时回到顶部。
- 新增动作 `select-detail-quality`，`data-quality` 为分类标签；空字符串代表「全部」。
- 详情弹窗新增 `.subscription-detail-quality-tabs` 和 `.subscription-detail-quality-tab.active`。

- [ ] **Step 1: 增加视图状态和重绘滚动保持**

在 `openSubscriptionDetail()` 初始化 `state.modal` 时增加：

```javascript
qualityFilter: "",
resetModalScroll: true,
```

在 `renderModal()` 替换 `root.innerHTML` 前保存：

```javascript
const previousDetailBody = root.querySelector(
  ".subscription-detail-modal .modal-body"
);
const previousDetailScrollTop = previousDetailBody
  ? previousDetailBody.scrollTop
  : 0;
```

替换后恢复：

```javascript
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
```

`select-detail-source` 分支中设置 `qualityFilter = ""` 和 `resetModalScroll = true` 后再调用 `renderModal()`；打开新的详情弹窗时也会通过初始化值回到顶部。

- [ ] **Step 2: 增加画质筛选按钮和渲染**

在 `subscriptionDetailModalHtml()` 的当前来源内容中，使用已有 `groups` 生成筛选栏：

```javascript
const selectedQuality = String(modal.qualityFilter || "");
const activeQuality = groups.some(([label]) => label === selectedQuality)
  ? selectedQuality
  : "";
const visibleGroups = activeQuality
  ? groups.filter(([label]) => label === activeQuality)
  : groups;
const qualityTabs = groups.length > 1
  ? `<div class="subscription-detail-quality-tabs" role="group" aria-label="画质分类">
      <button class="subscription-detail-quality-tab ${activeQuality ? "" : "active"}" type="button" aria-pressed="${!activeQuality}" data-action="select-detail-quality" data-quality="">全部 <span>${items.length}</span></button>
      ${groups.map(([label, rows]) => `<button class="subscription-detail-quality-tab ${activeQuality === label ? "active" : ""}" type="button" aria-pressed="${activeQuality === label}" data-action="select-detail-quality" data-quality="${esc(label)}">${esc(label)} <span>${rows.length}</span></button>`).join("")}
    </div>`
  : "";
```

把筛选栏放在当前来源标题下面、资源分组上面，并把分组渲染改为 `visibleGroups.map(...)`；`items.length` 为空时的空态保持不变。

在点击动作 `select-detail-source` 附近增加：

```javascript
case "select-detail-quality":
  if (state.modal?.type === "subscription-detail") {
    state.modal.qualityFilter = actionEl.dataset.quality || "";
    renderModal();
  }
  break;
```

- [ ] **Step 3: 增加筛选栏样式**

在 `styles.css` 的 `.subscription-detail-group` 附近增加：

```css
.subscription-detail-quality-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 8px 0 2px;
}
.subscription-detail-quality-tab {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--panel);
  color: var(--muted);
  font-size: 11.5px;
  cursor: pointer;
  transition: border-color .15s ease, background .15s ease, color .15s ease;
}
.subscription-detail-quality-tab span { color: var(--muted); font-size: 10.5px; }
.subscription-detail-quality-tab:hover { border-color: var(--line-strong); }
.subscription-detail-quality-tab.active {
  border-color: var(--accent);
  background: var(--accent-soft);
  color: var(--accent-strong);
}
.subscription-detail-quality-tab.active span { color: var(--accent-strong); }
```

- [ ] **Step 4: 验证语法和手动行为**

Run: `node --check app/static/app.js`
Expected: 退出码 0，无输出。

手动检查：
1. 打开含多个来源的订阅详情，滚动到资源列表中部；其他来源查询完成时位置保持。
2. 切换来源：回到弹窗顶部，筛选为「全部」。
3. 当前来源有多个分类时，筛选栏显示「全部」和各分类数量；点击某分类后只显示该分类，点击「全部」恢复。
4. 当前来源只有一个分类时不显示筛选栏；来源仍在加载、空或出错时不显示筛选栏。

- [ ] **Step 5: 提交**

```bash
git add app/static/app.js app/static/styles.css
git commit -m "feat: filter subscription detail by quality"
```
