# Strmbank｜影栈

自托管的 STRM 媒体库生成工具。把挂载在容器里的媒体目录扫描成 `.strm` 文件，支持直链与独立播放网关，自带中文管理后台、定时生成、任务记录和 Docker 多架构构建。

![Strmbank 管理后台概览](docs/screenshots/dashboard.png)

## 功能特性

- **首次部署设置管理员**：在 `.env` 中直接指定账号密码，首次启动自动创建；也可以留空密码，通过网页初始化向导建立管理员。
- **STRM 批量生成**：扫描 `/app/source` 下的视频文件，按原目录结构在 `/app/media` 生成 `.strm`，自动进行 URL 编码。
- **两种链接模式**：
  - 直链模式：`.strm` 写入「媒体源地址 + 相对路径」。
  - 播放网关：`.strm` 指向 `6086` 端口，由网关返回 `302` 跳转到真实媒体源。
- **增量更新与试运行**：内容未变化的文件自动跳过；正式写入前可先试运行查看新增、更新、删除数量。
- **安全清理**：只清理本媒体库记录在案、且源文件已移除的 STRM；扫描结果为零时保留全部现有文件，避免挂载掉线造成误删。
- **定时生成**：每个媒体库可设置独立的生成周期（分钟），后台调度器自动执行。
- **中文管理后台**：概览、媒体库卡片、任务记录与详情、站点品牌、自定义 Logo、密码修改。
- **为 Docker 设计**：`6060` 管理后台、`6086` 播放网关，SQLite 持久化，支持 `PUID/PGID`，GitHub Actions 构建 `linux/amd64` 与 `linux/arm64` 镜像并推送 GHCR。

## 界面预览

| 登录页 | 管理后台 |
| --- | --- |
| ![登录页](docs/screenshots/login.png) | ![管理后台](docs/screenshots/dashboard.png) |

## 工作方式

```text
                  ┌──────────────────────────────────────────┐
  浏览器 ───────▶ │ 6060  管理后台 / REST API                │
                  │        SQLite · 调度器 · STRM 生成器      │
                  │                                          │
  播放器 ───────▶ │ 6086  播放网关  /p/<库ID>/<相对路径>      │
                  └───────────────┬──────────────────────────┘
                                  │ 读取
                  /app/source (只读挂载) ──扫描──▶ /app/media/*.strm
```

- `6060`：中文管理后台与 API。
- `6086`：播放网关，只负责校验媒体库并返回 `302 Location`，实际播放由播放器向媒体源发起。
- 影栈扫描的是**容器内可见的目录**。云盘请先通过 rclone、CloudDrive2、AList/OpenList 本地挂载、NAS 共享等方式挂载到宿主机，再映射到 `/app/source`。

## 快速开始

环境要求：Docker Engine 与 Docker Compose v2（`docker compose`）。

### 1. 准备代码

```bash
git clone https://github.com/<your-name>/strmbank.git
cd strmbank
```

如果代码已在本地：

```bash
cd /path/to/strmbank
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

### 2. 编辑 `.env`

```dotenv
STRMBANK_IMAGE=strmbank:local

PUID=1000
PGID=1000
TZ=Asia/Shanghai

# 方式 A：首次启动直接创建管理员
STRMBANK_ADMIN_USERNAME=admin
STRMBANK_ADMIN_PASSWORD=ChangeMe-Str0ng

# 播放器能够访问到的 6086 地址（局域网 IP 或反代域名）
STRMBANK_GATEWAY_PUBLIC_URL=http://192.168.1.10:6086
```

管理员初始化有两种方式：

| 方式 | 做法 | 说明 |
| --- | --- | --- |
| A. 环境变量 | 在 `.env` 同时填写 `STRMBANK_ADMIN_USERNAME` 与 `STRMBANK_ADMIN_PASSWORD` | 首次启动且数据库中还没有管理员时自动创建。密码需 8–128 位并同时包含字母和数字。 |
| B. 网页向导 | 让 `STRMBANK_ADMIN_PASSWORD` 留空，启动后访问 `http://服务器IP:6060` | 首次打开会显示「建立你的影栈」页面，直接设置管理员账号、密码、站点名称和网关地址。 |

> 管理员创建完成后，数据库中的账号密码就是唯一凭据。之后再修改 `.env` 里的管理员环境变量，不会覆盖已有账号；请在后台「设置 → 管理员与安全」中修改密码。
>
> 初始化完成后，可以从 `.env` 中删除 `STRMBANK_ADMIN_PASSWORD`，不影响后续登录。

### 3. 准备目录

```bash
mkdir -p config media logo source
```

把媒体放到 `source/` 下，例如 `source/Movies`、`source/Series`；也可以把云盘挂载到 `source`。

### 4. 启动

本地构建并启动：

```bash
docker compose up -d --build
```

查看日志与状态：

```bash
docker compose ps
docker logs -f strmbank
```

打开后台：`http://服务器IP:6060`。

升级时保留 `config`、`logo`、`media`、`source` 就会保留配置与生成结果。

## 端口与目录映射

### 端口

| 宿主机 | 容器 | 用途 |
| --- | --- | --- |
| `6060` | `6060` | 管理后台与 API。建议只开放给内网或反向代理。 |
| `6086` | `6086` | 播放网关。只有使用「播放网关」模式的媒体库才需要播放器访问它。 |

### 目录

`docker-compose.yml` 默认映射：

| 宿主目录 | 容器目录 | 权限 | 是否必需 | 用途与建议 |
| --- | --- | --- | --- | --- |
| `./config` | `/app/config` | 读写 | 必需 | SQLite 数据库（管理员、会话、媒体库配置、任务记录）以及 SQLite 的 WAL/SHM 文件。 |
| `./media` | `/app/media` | 读写 | 必需 | 生成的 `.strm` 文件。一个媒体库对应一个独立子目录，例如 `/app/media/Movies`。**请勿只读挂载。** |
| `./logo` | `/app/logo` | 读写 | 建议 | 后台上传的自定义 Logo 文件。不映射时升级容器后回到内置 Logo。 |
| `./source` | `/app/source` | 只读 | 生成必需 | 被扫描的媒体源目录。推荐使用 `:ro`，让生成器只读取。 |

**不需要额外映射的目录：**

- 缓存：影栈不做转码、不抓取封面，没有缓存目录。
- 运行日志：统一输出到 stdout/stderr，使用 `docker logs -f strmbank` 查看，无需挂载日志目录。

**媒体分散在多个宿主机目录时**，可以分别挂到 `/app/source` 的子目录：

```yaml
volumes:
  - ./config:/app/config
  - ./media:/app/media
  - ./logo:/app/logo
  - /mnt/nas/Movies:/app/source/Movies:ro
  - /mnt/nas/Series:/app/source/Series:ro
  - /mnt/nas/Anime:/app/source/Anime:ro
```

此时媒体库的「源目录」填写 `/app/source/Movies`、`/app/source/Series` 等。

### 关于 PUID / PGID

容器入口脚本会在需要时把 `/app/config`、`/app/media`、`/app/logo` 的属主调整为 `PUID:PGID`，再以该用户身份启动服务。请把 `PUID/PGID` 设成 NAS 上拥有媒体目录的账号（Linux 常用 `1000:1000`），并确保该用户对 `/app/source` 有读取权限。

入口脚本不会修改只读的 `/app/source` 权限。

## 添加第一个媒体库

先确认媒体已经出现在 `/app/source` 中：

```text
/app/source/Movies/星际穿越 (2014)/星际穿越.2014.2160p.mkv
/app/source/Series/漫长的季节/S01E01.mkv
```

在后台进入「媒体库 → 新建媒体库」，填写：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| 媒体库名称 | `电影 · 4K 典藏` | 后台显示名称。 |
| 链接模式 | 直链模式 / 播放网关 | 按需选择，可随时修改后重新生成。 |
| 源目录 | `/app/source/Movies` | 需位于 `STRMBANK_SOURCE_ROOT`（默认 `/app/source`）内。 |
| STRM 输出目录 | `/app/media/Movies` | 需位于 `STRMBANK_MEDIA_ROOT`（默认 `/app/media`）内，且不同媒体库使用不同目录。 |
| 媒体源地址 | `http://192.168.1.10:5244/d/aliyun/Movies` | 直链模式写入 STRM；网关模式作为跳转目标。需以 `http://` 或 `https://` 开头，且为播放器可访问的地址，查询参数单独填写。 |
| 附加查询参数 | `?sign=abc` | 可选，拼接到媒体链接末尾。 |
| 自动生成周期 | `360` | 单位分钟，`0` 表示只手动生成。首次保存后调度器会在后台自动执行一次。 |
| 视频扩展名 | `.mp4,.mkv,.avi` | 逗号或空格分隔，开头的点可省略。 |
| 排除规则 | `*sample*`、`@eaDir/*` | 每行一条通配符，匹配相对路径或文件名。隐藏文件与隐藏目录自动跳过。 |

保存后可以在卡片上点「试运行」预览结果，再点「立即生成」写入文件。

### 直链模式示例

媒体库：

- 源目录：`/app/source/Movies`
- 媒体源地址：`http://192.168.1.10:5244/d/aliyun/Movies`
- 查询参数：`?sign=movies`

文件 `/app/source/Movies/星际穿越 (2014)/星际穿越.2014.2160p.mkv` 会生成：

```text
/app/media/Movies/星际穿越 (2014)/星际穿越.2014.2160p.strm
```

内容为一行编码后的 URL：

```text
http://192.168.1.10:5244/d/aliyun/Movies/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A%20%282014%29/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A.2014.2160p.mkv?sign=movies
```

这个地址由播放器打开，请把「媒体源地址」填到与源目录对应的目录一级，并使用播放器能访问的局域网 IP 或域名。`openlist` 这类容器服务名通常只在 Docker 内部网络可用，播放器直接访问时会解析失败。

### 播放网关模式示例

1. 在「设置」中填写「播放网关公网地址」，例如 `http://192.168.1.10:6086`。
2. 媒体库链接模式选择「播放网关」。
3. 生成的 `.strm` 内容形如：

```text
http://192.168.1.10:6086/p/3/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A%20%282014%29/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A.2014.2160p.mkv
```

4. 播放器请求 `6086` 后，网关校验媒体库与扩展名，再返回：

```http
HTTP/1.1 302 Found
Location: http://192.168.1.10:5244/d/aliyun/Movies/...?sign=movies
```

网关模式让 `.strm` 中只出现统一的网关入口，媒体源地址与查询参数保存在影栈配置里。修改「媒体源地址」或「播放网关公网地址」后，请重新生成网关模式的媒体库。

播放网关本身不增加额外的访问控制；能否播放仍由媒体源（例如 OpenList）的鉴权决定。需要私有访问时，请让媒体源地址携带有效的签名或 Token。

### 云盘怎么扫描和播放

影栈当前是「挂载目录扫描」模式，不直接登录各家网盘账号。使用云盘时准备两件事：

1. **给影栈一个可扫描的文件树**：用 rclone、CloudDrive2 等工具把网盘挂载成宿主机的普通目录；也可以把 OpenList 的 WebDAV 用 rclone 或 davfs2 在本地挂载，再映射到容器的 `/app/source:ro`。
2. **给播放器一个可访问的 HTTP 地址**：例如 OpenList 的 `/d/...` 地址、CloudDrive2 的 HTTP/WebDAV 地址，或 `rclone serve` 提供的地址。这个地址对应同一个云盘目录，写入媒体库的「媒体源地址」。

两边的目录层级需要一致：源目录里有 `科幻/电影.mkv`，媒体源地址后拼上 `/科幻/电影.mkv` 就能打开同一个文件。

以 Linux/NAS 上用 rclone 挂载网盘为例：

```bash
rclone mount aliyun:/ /mnt/cloud \
  --read-only \
  --allow-other \
  --dir-cache-time 30m \
  --daemon

ls /mnt/cloud/Movies
```

以非 root 用户挂载时，还需要在 `/etc/fuse.conf` 开启 `user_allow_other`，或者让容器 `PUID` 与挂载用户一致。然后在 `docker-compose.yml` 中替换 `/app/source` 的映射：

```yaml
volumes:
  - ./config:/app/config
  - ./media:/app/media
  - ./logo:/app/logo
  - /mnt/cloud:/app/source:ro
```

假设宿主机 `/mnt/cloud/Movies` 是电影目录，OpenList 中对应地址为 `http://192.168.1.10:5244/d/aliyun/Movies`，媒体库这样填写：

| 字段 | 填写内容 |
| --- | --- |
| 源目录 | `/app/source/Movies` |
| STRM 输出目录 | `/app/media/Movies` |
| 媒体源地址 | `http://192.168.1.10:5244/d/aliyun/Movies` |
| 查询参数 | 按 OpenList 实际直链需要填写，例如 `?sign=...` |

保存后先点「试运行」，确认扫描数量和生成的 URL 无误，再点「立即生成」。`.strm` 会出现在 `./media/Movies`，把它挂载给 Emby、Jellyfin 或 Infuse 等媒体服务器即可。

说明：

- 扫描阶段只读取文件树和文件名，不读取视频内容；rclone 挂载保持在线即可，无需把整个网盘下载到本地。
- 播放阶段由播放器直接请求「媒体源地址」；如果该地址由 OpenList 或 CloudDrive2 提供，播放请求只在服务端读取对应云盘文件，不经过 rclone 挂载。
- 网盘挂载掉线时，`/app/source` 可能暂时为空。影栈的空扫描保护会保留现有 `.strm`，挂载恢复后重新生成即可。
- Docker 跑在 Windows 上时，先把网盘挂载成 Docker Desktop 已共享的盘符，再映射到 `/app/source:ro`；长期运行更适合放在 NAS 或 Linux 上。
- 如果你希望后台直接填写网盘或 OpenList 地址、由程序调用 API 枚举文件，这需要额外的 WebDAV/OpenList 数据源适配，当前版本是挂载扫描方案。

## 生成规则与注意事项

- **文件命名**：`电影.mkv` 生成 `电影.strm`，目录结构保持一致。同一目录内 `电影.mp4` 与 `电影.mkv` 会映射到同一个 `电影.strm`，按文件名排序先到者生效，其余计入「重名跳过」。
- **内容更新**：开启「覆盖已有 STRM」后，仅当 URL 内容变化时重写文件；关闭后已有文件保持不变。文件通过临时文件 + 原子替换写入。
- **清理失效 STRM**：只清理当前媒体库的清单记录（`artifacts` 表）中、且本次扫描不再存在的文件。你自己放入输出目录的其他文件不会被清理。
- **空扫描保护**：本次未扫描到任何匹配的媒体文件时，即使开启清理也不会删除现有 STRM。挂载掉线时这能保护媒体库。
- **输出目录独占**：每个媒体库使用不同的输出目录，避免互相覆盖。
- **删除媒体库**：只删除配置与生成记录，已生成的 `.strm` 文件保留在 `media` 目录，源文件不受影响。
- **修改输出目录**：媒体库的清单会重置，旧输出目录中的 `.strm` 文件保留，需要时手动清理。
- **并发**：全局同一时间只运行一个生成/试运行任务；忙碌时手动触发返回提示，定时触发会跳过并在下一轮重试。
- **定时任务**：调度器每 15 秒检查一次；间隔单位为分钟。只有在「启用」且周期大于 0 时才会自动运行。
- **任务记录**：保留最近 500 条。
- **密码找回**：请妥善保存管理员密码；配置数据库文件位于 `config/strmbank.db`。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `STRMBANK_IMAGE` | `strmbank:local` | 仅 `docker-compose.yml` 使用。可改为 GHCR 镜像地址。 |
| `PUID` | `1000` | 运行用户 UID，影响数据目录属主。 |
| `PGID` | `1000` | 运行用户 GID。 |
| `TZ` | `Asia/Shanghai` | 时区，影响容器日志时间；页面时间由浏览器本地时区显示。 |
| `STRMBANK_ADMIN_USERNAME` | `admin` | 首次初始化管理员账号（3–32 位字母、数字、点、下划线、短横线）。 |
| `STRMBANK_ADMIN_PASSWORD` | 空 | 首次初始化管理员密码。留空则使用网页初始化向导。 |
| `STRMBANK_GATEWAY_PUBLIC_URL` | 空 | 首次初始化的播放网关地址；之后可在后台修改。 |
| `STRMBANK_COOKIE_SECURE` | `false` | 通过 HTTPS 反向代理访问后台时设为 `true`。 |
| `STRMBANK_HOST` | `0.0.0.0` | 服务监听地址。 |
| `STRMBANK_WEB_PORT` | `6060` | 管理后台监听端口。使用自定义 compose 时同步修改端口映射。 |
| `STRMBANK_GATEWAY_PORT` | `6086` | 播放网关监听端口。 |
| `STRMBANK_CONFIG_DIR` | `/app/config` | 配置目录。 |
| `STRMBANK_MEDIA_ROOT` | `/app/media` | STRM 输出根目录；媒体库输出目录必须位于此目录内。 |
| `STRMBANK_SOURCE_ROOT` | `/app/source` | 媒体源根目录；媒体库源目录必须位于此目录内。 |
| `STRMBANK_LOGO_DIR` | `/app/logo` | Logo 文件目录。 |
| `STRMBANK_LOG_LEVEL` | `INFO` | 日志级别，可选 `DEBUG`、`INFO`、`WARNING`。 |

> 所有配置与生成记录都保存在 `config/strmbank.db`。如需自行留存，停止容器后直接复制该文件即可。

## 反向代理与 HTTPS

- 建议只把 `6060` 放在反向代理后面，并限制来源为内网或 VPN。
- 通过 HTTPS 访问后台时，把 `.env` 中的 `STRMBANK_COOKIE_SECURE` 改为 `true`，让会话 Cookie 带 `Secure` 标记。
- `6086` 是否走反向代理取决于播放器网络。若通过代理访问，请把 `STRMBANK_GATEWAY_PUBLIC_URL` 设置为播放器实际访问的地址（协议、域名、端口均需一致），再重新生成网关模式的 STRM。
- 反向代理需保留 `Host` 与 `X-Forwarded-*` 头；影栈自身不依赖这些头生成链接，链接完全来自后台填写的网关地址。

## 更新

使用本地构建：

```bash
git pull
docker compose up -d --build
```

使用 GHCR 镜像：

```bash
docker compose pull
docker compose up -d
```

## GitHub Actions 自动构建

仓库内的 [`.github/workflows/docker.yml`](.github/workflows/docker.yml) 会在以下场景运行：

- 推送到 `main` 或 `master`：先运行完整测试，再构建多架构镜像并推送 `latest`、分支名与 `sha-<短提交>`。
- 推送 `v*` 标签：运行测试并推送标签与语义化版本号，例如 `v1.0.0`、`1.0.0`。
- Pull Request：运行测试与镜像构建，不推送镜像。
- 手动触发：在 Actions 页面运行 `test-and-publish`。

镜像地址为 `ghcr.io/<owner>/<repo>`（自动转为小写），包含 `linux/amd64` 与 `linux/arm64`。

首次发布步骤：

```bash
git init -b main
git add .
git commit -m "feat: initial Strmbank release"
git remote add origin https://github.com/<owner>/<repo>.git
git push -u origin main
```

推送后在 GitHub 仓库的 **Actions** 页面查看 `test-and-publish` 工作流。发布成功后到 GitHub 个人或组织的 **Packages** 中确认镜像可见性；公开拉取需要把 Package 设为 Public，私有包则先执行 `docker login ghcr.io`。

仓库名请使用纯英文小写（例如 `strmbank`）；GHCR 镜像名不包含中文或特殊符号。

改用预构建镜像：

```dotenv
# .env
STRMBANK_IMAGE=ghcr.io/<owner>/<repo>:latest
```

```bash
docker compose pull
docker compose up -d
```

`docker-compose.yml` 同时保留了 `build:` 段。想让 Compose 始终使用远端镜像时，删除 `build:` 段即可。

## 本地开发与测试

需要 Python 3.11+，运行时没有第三方 Python 依赖。

```bash
python -m app.main
```

默认本地数据目录在 `./data`，后台端口 `6060`，网关端口 `6086`。首次运行可设置环境变量 `STRMBANK_ADMIN_PASSWORD`，或直接打开网页完成初始化。

运行测试：

```bash
python -m unittest discover -s tests -v
```

测试包含生成器单元测试，以及启动真实服务进程的集成测试：环境变量初始化、首次向导、CSRF、媒体库增删改、试运行、正式生成、网关 302 与路径穿越校验、Logo 上传、密码修改与会话失效。

### 项目结构

```text
.
├── app/
│   ├── config.py        # 环境变量与路径
│   ├── db.py            # SQLite 结构与连接
│   ├── security.py      # PBKDF2、会话令牌、输入校验
│   ├── generator.py     # 扫描、URL 构建、原子写入、清单清理保护
│   ├── service.py       # 管理员、媒体库、任务与调度器
│   ├── web.py           # 6060 后台与 API
│   ├── gateway.py       # 6086 播放网关
│   ├── main.py          # 启动与优雅退出
│   └── static/          # 无构建步骤的中文管理后台
├── tests/               # 单元与集成测试
├── docs/screenshots/    # README 截图
├── docker-compose.yml
├── Dockerfile
├── docker-entrypoint.sh
└── .github/workflows/docker.yml
```

## 已知边界

- 仅扫描容器内本地可见的目录，不直接对接 WebDAV、SMB 或云盘 API。
- 只生成视频文件的 `.strm`；字幕、NFO、封面图片不处理。
- 不做媒体刮削、转码、播放代理或 STRM 内容缓存。播放网关仅做 `302` 跳转。
- 单一管理员账号模型，适合个人或家庭自托管场景。
- SQLite 单文件数据库，适合常规个人媒体库规模；任务记录保留最近 500 条。

## License

[MIT](LICENSE)
