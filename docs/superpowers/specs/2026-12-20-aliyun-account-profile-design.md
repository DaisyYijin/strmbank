# 阿里云盘账号资料展示设计

## 目标

阿里云盘扫码登录成功后，在现有左侧扫码卡片内展示账号资料，让用户确认当前登录的是哪个账号以及空间使用情况。不新增导航、页面或独立卡片，不改变右侧转存下载配置。

## 范围

展示：
- 头像
- 昵称（缺失时回退到用户名）
- UID
- 已用空间、总空间、剩余空间和容量进度

不展示/不做：
- 手机号
- VIP 信息
- 网盘文件列表
- 自动扫描或转存
- 把账号资料写入数据库

## 交互

- 未登录：保持现有二维码/“生成登录二维码”界面。
- 二维码生成或轮询中：保持二维码界面，不被资料卡覆盖。
- 已登录且资料读取成功：二维码区域替换为资料卡，显示头像、昵称、UID、容量进度，以及“刷新资料”“重新扫码”按钮。
- “刷新资料”重新请求资料；“重新扫码”复用现有二维码流程，成功后重新读取资料。
- 资料读取失败：只在资料卡位置显示错误提示和“重新扫码”，右侧转存配置仍可使用。
- 账号资料异步读取，不阻塞页面首屏和右侧转存配置；请求返回后再更新左侧卡片。

## 数据来源

- 复用现有 Refresh Token；通过 `_aliyun_access_context` 换取 Access Token，并沿用现有刷新令牌回写逻辑。
- 扫码登录得到的是 OpenList 发放的阿里云盘 Open 令牌：先尝试官方个人令牌刷新地址，失败后通过 `https://api.oplist.org/alicloud/renewapi`（`alicloud_qr`）刷新，并回写轮换后的 Refresh Token。
- 用户资料：优先 `POST /adrive/v1.0/user/getDriveInfo`（读取 `nick_name`、`user_name`、`user_id`、`default_drive_id` 等），失败时回退 `POST /v2/user/get`。Open 令牌访问 `/v2/user/get` 可能返回 401，因此不能用它作为 Open 令牌的主路径。
- 容量：优先 `POST /adrive/v1.0/user/getSpaceInfo`（`personal_space_info.total_size`、`used_size`），失败时回退个人接口 `POST /adrive/v1/user/driveCapacityDetails`。
- 两个请求都按 Open 域名、个人域名顺序回退；不新增依赖。
- 并发刷新使用服务内锁串行化，避免多个请求同时使用同一个轮换 Refresh Token。

## 日志

项目日志记录（不记录 Token、授权码或手机号）：
- 生成登录二维码。
- 扫码确认、换取令牌失败、登录成功。
- 官方刷新失败后改用 OpenList 刷新。
- 账号资料、容量读取失败的原因。

## 接口

`GET /api/aliyun/account`，需要登录会话。返回：

```json
{
  "logged_in": true,
  "account": {
    "user_id": "",
    "nick_name": "",
    "user_name": "",
    "avatar": "",
    "capacity": {
      "total": 0,
      "used": 0,
      "remaining": 0,
      "used_percent": 0,
      "total_text": "0 B",
      "used_text": "0 B",
      "remaining_text": "0 B"
    }
  },
  "message": ""
}
```

- 未配置 Refresh Token 时返回 `logged_in=false`、`account=null`。
- 容量读取失败但账号资料成功时返回 `logged_in=true`，`account.capacity=null`，并用 `message` 给出提示。
- 凭据失效或资料读取失败时返回 HTTP 200，`logged_in=false` 或 `account=null`，并用 `message` 给出可展示的错误；不让账号资料失败阻塞转存配置页面。
- 资料只实时读取，不存入数据库。

## 前端接入

- 新增 `state.aliyunAccount`，进入阿里云页面时读取一次。
- 扫码成功后、手动保存配置后和点击“刷新资料”时重新读取。
- 复用现有阿里云卡片标题和样式；资料卡只增加 `.aliyun-profile*` 样式。
- 二维码操作优先于资料卡：只要有进行中的二维码，就显示二维码界面。

## 验证

- 单元测试覆盖：未配置、资料/容量读取成功、用户资料失败、容量失败、凭据失效、刷新令牌更新。
- 接口测试覆盖 `GET /api/aliyun/account`。
- 浏览器验证：模拟资料返回，确认资料卡、容量进度、“刷新资料”“重新扫码”和错误提示，无横向溢出或 console error。
