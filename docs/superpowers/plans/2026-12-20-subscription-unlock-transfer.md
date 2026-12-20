# 订阅解锁与自动转存 Implementation Plan（第二期）

**Goal:** 锁定 RE0/颠影资源可手动解锁并直接提交 115；后台可按积分上限自动解锁/转存。

**Architecture:** 在现有订阅自动化上增加 `transfer` 设置、来源解锁 helper、手动解锁 API、引擎自动转存分支；前端加「自动转存」标签和「解锁并转存」按钮。

**Spec:** `docs/superpowers/specs/2026-12-20-subscription-unlock-transfer-design.md`

## Global Constraints

- 手动解锁直接提交 115，不再多点一次。
- 自动解锁/转存默认关闭；只在后台新资源上生效；历史已处理资源不回溯。
- 自动解锁前必须 115 已登录；消耗积分超过设置上限（或关闭自动解锁）就跳过；未知积分按需要积分处理。
- 手动解锁不受积分上限限制，但仍检查 115 登录，避免解锁后无法提交。
- 解锁失败不静默；颠影人机验证过不去时明确报错。
- 沿用现有 `submit_subscription_resource` 的提交逻辑；不放松任何来源 URL 校验。

## Review Focus

- 积分安全：手动/自动解锁前 115 登录检查；上限/关闭/未知积分/免费资源的判断；失败不重复扣分；已处理 URL 去重。
- RE0/颠影来源解锁是否只访问本站安全路径；错误信息是否清楚；浏览器会话是否正确保存。
- 自动转存只处理新资源；成功提交通知事件、跳过/失败通知和日志；与 `max_resources` 及已处理集合一致。
- 手动解锁成功后直接提交；转存失败时保留解锁状态、不重复扣分。
- 设置默认关闭、校验、保存/回显；前端第六个标签和按钮切换后保存全部字段。

### Task 1: transfer 设置与来源项字段

- 设置：`transfer` 默认和校验；`subscriptionAutomationSection`/`sections` 加 `transfer`。
- 来源项：RE0 加 `unlock_points`/`unlock_id`/`unlock_key`；颠影加 `unlock_points`/`unlock_id`/`unlock_key`，锁定项 URL 指向 `/r/<key>`。
- 设置/字段测试先写先失败；实现后通过。

### Task 2: 来源解锁 helper

- `re0_browser_unlock`、`dian_browser_unlock`；来源 URL/标题匹配、点击、等待、读取链接；失败返回原因。
- 假浏览器/假 `_dian_call` 单测；先失败后实现。

### Task 3: 手动解锁 API 与直接提交

- 服务 `unlock_subscription_resource`；来源配置、浏览器配置/会话、115 登录检查、解锁、提交、已处理 URL 更新；web 路由。
- 测试 115 未登录、解锁失败、解锁成功提交、转存失败；前端按钮和 JS；手动转存也把 URL 记已处理。
- 前端处理：`subscriptionResourceActionHtml(item, subscription)`、`unlockTransferSubscriptionResource`、动作分发、CSS。

### Task 4: 后台自动转存

- `_check_subscription_once` 在 `auto_transfer` 打开时处理新项：直接提交；锁定按 `auto_unlock`/上限解锁后提交；115 未登录、解除失败、跳过进未处理；通知事件；返回 used。
- 115 未登录/上限/开关测试；通知事件；已有第一期行为回归测试。

### Task 5: 设置 UI、全量验证

- 新「自动转存」标签、字段、文案；保存 payload；无头浏览器检查。
- 全量测试 + `node --check`；评审；提交推送；Actions；部署说明。
