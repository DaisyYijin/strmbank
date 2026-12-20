# 阿里云盘账号资料展示实施计划

## 任务 1：服务端账号资料读取与接口

**文件**
- `app/service.py`
- `app/web.py`
- `tests/test_organizer.py`（阿里云相关测试）

**接口**
- `AppService.get_aliyun_account() -> dict`
- `GET /api/aliyun/account`

- [ ] 先写失败测试：未配置、账号/容量成功、资料失败、容量失败、凭据失效、刷新令牌更新。
- [ ] 实现共用阿里云请求方法：`/v2/user/get` 与 `/adrive/v1/user/driveCapacityDetails`，支持域名回退。
- [ ] 实现 `get_aliyun_account`：使用 `_aliyun_access_context` 换取 Access Token；资料缺失时给出错误；容量缺失时保留资料卡。
- [ ] 新增认证接口并接入 `_match_api` / handler。
- [ ] 运行相关测试。

## 任务 2：前端资料卡

**文件**
- `app/static/app.js`
- `app/static/styles.css`

**接口**
- `state.aliyunAccount`
- `refreshAliyunAccount()`
- `refresh-aliyun-account` action

- [ ] 进入阿里云页面时读取资料；没有 Refresh Token 时不请求。
- [ ] 扫码成功后、保存配置后、点击“刷新资料”时重新读取。
- [ ] 有进行中的二维码时优先显示二维码；否则已登录且资料可用时替换为资料卡。
- [ ] 资料卡显示头像、昵称、UID、容量进度；操作区显示“刷新资料”“重新扫码”。
- [ ] 资料读取失败时在卡片内显示错误和重新扫码按钮，不阻塞转存配置。
- [ ] 只增加 `.aliyun-profile*` 样式，不改导航、两栏布局和右侧表单。
- [ ] 运行 `node --check`，并用浏览器模拟资料接口验证成功、失败、刷新和重新扫码。

## 任务 3：验证与交付

- [ ] 全量单元测试、`node --check`、Python 编译检查。
- [ ] 查看 diff，提交、推送并确认 GitHub Actions 成功。
