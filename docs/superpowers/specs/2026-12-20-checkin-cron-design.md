# RE0 / 颠影 签到 Cron 调度设计

## 意图

把 RE0、颠影的自动签到时间从 `HH:MM` 改为标准 5 段 Cron 表达式，并在签到设置下方显示未来 5 次运行时间。
沿用项目媒体同步已有的 Cron 实现与预览接口，不引入新依赖。

## 现状

- 签到配置保存在 meta 表 `re0_checkin_config` / `dian_checkin_config` 的 JSON 里：
  `enabled`、`time`（默认 `08:00`）、`mode`、`last_done`、`last_result`、`last_result_at`。
- 前端签到卡片用 `<input type="time">`，改动后 POST `/api/subscriptions/checkin/config`。
- 调度器 `_scheduled_checkins_tick` 在 `now.strftime("%H:%M") >= time` 时触发，并通过
  `_checkin_last_attempt` 做一小时内不重复尝试的限制；当天签到成功后不再自动执行。
- `app/cron.py` 已提供 5 段 Cron 校验、匹配和未来 N 次计算；媒体同步 UI 已使用
  `/api/sync/cron/preview` 和 `cronNextRunsHtml` 显示未来 5 次时间。

## 方案

1. **配置字段**：签到配置改用 `cron`，默认 `0 8 * * *`。读取旧配置时若没有 `cron` 而有
   `time`（`HH:MM`），自动转成 `分 时 * * *`，不需要手动迁移。`get_source_checkins` 返回
   `cron` 和 `cron_next_runs`（未来 5 次，ISO 字符串），不再返回 `time` / `hour`。
2. **保存与校验**：`update_source_checkin` 接受 `cron`，用 `normalize_cron_expression`
   规范化；空表达式或格式错误返回 400，错误码 `invalid_checkin_cron`，消息用现有中文提示。
3. **调度**：用 `cron_matches` 判断当前分钟；同一分钟只触发一次。保留原有兜底：当天 Cron
   的计划时间已过而今天还没签到成功时，距上次尝试满一小时再试一次；当天成功后不再执行；
   非计划日不会重试。阻塞（缺账号/浏览器）与并发锁逻辑不变。
4. **前端**：签到卡片的 `<input type="time">` 换成 Cron 文本框（占位 `0 8 * * *`），下方用
   现有预览接口实时显示未来 5 次运行时间；失焦或回车保存。初始列表直接用后端返回的
   `cron_next_runs`。时区行为与媒体同步一致：按容器本地时区调度，列表按浏览器本地时间显示。
5. **范围**：只改 RE0 / 颠影签到；115 签到、媒体同步 Cron、签到执行与日志逻辑不动。

## 非目标

- 不新增 Cron 解析库或签到专用预览接口（复用 `/api/sync/cron/preview`）。
- 不改变“当天只成功签到一次”的语义。

## 验证

- 后端单测：Cron 保存/规范化/非法拒绝、旧 `time` 迁移、未来 5 次计算、调度判断
  （计划分钟、同一分钟不重复、非计划日不重试、一小时重试、定时任务触发）。
- `node --check app/static/app.js`。
- 部署后人工查看签到卡片与未来 5 次列表。
