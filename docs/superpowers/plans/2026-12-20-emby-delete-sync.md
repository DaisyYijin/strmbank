# Emby 删除联动清理 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Emby 发出删除事件后，自动删除 Strmbank 对应同步条目的本地 STRM、本地影视目录和 115 源文件。

**Architecture:** 扩展现有 Emby Webhook，在后台队列中读取同步记录并按路径生成删除范围；先通过 115 客户端把源文件移入回收站，再清理本地文件和同步记录。路径规划放入独立的 `app/emby_delete.py`，Webhook 和删除编排留在 `AppService`。

**Tech Stack:** Python 3.11+、SQLite、现有 `p115client`、现有 Web 前端（原生 JavaScript）。

**Spec:** `docs/superpowers/specs/2026-12-20-emby-delete-sync-design.md`

## Global Constraints

- 不新增第三方依赖；115 删除复用 `p115client` 和现有登录态。
- 115 只移入回收站，不做彻底删除。
- 只处理当前 `media_sync_config.output_dir` 内的路径和 `media_sync_entries` 中的文件；不做模糊匹配。
- 不记录 Token、Cookie 或完整请求内容。
- 不处理阿里云盘源文件，不监听本地文件删除。
- 删除联动默认关闭；开启后任何 Emby 删除类事件都自动执行。
- 需求、设计、计划文档使用中文；代码标识符、提交信息使用英文。

## Review Focus

- Emby 事件路径不在同步输出目录内，或指向包含多个影视的共享目录：必须跳过或降级，不能误删其他影视。
- NFO、海报等 `kind=image/data` 同步记录：必须与影片/单集一起删除，避免下次全量同步重新下载。
- 115 删除失败：保留对应本地文件和同步记录，不能出现“115 已删但本地和记录已清”的错误状态。
- 重复的 Emby 事件、Emby 已先删掉本地文件：必须具备幂等行为，不因文件不存在而失败。
- 单集删除：不能递归删除整季或整剧目录，只能删除该集及其同名附属文件。

---

### Task 1: Emby 删除配置与事件字段

**Files:**
- Modify: `app/notifications.py`
- Modify: `tests/test_notifications.py`

**Interfaces:**
- Produces: `notifications.DEFAULT_NOTIFICATIONS["emby"]["delete_files"]`，默认 `False`。
- Produces: `notifications.merge_notification_config` 接受 Emby 的 `delete_files` 布尔值；仅开启删除联动时也生成 Webhook Token。
- Produces: `notifications.parse_emby_event` 返回额外字段 `item_type: str`、`path: str`、`item_name: str`、`season_number: int | None`。

- [ ] **Step 1: 写失败测试**

在 `tests/test_notifications.py` 增加：

```python
def test_emby_delete_files_generates_token_without_notification_enabled(self) -> None:
    config = notifications.merge_notification_config(
        None, {"emby": {"delete_files": True}}
    )
    self.assertFalse(config["emby"]["enabled"])
    self.assertTrue(config["emby"]["delete_files"])
    self.assertTrue(config["emby"]["token"])

def test_emby_deleted_event_exposes_item_type_and_path(self) -> None:
    event = notifications.parse_emby_event(
        {
            "Event": "library.deleted",
            "Item": {
                "Name": "第 1 集",
                "Type": "Episode",
                "Path": "/media/测试剧/S01E01.strm",
            },
        }
    )
    self.assertEqual(event["category"], "deleted")
    self.assertEqual(event["item_type"], "Episode")
    self.assertEqual(event["path"], "/media/测试剧/S01E01.strm")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_notifications.NotificationServiceTests tests.test_notifications.NotificationModuleTests -v`（如测试类名不同，使用包含这两个测试类的实际模块命令）
Expected: `delete_files`/`item_type`/`path` 相关断言失败。

- [ ] **Step 3: 实现配置和事件字段**

在 `app/notifications.py`：

- `DEFAULT_NOTIFICATIONS["emby"]` 增加 `"delete_files": False`。
- Emby 的合并分支读取 `delete_files`，用 `_as_bool` 校验。
- `_validate_emby` 改为 `enabled` 或 `delete_files` 任一为真时生成 Token。
- `parse_emby_event` 的普通事件返回值为：
  ```python
  "item_type": item_type,
  "path": str(item.get("Path") or item.get("path") or "").strip(),
  ```
  保留现有 `category`、`title`、`content` 字段。

- [ ] **Step 4: 运行测试确认通过**

Run: 上一步相同命令
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/notifications.py tests/test_notifications.py
git commit -m "feat: configure Emby delete synchronization"
```

### Task 2: 删除范围规划

**Files:**
- Create: `app/emby_delete.py`
- Create: `tests/test_emby_delete.py`

**Interfaces:**
- Consumes: `media_sync_entries` 行字段 `file_id`、`output_rel`、`kind`，以及同步配置的视频后缀集合（无点号，如 `{"mp4", "mkv"}`）。
- Produces:

```python
@dataclass(frozen=True)
class EmbyDeletePlan:
    entries: tuple[dict, ...]
    files: tuple[Path, ...]
    remove_dir: Path | None
    prune_empty_parents: bool

def plan_emby_delete(
    item_type: str,
    item_path: str,
    output_root: Path,
    entries: list[dict],
    video_extensions: set[str],
    *,
    season_number: int | None = None,
    item_name: str = "",
) -> EmbyDeletePlan | None:
```

- [ ] **Step 1: 写规划测试**

在 `tests/test_emby_delete.py` 使用临时目录和 `entry(file_id, output_rel, kind)` 辅助函数，覆盖：

```python
def test_movie_folder_plan_purges_directory_and_sidecar_rows(self):
    # movie/IDPC-018.strm + .nfo + poster.jpg
    # entries: video, data, image
    # plan.remove_dir == movie; plan.entries 包含 3 条

def test_flat_movie_event_only_deletes_matching_stem(self):
    # movies/A.strm 与 movies/B.strm 同目录
    # item_type=Movie, item_path=.../A.strm
    # plan.remove_dir is None; plan.entries 只包含 A 的记录

def test_episode_plan_keeps_other_episodes_and_includes_same_stem_sidecars(self):
    # show/Season 1/Show S01E01.strm、E01.nfo、E01-poster.jpg、E02.strm
    # plan.entries 只包含 E01 的 video/image/data；文件包含 E01.nfo/E01-poster.jpg；
    # E02.stat 和 E02.strm 保持不变；plan.remove_dir is None

def test_season_event_requires_a_season_directory(self):
    # item_type=Season；路径是 show/Season 1 时返回 plan；路径是 show 时返回 None

def test_series_plan_removes_whole_folder(self):
    # item_type=Series；路径是 show；多条 episode 记录；plan.remove_dir == show

def test_untracked_video_blocks_directory_removal(self):
    # 目录内存在未跟踪 .mkv 或 .strm 时，plan.remove_dir is None

def test_rejects_root_outside_path_unknown_type_and_symlink(self):
    # 输出根目录、目录外路径、空路径、Unknown 类型、符号链接都返回 None
```

    每个测试同时断言 `plan.entries` 的 `file_id` 集合和 `plan.files` 的路径集合；`plan.files` 只包含 `Path` 对象。

额外回归测试：`Spider` 与 `Spider-Man` 这类共享前缀的兄弟影视不能被当成附属文件；扁平剧集的 Season 事件带季号时必须限制到该季，Series 事件目录名必须与条目名匹配；已删除的电影目录不能误判为父目录。

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_emby_delete -v`
Expected: 因 `app.emby_delete` 不存在或规划函数未实现而失败。

- [ ] **Step 3: 实现规划模块**

`app/emby_delete.py` 只做纯路径规划，不读写数据库、不访问网络：

- `output_root` 与 `item_path` 都先 `resolve`；只允许位于输出根目录内且不等于根目录的路径。
- 目录路径使用 `relative_to`/路径前缀匹配；文件路径只精确匹配 `output_rel`。
- `Episode`：精确匹配该集，并纳入同目录同文件名主干的 `image`/`data` 行和未被同步记录跟踪的同名非视频附属文件；`prune_empty_parents=True`。
- `Movie`：文件路径取父目录为影视目录，目录路径直接使用。目录内只有一个 video 行且目录安全检查通过时，纳入目录下全部同步行并设置 `remove_dir`；否则只处理精确命中的记录及其同名附属文件，不递归删除目录。
- `Season`：事件路径必须是目录，且目录直属行中存在 video 记录；否则返回 `None`。`Series`：路径必须是目录。
- 目录安全检查：目录下不能有不在计划中的同步记录、未跟踪的 `.strm`/视频文件，且不能包含符号链接。
- `video_extensions` 不含点号；`.strm` 始终视为视频文件。
- 目录安全不满足时，`remove_dir=None`，只把已匹配的条目本地路径放入 `files`，并设置 `prune_empty_parents=False`。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_emby_delete -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/emby_delete.py tests/test_emby_delete.py
git commit -m "feat: plan Emby deletion scopes"
```

### Task 3: 115 源文件删除

**Files:**
- Modify: `app/cloud.py`
- Modify: `tests/test_cloud.py`

**Interfaces:**
- Produces: `delete_p115_files(cookies: str, file_ids: list[str]) -> None`。
- 使用 `_new_p115_client(cookies)` 和 `client.fs_delete(file_ids)`；异常转换为 `SourceError`，错误信息不包含 Cookie。

- [ ] **Step 1: 写失败测试**

在 `tests/test_cloud.py` 增加一个假客户端，记录 `fs_delete` 调用；用 `patch("app.cloud._new_p115_client", return_value=client)` 调用 `delete_p115_files("cookies", ["1", "2"])`，断言传入的 `file_ids`。再加一个 `fs_delete` 抛异常的测试，断言抛出 `SourceError`。

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_cloud -v`
Expected: `delete_p115_files` 不存在。

- [ ] **Step 3: 实现云删除辅助函数**

在 `app/cloud.py` 增加：

```python
def delete_p115_files(cookies: str, file_ids: list[str]) -> None:
    client = _new_p115_client(cookies)
    try:
        client.fs_delete(file_ids)
    except Exception as exc:  # noqa: BLE001
        raise SourceError(f"115 文件删除失败：{_p115_error(exc)}") from exc
```

不得调用 `_new_p115_client` 之外的持久化状态，也不得处理目录。

- [ ] **Step 4: 运行测试确认通过**

Run: `python3 -m unittest tests.test_cloud -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add app/cloud.py tests/test_cloud.py
git commit -m "feat: delete 115 source files for Emby events"
```

### Task 4: Webhook 队列与删除编排

**Files:**
- Modify: `app/service.py`
- Modify: `tests/test_notifications.py`
- Modify: `tests/test_emby_delete.py`（在 Task 2 基础上增加服务集成测试）

**Interfaces:**
- Consumes: `notifications.parse_emby_event` 的 `item_type`/`path`/`item_name`/`season_number`，`emby_delete.plan_emby_delete`，`cloud.delete_p115_files`。
- Produces:
  - `AppService._enqueue_emby_delete(event: dict) -> None`
  - `AppService._process_emby_delete_event(event: dict) -> None`
  - `handle_emby_webhook` 返回 `{"delete_queued": bool, ...}`；仅在 `delete_files` 开启且事件类别为 `deleted` 时排队。
  - 所有删除任务串行执行，持有 `run_lock` 和 `scraper_lock`；Webhook 请求不等锁。

- [ ] **Step 1: 写 Webhook 测试**

在 `tests/test_notifications.py` 增加：

```python
def test_emby_webhook_queues_delete_when_only_delete_files_enabled(self):
    saved = self.service.update_notifications(
        {"emby": {"delete_files": True}}
    )
    token = saved["notifications"]["emby"]["token"]
    with (
        patch.object(self.service, "_enqueue_emby_delete") as queue_delete,
        patch.object(self.service, "notify_event") as notify,
    ):
        result = self.service.handle_emby_webhook(
            token,
            {
                "Event": "library.deleted",
                "Item": {
                    "Name": "测试电影",
                    "Type": "Movie",
                    "Path": "/media/测试电影/测试电影.strm",
                },
            },
        )
    queue_delete.assert_called_once()
    notify.assert_not_called()
    self.assertTrue(result["delete_queued"])

def test_emby_webhook_does_not_queue_delete_when_toggle_off(self):
    # enabled=True, delete_files 未开启，library.deleted
    # assert _enqueue_emby_delete.not_called，notify 被调用，delete_queued is False
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python3 -m unittest tests.test_notifications -v`
Expected: `_enqueue_emby_delete` 或返回字段不存在。

- [ ] **Step 3: 实现队列与 Webhook 接入**

在 `app/service.py`：

- 导入 `queue` 和 `emby_delete`。
- `__init__` 初始化 `_emby_delete_queue = queue.Queue()`、`_emby_delete_worker_lock = threading.Lock()`、`_emby_delete_thread = None`。
- `_enqueue_emby_delete` 懒启动守护线程 `strmbank-emby-delete`，把事件放入队列；工作线程串行取出并调用 `_process_emby_delete_event`，异常记录日志，不抛出。
- `handle_emby_webhook`：`enabled` 和 `delete_files` 都关闭时继续 404；Token 校验保持不变；仅在 `enabled` 时通知，仅在 `delete_files` 且 `event["category"] == "deleted"` 时排队。
- Token 自动生成逻辑由 Task 1 完成。

- [ ] **Step 4: 写删除编排测试**

在 `tests/test_emby_delete.py` 增加 `EmbyDeleteServiceTests`：

```python
def test_process_movie_delete_removes_directory_cloud_and_rows(self):
    # 配置临时 output_dir；创建 movie/IDPC-018.strm、.nfo、poster.jpg；
    # 插入 3 条 media_sync_entries；patch p115_cookies 和 cloud.delete_p115_files；
    # 调用 _process_emby_delete_event({"item_type": "Movie", ...})
    # assert 目录不存在、3 条记录删除、cloud 调用包含 3 个 file_id

def test_process_episode_delete_keeps_other_episodes(self):
    # 同季两集；只删 E01；assert E02 和 E02 记录仍存在

def test_cloud_failure_keeps_local_file_and_sync_row(self):
    # patch cloud.delete_p115_files 抛 SourceError；assert 文件、记录、目录仍在

def test_duplicate_event_is_idempotent(self):
    # 连续调用两次；assert 第二次不再调用 cloud.delete_p115_files

def test_missing_p115_login_skips_delete(self):
    # patch p115_cookies 为空；assert 文件、记录仍在，不调用 cloud

def test_missing_local_file_still_removes_cloud_and_row(self):
    # 本地 STRM 已被 Emby 删除；仍调用 115 删除并清理同步记录

def test_emby_delete_queue_worker_processes_event(self):
    # patch _process_emby_delete_event，_enqueue_emby_delete 后等待线程调用
```

每个测试都用 `addCleanup(self.service.close)`，并用 `update_sync_config` 建立同步配置；同步条目通过 SQL 插入，测试中不要依赖真实 115 或网络。

- [ ] **Step 5: 实现删除编排**

`_process_emby_delete_event` 必须：

1. 读取当前同步配置和同步记录，按 Task 2 规划范围；无匹配则记录并返回。
2. 取得 `run_lock` 后再取得 `scraper_lock`，整个读取/删除/清理批次持有两把锁；不取得 `organizer_lock`。
3. 没有 115 登录态时记录日志并中止，不删除本地。
4. 逐条处理同步记录：调用 `cloud.delete_p115_files(cookies, [file_id])`；成功后删除本地 `output_dir / output_rel`（不存在视为成功），本地成功后删除该条 `media_sync_entries`；任何一步失败保留该条本地文件和记录，继续处理其他条目。
5. 所有匹配条目都成功后，删除 `plan.files` 中剩余的同名附属文件；如果 `plan.remove_dir` 存在，按安全路径删除整个目录；否则按 `prune_empty_parents` 清理空父目录。
6. 记录成功、跳过、失败日志；删除操作不抛出到 Webhook。

本地路径操作必须用 `Path.resolve()` 验证位于输出根目录内，拒绝符号链接和输出根目录本身。

- [ ] **Step 6: 运行服务测试**

Run: `python3 -m unittest tests.test_emby_delete tests.test_notifications -v`
Expected: PASS。

- [ ] **Step 7: 提交**

```bash
git add app/service.py tests/test_notifications.py tests/test_emby_delete.py
git commit -m "feat: process Emby deletions in the background"
```

### Task 5: 界面开关与文档

**Files:**
- Modify: `app/static/app.js`
- Modify: `README.md`

**Interfaces:**
- Emby Webhook 表单增加 `emby-notify-delete-files` 复选框，`name="delete_files"`；`notificationSectionFromForm` 为 Emby 提交 `delete_files`。

- [ ] **Step 1: 更新界面**

- 在 Emby 通知区域增加“删除联动”开关和警告，默认未勾选。
- 将启用通知的帮助改为说明通知与删除联动分别控制。
- `library.deleted` 的说明改为：媒体从媒体库移除；开启删除联动时会同时删除本地 STRM、目录和 115 源文件。
- 在 `notificationSectionFromForm` 的 Emby 分支加入：
  ```javascript
  section.delete_files = form.elements.delete_files?.checked === true;
  ```

- [ ] **Step 2: 验证前端语法**

Run: `node --check app/static/app.js`
Expected: 无输出、退出码 0。

如本地可启动 UI，打开「消息通知 → Emby」，确认开关渲染、保存请求带 `delete_files`、Webhook 地址仍显示。

- [ ] **Step 3: 更新 README**

在媒体整理/消息通知功能说明中补充：Emby 删除联动默认关闭，开启后 Emby 删除事件会清理本地 STRM、影视目录和 115 回收站源文件；只处理有同步记录的路径。

- [ ] **Step 4: 提交**

```bash
git add app/static/app.js README.md
git commit -m "docs: expose Emby delete synchronization setting"
```
