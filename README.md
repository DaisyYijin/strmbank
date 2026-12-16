# Strmbank｜影栈

专为 115 网盘打造的自托管 STRM 媒体库生成工具。在后台扫码登录 115 账号，选择登录设备并查看头像、会员与容量信息；填写来源路径后直接扫描网盘生成 `.strm`，播放时经 6086 网关实时换取下载链接。项目同时保留 OpenList/AList 与 WebDAV 来源适配。

![Strmbank 管理后台概览](docs/screenshots/dashboard.png)

## 功能特性

- **首次部署设置管理员**：在 `.env` 中指定账号密码，首次启动自动创建；也可以留空密码，通过网页初始化向导建立管理员。
- **115 账号登陆**：左侧「账号登陆」支持选择登录设备、生成二维码、使用 115 App 扫码登录，并轮询显示等待扫码、已扫码、确认登录等状态。登录后展示头像、昵称、UID、会员类型、到期时间、存储容量与使用率，并可查看此账号的已登录设备、将指定设备下线。
- **直接扫描网盘**：
  - 115 网盘：通过 [p115client](https://github.com/ChenyangGao/p115client) 使用账号登陆后的 Cookies 直接扫描目录并记录 `pickcode`，播放时由 6086 网关实时换取下载链接。所有 115 媒体库自动使用当前登录账号，无需逐个媒体库粘贴 Cookies。
  - OpenList / AList：调用 `/api/fs/list` 递归列目录，自动分页；支持账号密码登录，或用户名留空、密码栏填 API Token。
  - WebDAV：使用 `PROPFIND Depth: 1` 递归遍历，支持 Basic Auth，可用于 OpenList WebDAV、CloudDrive2 等 WebDAV 服务。
- **STRM 批量生成**：按网盘相对目录结构在 `/app/media` 生成 `.strm`，自动进行 URL 编码。
- **两种链接模式**：直链模式直接写入媒体源地址；播放网关模式经 `6086` 返回 `302` 跳转到真实媒体源。115 网盘固定使用播放网关实时换链。
- **增量更新与试运行**：内容未变化的文件自动跳过；正式写入前可先试运行查看新增、更新、删除数量。
- **安全清理**：只清理本媒体库记录在案的失效 STRM；扫描结果为零时保留全部现有文件。
- **定时生成**：每个媒体库可设置独立的生成周期（分钟），后台调度器自动执行。
- **中文管理后台**：概览、媒体库卡片、任务记录与详情、站点品牌、自定义 Logo、密码修改。
- **亮色 / 暗色主题**：默认使用亮色主题，右上角一键切换；选择保存在浏览器本地，刷新后保持。
- **为 Docker 设计**：`6060` 管理后台、`6086` 播放网关，SQLite 持久化，支持 `PUID/PGID`，GitHub Actions 构建 `linux/amd64` 与 `linux/arm64` 镜像并推送 GHCR。

## 界面预览

| 登录页 | 管理后台 |
| --- | --- |
| ![登录页](docs/screenshots/login.png) | ![管理后台](docs/screenshots/dashboard.png) |

115 账号登陆：

![115 账号登陆](docs/screenshots/p115-login.png)

登录后的账号信息：

![登录后的 115 账号信息](docs/screenshots/p115-account.png)

已登录设备管理：

![115 已登录设备](docs/screenshots/p115-devices.png)

## 工作方式

```text
浏览器 ───────▶ 6060  管理后台 / API
                        │
                        ├─ 读取数据库 /app/config/strmbank.db 与 115 凭据 config/p115_account.json
                        ├─ 调用 OpenList API、WebDAV PROPFIND 或 p115client 列目录
                        └─ 写入 /app/media/**/*.strm
                                  │
播放器 ───────▶ 读取 .strm ──▶ 媒体源地址（OpenList / WebDAV / 其它 HTTP 服务）
                     │
                     └─ 或经 6086 网关：普通来源跳转到媒体源地址，115 来源实时换链后跳转
```

- `6060`：中文管理后台与 API。
- `6086`：播放网关，校验媒体库与扩展名后返回 `302 Location`；115 来源会先调用 p115client 换取新的下载链接，再跳转。
- 影栈只读取网盘的文件树和文件名，不下载视频内容；原始媒体始终留在网盘。

## 快速开始

环境要求：Docker Engine 与 Docker Compose v2（`docker compose`）。

### 1. 准备代码

```bash
git clone https://github.com/DaisyYijin/strmbank.git
cd strmbank
cp .env.example .env
```

Windows PowerShell：

```powershell
Copy-Item .env.example .env
```

### 2. 编辑 `.env`

```dotenv
STRMBANK_IMAGE=ghcr.io/daisyyijin/strmbank:latest

PUID=1000
PGID=1000
TZ=Asia/Shanghai

# 方式 A：首次启动直接创建管理员
STRMBANK_ADMIN_USERNAME=admin
STRMBANK_ADMIN_PASSWORD=ChangeMe-Str0ng

# 可选：播放网关地址默认根据后台访问地址自动识别
# 只有反向代理或特殊网络环境才需要手动覆盖
# STRMBANK_GATEWAY_PUBLIC_URL=http://192.168.1.10:6086
```

管理员初始化有两种方式：

| 方式 | 做法 | 说明 |
| --- | --- | --- |
| A. 环境变量 | 在 `.env` 同时填写 `STRMBANK_ADMIN_USERNAME` 与 `STRMBANK_ADMIN_PASSWORD` | 首次启动且数据库中还没有管理员时自动创建。密码需 8–128 位并同时包含字母和数字。 |
| B. 网页向导 | 让 `STRMBANK_ADMIN_PASSWORD` 留空，启动后访问 `http://服务器IP:6060` | 首次打开会显示「建立你的影栈」页面，只需设置管理员账号和密码。 |

> 管理员创建完成后，数据库中的账号密码就是唯一凭据。之后再修改 `.env` 里的管理员环境变量，不会覆盖已有账号；请在后台「设置 → 管理员与安全」中修改密码。
>
> 初始化完成后，可以从 `.env` 中删除 `STRMBANK_ADMIN_PASSWORD`，不影响后续登录。
>
> 站点名称固定为「影栈」。播放网关地址根据后台访问地址自动识别：通过 `http://192.168.1.10:6060` 访问后台时，网关地址就是 `http://192.168.1.10:6086`。只有反向代理或特殊端口场景才需要设置 `STRMBANK_GATEWAY_PUBLIC_URL` 覆盖。

### 3. 启动

```bash
mkdir -p config media logo
docker compose up -d --build
```

查看日志与状态：

```bash
docker compose ps
docker logs -f strmbank
```

打开后台：`http://服务器IP:6060`。

升级时保留 `config`、`logo`、`media` 就会保留配置与生成结果。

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
| `./config` | `/app/config` | 读写 | 必需 | SQLite 数据库（管理员、会话、媒体库配置、网盘凭据、任务记录）以及 SQLite 的 WAL/SHM 文件。 |
| `./media` | `/app/media` | 读写 | 必需 | 生成的 `.strm` 文件。一个媒体库对应一个独立子目录，例如 `/app/media/Movies`。**请勿只读挂载。** |
| `./logo` | `/app/logo` | 读写 | 建议 | 后台上传的自定义 Logo 文件。不映射时升级容器后回到内置 Logo。 |

**不需要额外映射的目录：**

- 媒体源：115 通过「账号登陆」扫码授权后直接扫描，OpenList / WebDAV 通过后台地址访问，无需映射到本地。
- 缓存：影栈不做转码、不抓取封面，没有缓存目录。
- 运行日志：统一输出到 stdout/stderr，使用 `docker logs -f strmbank` 查看，无需挂载日志目录。

### 关于 PUID / PGID

容器入口脚本会在需要时把 `/app/config`、`/app/media`、`/app/logo` 的属主调整为 `PUID:PGID`，再以该用户身份启动服务。Linux 常用 `1000:1000`，NAS 上可设成拥有数据目录的账号。

## 添加第一个媒体库

在后台进入「媒体库 → 新建媒体库」，先选择网盘来源：

### OpenList / AList

假设 OpenList 地址为 `http://192.168.1.10:5244`，电影目录在 OpenList 中显示为 `/aliyun/Movies`：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| 来源类型 | OpenList / AList | 调用 OpenList API 扫描。 |
| 来源服务地址 | `http://192.168.1.10:5244` | OpenList 服务根地址，需能被影栈容器访问。 |
| 来源路径 | `/aliyun/Movies` | 网盘在 OpenList 中的目录，必须存在且当前账号可访问。 |
| 来源用户名 | 可留空 | 填写后使用账号密码登录换取 API Token；留空则把「密码 / Token」当作 API Token。两者都留空时匿名访问公开接口。 |
| 密码 / Token | 密码或 Token | 编辑媒体库时留空表示保持原凭据；可勾选「清除已保存的来源凭据」。 |
| 链接模式 | 直链模式 / 播放网关 | 按需选择，可随时修改后重新生成。 |
| STRM 输出目录 | `/app/media/Movies` | 需位于 `/app/media` 内，且不同媒体库使用不同目录。 |
| 媒体源地址 | `http://192.168.1.10:5244/d/aliyun/Movies` | 播放器实际访问的 HTTP 目录地址。 |
| 附加查询参数 | 可选，例如 `?sign=abc` | 拼接到最终媒体链接末尾。 |
| 自动生成周期 | `360` | 单位分钟，`0` 表示只手动生成。首次保存后调度器会在后台自动执行一次。 |
| 视频扩展名 | `.mp4,.mkv,.avi` | 逗号或空格分隔，开头的点可省略。 |
| 排除规则 | `*sample*`、`@eaDir/*` | 每行一条通配符，匹配相对路径或文件名。隐藏文件与隐藏目录自动跳过。 |

保存后先点「试运行」检查连接、扫描数量和链接，再点「立即生成」。

### 115 网盘

第一次使用先进入左侧「账号登陆」：

1. 选择登录设备，默认推荐「115生活_安卓端」；列表同时提供网页端、苹果端、平板端、电视端、Windows / macOS / Linux 端、微信小程序、支付宝小程序和鸿蒙端等。
2. 点击「生成登录二维码」，使用手机上的 115 App 扫码并确认登录。
3. 页面会轮询二维码状态：等待扫码 → 已扫码 → 确认登录。登录成功后自动获取头像、昵称、UID、会员类型、会员到期时间、总容量、已用容量和剩余容量。

登录后点击「已登录设备」可以查看各端设备、设备名称、IP、城市、登录时间与异常登录标记，并把指定设备从 115 账号下线。退出当前设备会同时清除 Strmbank 保存的 115 凭据，需要重新扫码登录。

播放网关地址仍会根据后台访问地址自动识别，例如通过 `http://192.168.1.10:6060` 访问后台时，自动使用 `http://192.168.1.10:6086`。在「媒体库」新建媒体库并选择「115 网盘」：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| 来源类型 | 115 网盘 | 自动使用「账号登陆」中已登录的 115 账号。 |
| 115 来源路径 | `/电影/科幻` | 115 网盘内要扫描的目录，从根目录开始的完整路径。 |
| STRM 输出目录 | `/app/media/Movies` | 需位于 `/app/media` 内，且不同媒体库使用不同目录。 |
| 自动生成周期 | `360` | 单位分钟，`0` 表示只手动生成。 |
| 视频扩展名 | `.mp4,.mkv,.avi` | 逗号或空格分隔，开头的点可省略。 |
| 排除规则 | `*sample*` | 每行一条通配符，匹配相对路径或文件名。 |

115 来源会隐藏「链接模式」「媒体源地址」和 Cookies 输入框，自动使用播放网关。保存后先点「试运行」检查扫描结果，再点「立即生成」。

播放流程：

```text
播放器读取 .strm
  └─▶ http://192.168.1.10:6086/p/<媒体库ID>/电影/科幻/电影.mp4
        └─▶ 影栈按 媒体库 + 相对路径 查找 pickcode
              └─▶ p115client.download_url(pickcode, 播放器 User-Agent)
                    └─▶ 302 跳转到新的 115 下载链接
```

说明：

- 115 下载链接带有效期，重新生成 STRM 不会延长链接寿命；真正的换链发生在播放请求到达 6086 时。
- 115 登录凭据单独保存在 `config/p115_account.json`，与管理员账号密码所在的 `config/strmbank.db` 分开；后者只保存管理员账号、密码哈希与媒体库配置。接口不会返回 Cookies。所有 115 媒体库自动使用当前账号；需要切换账号时，在「账号登陆」中退出后重新扫码。
- 会员类型与到期时间来自 115 的账号导航接口；长期会员会显示为「长期 VIP / SVIP」与「永久有效」。升级后首次打开账号页时，会用已保存的凭据自动刷新一次旧的会员资料。
- 凭据文件使用仅当前运行用户可读写的权限（`0600`）。旧版本保存在数据库 `p115_account` 表中的数据会在启动时自动迁移到该文件，随后从数据库中删除。
- 退出 115 账号会同时清空已保存的 115 凭据和媒体库中旧的 Cookies，重新扫码登录即可恢复扫描与播放。
- 登录状态失效后，扫描任务会失败并给出原因，播放网关会返回 `502`；请到「账号登陆」重新扫码登录。
- 二维码会话保存在内存中，有效期约 5 分钟；容器重启或二维码过期后需要重新生成。
- 容器入口会把 `HOME` 指向 `/app/config/.p115-home`，确保 p115client 以非 root 用户运行时也能创建缓存目录；该目录不可写时会自动回退到临时目录。
- 扫描使用 `p115client` 的 `iter_files(..., with_path=True)`，并发限制为 3、冷却 0.5 秒，降低 115 接口风控触发概率。大目录首次扫描需要一定时间，任务会在后台运行。
- 115 网盘允许同目录存在重名文件；STRM 只能对应其中一个同名文件，影栈按扫描结果去重保留一个。
- p115client 0.0.9.8.5.1 在 Python 3.12 下会引用 Python 3.13 新增的 `os.process_cpu_count`，项目已在 [app/__init__.py](app/__init__.py) 中提供兼容处理。

### WebDAV

假设 WebDAV 根地址为 `http://192.168.1.10:5244/dav`，电影目录为 `/Movies`：

| 字段 | 示例 |
| --- | --- |
| 来源类型 | WebDAV |
| 来源服务地址 | `http://192.168.1.10:5244/dav` |
| 来源路径 | `/Movies` |
| 来源用户名 / 密码 | WebDAV 的 Basic Auth 账号密码；公开服务可都留空 |
| STRM 输出目录 | `/app/media/Movies` |
| 媒体源地址 | 与来源路径同层级的可播放 HTTP 地址，例如 `http://192.168.1.10:5244/d/aliyun/Movies` |

WebDAV 需要支持 `PROPFIND`（大多数 OpenList WebDAV、Nextcloud、坚果云、群晖 WebDAV 等均支持）。HTTPS 地址需使用受系统信任的证书。

## 链接模式说明

### 直链模式

媒体库：

- 来源：OpenList `/aliyun/Movies`
- 媒体源地址：`http://192.168.1.10:5244/d/aliyun/Movies`
- 查询参数：`?sign=movies`

网盘文件 `Movies/星际穿越 (2014)/星际穿越.2014.2160p.mkv` 会生成：

```text
/app/media/Movies/星际穿越 (2014)/星际穿越.2014.2160p.strm
```

内容为一行编码后的 URL：

```text
http://192.168.1.10:5244/d/aliyun/Movies/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A%20%282014%29/%E6%98%9F%E9%99%85%E7%A9%BF%E8%B6%8A.2014.2160p.mkv?sign=movies
```

请把「媒体源地址」填到与来源路径对应的目录一级，并使用播放器能访问的局域网 IP 或域名。`openlist` 这类容器服务名通常只在 Docker 内部网络可用，播放器直接访问时会解析失败。

### 播放网关模式

1. 通过服务器 IP 访问后台，例如 `http://192.168.1.10:6060`，播放网关地址会自动识别为 `http://192.168.1.10:6086`。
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

网关模式让 `.strm` 中只出现统一的网关入口，媒体源地址与查询参数保存在影栈配置里。修改「媒体源地址」后，请重新生成网关模式的媒体库。若通过 `.env` 修改了 `STRMBANK_GATEWAY_PUBLIC_URL`，需要重启容器并重新生成网关模式的媒体库。

播放网关本身不增加额外的访问控制；能否播放仍由媒体源（例如 OpenList）的鉴权决定。

115 网盘的播放网关不只是一个固定跳转：6086 网关会使用当前登录的 115 账号凭据，按 STRM 中的相对路径找到对应文件的 `pickcode`，调用 `p115client.download_url` 生成新的下载链接后返回 302。重新扫码登录或退出账号后，对已有 STRM 直接重新播放即可生效。

### 关于 OpenList 私有存储的直链

影栈按「媒体源地址 + 相对路径 + 查询参数」生成固定的播放链接。OpenList 存储若开启了目录密码或逐文件临时签名，固定链接可能打不开；请为该目录配置公开访问/固定 Token，或使用支持固定地址的 WebDAV/HTTP 播放入口。账号密码或 API Token 仅用于扫描列目录。

## 生成规则与注意事项

- **文件命名**：`电影.mkv` 生成 `电影.strm`，目录结构保持一致。同一目录内 `电影.mp4` 与 `电影.mkv` 会映射到同一个 `电影.strm`，按文件名排序先到者生效，其余计入「重名跳过」。
- **内容更新**：开启「覆盖已有 STRM」后，仅当 URL 内容变化时重写文件；关闭后已有文件保持不变。文件通过临时文件 + 原子替换写入。
- **清理失效 STRM**：只清理当前媒体库清单记录（`artifacts` 表）中、且本次扫描不再存在的文件。你自己放入输出目录的其他文件不会被清理。
- **空扫描保护**：本次未扫描到任何匹配的媒体文件时，即使开启清理也不会删除现有 STRM。
- **输出目录独占**：每个媒体库使用不同的输出目录，避免互相覆盖。
- **删除媒体库**：只删除配置与生成记录，已生成的 `.strm` 文件保留在 `media` 目录，网盘源文件不受影响。
- **修改输出目录**：媒体库的清单会重置，旧输出目录中的 `.strm` 文件保留，需要时手动清理。
- **并发**：全局同一时间只运行一个生成/试运行任务；忙碌时手动触发返回提示，定时触发会跳过并在下一轮重试。
- **定时任务**：调度器每 15 秒检查一次；间隔单位为分钟。只有在「启用」且周期大于 0 时才会自动运行。
- **任务记录**：保留最近 500 条。
- **来源凭据**：OpenList / WebDAV 来源凭据保存在 `config/strmbank.db` 的媒体库记录中；115 登录凭据单独保存在 `config/p115_account.json`，与管理员账号密码分开。后台接口不会返回明文密码；编辑媒体库时留空表示保持已保存的凭据。
- **115 换链**：115 来源的 `.strm` 始终指向 6086 网关；请保留 6086 对播放器可达。网关地址默认根据后台访问地址自动识别，反向代理或特殊网络环境可用 `STRMBANK_GATEWAY_PUBLIC_URL` 覆盖。
- **扫描范围**：OpenList 路径密码未处理；如果目标目录需要额外密码，请在 OpenList 中开放该路径访问或改用 WebDAV。两步验证账号建议直接填写 API Token。
- **密码找回**：请妥善保存管理员密码；管理员账号、密码哈希与媒体库配置位于 `config/strmbank.db`，115 登录凭据位于 `config/p115_account.json`。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `STRMBANK_IMAGE` | `ghcr.io/daisyyijin/strmbank:latest` | 仅 `docker-compose.yml` 使用。`docker compose up -d --build` 会用本地代码构建并打上此标签。 |
| `PUID` | `1000` | 运行用户 UID，影响数据目录属主。 |
| `PGID` | `1000` | 运行用户 GID。 |
| `TZ` | `Asia/Shanghai` | 时区，影响容器日志时间；页面时间由浏览器本地时区显示。 |
| `STRMBANK_ADMIN_USERNAME` | `admin` | 首次初始化管理员账号（3–32 位字母、数字、点、下划线、短横线）。 |
| `STRMBANK_ADMIN_PASSWORD` | 空 | 首次初始化管理员密码。留空则使用网页初始化向导。 |
| `STRMBANK_GATEWAY_PUBLIC_URL` | 空 | 可选。留空时根据后台访问地址自动识别为 `http(s)://访问主机:6086`；反向代理或特殊网络环境可手动设置覆盖。 |
| `STRMBANK_COOKIE_SECURE` | `false` | 通过 HTTPS 反向代理访问后台时设为 `true`。 |
| `STRMBANK_HOST` | `0.0.0.0` | 服务监听地址。 |
| `STRMBANK_WEB_PORT` | `6060` | 管理后台监听端口。使用自定义 compose 时同步修改端口映射。 |
| `STRMBANK_GATEWAY_PORT` | `6086` | 播放网关监听端口。 |
| `STRMBANK_CONFIG_DIR` | `/app/config` | 配置目录。 |
| `STRMBANK_MEDIA_ROOT` | `/app/media` | STRM 输出根目录；媒体库输出目录必须位于此目录内。 |
| `STRMBANK_LOGO_DIR` | `/app/logo` | Logo 文件目录。 |
| `STRMBANK_LOG_LEVEL` | `INFO` | 日志级别，可选 `DEBUG`、`INFO`、`WARNING`。 |

> 管理员账号、媒体库配置与生成记录保存在 `config/strmbank.db`；115 登录凭据单独保存在 `config/p115_account.json`，两个文件都位于 `config` 目录。如需自行留存，停止容器后复制这两个文件即可。

## 反向代理与 HTTPS

- 建议只把 `6060` 放在反向代理后面，并限制来源为内网或 VPN。
- 通过 HTTPS 访问后台时，把 `.env` 中的 `STRMBANK_COOKIE_SECURE` 改为 `true`，让会话 Cookie 带 `Secure` 标记。
- `6086` 是否走反向代理取决于播放器网络。若通过代理访问，请把 `STRMBANK_GATEWAY_PUBLIC_URL` 设置为播放器实际访问的地址（协议、域名、端口均需一致），再重新生成网关模式的 STRM。
- 影栈服务端需要能访问 OpenList / WebDAV 的**来源服务地址**；播放器需要能访问**媒体源地址**与 6086 网关地址。它们可以是不同地址，但必须指向同一套目录结构。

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

镜像地址为 `ghcr.io/daisyyijin/strmbank`，包含 `linux/amd64` 与 `linux/arm64`。

推送后在 GitHub 仓库的 **Actions** 页面查看 `test-and-publish` 工作流。当前 GHCR 镜像可公开拉取；如果后续调整了 Package 可见性，拉取前先执行 `docker login ghcr.io`。

改用预构建镜像：

```dotenv
# .env
STRMBANK_IMAGE=ghcr.io/daisyyijin/strmbank:latest
```

```bash
docker compose pull
docker compose up -d
```

`docker-compose.yml` 同时保留了 `build:` 段。想让 Compose 始终使用远端镜像时，删除 `build:` 段即可。

## 本地开发与测试

需要 Python 3.12（Docker 镜像已内置依赖）。本地运行先安装依赖：

```bash
python -m pip install -r requirements.txt
python -m app.main
```

默认本地数据目录在 `./data`，后台端口 `6060`，网关端口 `6086`。首次运行可设置环境变量 `STRMBANK_ADMIN_PASSWORD`，或直接打开网页完成初始化。

运行测试：

```bash
python -m unittest discover -s tests -v
```

测试包含：

- 生成器单元测试：编码、增量更新、试运行、重名冲突、清单清理保护、路径越界防护、pickcode 写入清单。
- 云盘适配测试：OpenList 登录/Token/分页/错误处理，WebDAV Basic Auth/PROPFIND 递归/错误处理，115 目录扫描与换链参数。
- 真实服务集成测试：环境变量初始化、首次向导、CSRF、媒体库增删改、OpenList 来源扫描、试运行、正式生成、网关 302 与路径穿越校验、Logo 上传、密码修改与会话失效。
- 115 账号测试：登录设备校验、二维码与状态轮询、登录凭据收集、头像/会员/容量归一化、账号信息接口、刷新与退出、已登录设备查看与下线、媒体库自动使用登录账号、独立凭据文件与旧数据库数据迁移。
- 115 网关测试：强制播放网关、凭据隐藏、pickcode 查找、实时换链 302、账号凭据优先、Cookies 失效 502、停用媒体库 404。

### 项目结构

```text
.
├── app/
│   ├── config.py        # 环境变量与路径
│   ├── db.py            # SQLite 结构与连接
│   ├── security.py      # PBKDF2、会话令牌、输入校验
│   ├── p115_auth.py     # 115 扫码登录、账号资料与容量解析
│   ├── p115_store.py    # 115 独立凭据文件（config/p115_account.json）
│   ├── cloud.py         # OpenList / WebDAV / 115 网盘扫描与换链
│   ├── generator.py     # URL 构建、原子写入、清单清理保护
│   ├── service.py       # 管理员、媒体库、任务与调度器
│   ├── web.py           # 6060 后台与 API
│   ├── gateway.py       # 6086 播放网关
│   ├── main.py          # 启动与优雅退出
│   └── static/          # 无构建步骤的中文管理后台
├── tests/               # 单元、云盘适配与集成测试
├── docs/screenshots/    # README 截图
├── docker-compose.yml
├── Dockerfile
├── docker-entrypoint.sh
├── requirements.txt     # p115client（Docker 构建时安装）
└── .github/workflows/docker.yml
```

## 已知边界

- 扫描来源支持 OpenList/AList API、WebDAV 与 115 网盘；其它网盘需要先接入 OpenList 或提供 WebDAV 接口。
- 只生成视频文件的 `.strm`；字幕、NFO、封面图片不处理。
- 不做媒体刮削、转码、播放代理或 STRM 内容缓存。播放网关只做 `302` 跳转，不转发视频流量。
- 115 接入使用 [p115client](https://github.com/ChenyangGao/p115client)（MIT，固定版本 `0.0.9.8.5.1`）；其它网盘通过 OpenList 或 WebDAV 接入。
- 单一管理员账号模型，适合个人或家庭自托管场景。
- SQLite 单文件数据库，适合常规个人媒体库规模；任务记录保留最近 500 条。

## License

[MIT](LICENSE)
