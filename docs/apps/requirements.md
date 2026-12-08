# farfarfun 业务应用接入统一登录硬性规范

本规范适用于所有接入 `id.farfarfun.com`（Casdoor）的 `farfarfun` 业务应用（包括但不限于 `funflix`、`funread`、`fungame` 及所有后续个人应用）。规范完整提炼自 `funflix` 生产实现与安全审查标准。

---

## 1. Casdoor 侧注册要求

每个新应用上线前，先在 Casdoor 管理后台完成以下步骤：

1. **一应用一 Application**：在统一的 `farfarfun` Organization 下创建独立 Application / OIDC Client。**禁止多个应用共用同一套 `client_id` / `client_secret`**。
2. **精确登记 Redirect URLs**：填入准确的 HTTPS 回调地址（例如 `https://flix.farfarfun.com/api/v1/auth/oidc/callback`）。**严禁使用通配符 `*`**。
3. **核对 Issuer**：访问 `https://id.farfarfun.com/.well-known/openid-configuration`，以返回的 `issuer` 字段为准，不要凭猜测拼写。
4. **按需勾选登录方式**：在 Application 中勾选所需 Provider（GitHub、Steam、微信、QQ、支付宝、邮箱/短信验证码）。**所有第三方 Provider 凭据只留在 Casdoor，业务应用只接标准 OIDC**。
5. **核对统一超级管理员 `sub`**：使用约定的 Casdoor `admin` 账号实际走一遍该 Application 登录，获取其**经过验证的 ID Token `sub`**。**禁止**使用用户名、显示名或邮箱代替 `sub`。

---

## 2. 后端配置项规范

每个具备后端的 Web 应用至少提供以下配置项（统一存放在 `~/.farfarfun/<service>/config.toml`，权限 `chmod 600`，**不提交 Git 仓库，不下发浏览器**）：

| 配置键 | 类型 / 示例 | 必填 | 校验要求 |
| --- | --- | --- | --- |
| `oidc_issuer` | `"https://id.farfarfun.com"` | 是 | 必须是无路径、无查询、无片段的 HTTPS URL（与 discovery `issuer` 完全一致），长度 ≤ 255 |
| `oidc_client_id` | `"funflix"` | 是 | 当前 Application 的 Client ID |
| `oidc_client_secret` | `"<secret>"` | Web 后端必填（Native 公开客户端可无） | 仅后端保存，绝不进入前端构建产物或接口返回 |
| `oidc_redirect_uri` | `"https://flix.farfarfun.com/api/v1/auth/oidc/callback"` | 是 | 无 query、无 fragment 的 HTTPS URL，与 Casdoor 登记值**逐字符一致** |
| `oidc_admin_subject` | `"<admin-id-token-sub>"` | 是 | 全平台超级管理员的唯一 ID Token `sub` |
| `oidc_timeout_seconds` | `120` | 否（默认 120） | 正有限浮点数，用于 discovery 与换 Token HTTP 超时 |
| `session_secret` | 至少 32 字节随机十六进制串 | 是 | 用 `openssl rand -hex 32` 生成并固定保存（重启不变化，否则用户全部掉线） |
| `session_max_age` | `2592000`（30 天） | 否 | 会话 Cookie 有效期（秒） |
| `session_cookie_secure` | `true` | 生产必须 `true` | 强制 Cookie 仅经 HTTPS 传输 |

> **配置原子性要求（参考 Funflix）**：五个核心 `oidc_*` 字段（`issuer` / `client_id` / `client_secret` / `redirect_uri` / `admin_subject`）要么**全部不配**（未启用 SSO），要么**全部配置且通过合法性校验**，缺一即在启动时直接报错拒绝启动，避免半残配置导致安全漏洞。

---

## 3. OIDC 登录与校验硬性要求

必须使用成熟、持续维护的 OIDC 客户端库（如 Python `Authlib`、Node.js `openid-client`、Go `coreos/go-oidc`）并读取 Discovery 文档，**严禁手写 JWT 验签或跳过校验**。

### 3.1 Web 应用标准流程（Authorization Code + PKCE S256）

1. **发起登录（如 `GET /api/v1/auth/oidc/login?next=...`）**：
   - 校验 `next` 跳转目标：**只允许站内相对路径**（拒绝 `https://evil.com`、`//evil.com`、`\`、控制字符、路径穿越 `..` 及 `/login` 自循环），非法值一律回退站内默认页。
   - 生成随机 `state`、`nonce` 及 PKCE `code_verifier` / `code_challenge`（`code_challenge_method = S256`），保存在服务端短期会话中。
   - 重定向到 Casdoor 授权端点，scope 至少为 `openid`，按需加上 `profile email phone`。
2. **处理回调（如 `GET /api/v1/auth/oidc/callback`）**：
   - 验证 `state` 防 CSRF。
   - 用授权码 + `client_secret` + `code_verifier` 向 Casdoor Token 端点换取 Token。
   - 校验 ID Token 的 **签名（JWKS）**、**`nonce`**、**`iss`（精确等于配置的 `oidc_issuer`）**、**`aud`（包含 `oidc_client_id`）**、**`exp`**。任一校验失败必须返回 `400` 拒绝登录。
   - 校验 `sub` 非空且长度合理（≤ 255）。
3. **身份映射（只认 `(iss, sub)`）**：
   - 仅从**已验证的 ID Token** 读取 `(iss, sub)` 查找或创建本地用户。
   - **严禁**使用 `email`、`phone`、`username`、`preferred_username`、昵称或微信 `openid` 自动合并已有本地账号（这些值可能未验证、可变或仅在单一三方内唯一）。
   - 自动生成本地展示用户名时，需附加 `(iss, sub)` 的短哈希后缀防止冲突（参考 Funflix：`sso_<sanitized>_<sha256(iss\0sub)[:16]>`）。
4. **本地会话与 Cookie 安全**：
   - 登录成功后由业务后端签发自己的会话 Cookie，**必须设置**：
     - `HttpOnly`（防 XSS 窃取）
     - `Secure`（生产 HTTPS 强制）
     - `SameSite=Lax`（防 CSRF 且允许 OIDC 顶层重定向带回 Cookie）
   - 浏览器**不保存** OIDC ID Token 或 Access Token，**不要把 ID Token 当作业务 API 的 Bearer Token**。
   - 独立前后端分离 API（如游戏客户端、CLI、移动端直接调用 API）应使用 **Access Token** 作为 Bearer Token，并在服务端严格校验签名、`iss`、`aud`（目标受众）、`exp` 与所需 scope/权限。

### 3.2 什么时候需要本地用户表？

- **需要本地用户表**（如 `funflix`、带书架/进度/收藏的 `funread`、带存档/排行榜的 `fungame`）：
  - 保留最小用户表，添加联合唯一约束 `UNIQUE (oidc_issuer, oidc_subject)`。
  - `password_hash` 列必须**允许 `NULL`**（SSO 用户无本地密码）。
  - 保留 `is_active` 停用开关：回调登录及每次鉴权请求都检查 `user.is_active`，停用账号返回 `403` 并清除会话。
- **不需要本地用户表**（纯阅读工具、一次性工具、无持久化业务数据的轻应用）：
  - 直接将已验证的 `(iss, sub, role, name)` 存入签名 `HttpOnly` Cookie 会话，**无需为了接 Casdoor 强行建库建表**（见 [examples/stateless-app](../../examples/stateless-app)）。

---

## 4. 全平台超级管理员判定规范

1. 约定的 Casdoor `admin` 账号（配置在 `oidc_admin_subject`）是全生态所有平台的超级管理员。
2. 回调登录时：
   - 若 `sub == oidc_admin_subject`，赋予 `admin` 角色；
   - 其他所有身份一律按默认普通角色（如 `guest` / `user`）进入。
3. **每次管理员接口请求均实时核对**：
   - 即使本地数据库存了 `role = admin`，管理员路由守卫也必须在**每次请求时**同时校验：
     - 用户已登录且 `is_active == True`
     - 本地角色为 `admin`
     - `user.oidc_issuer == config.issuer` 且 `user.oidc_subject == config.admin_subject`
   - 这样即使修改了 `oidc_admin_subject` 或历史上有人残留本地 `admin` 角色，也无法越权访问管理接口。
4. **绝不信任用户名或前端路由守卫**：
   - 用户名叫 `admin` 的普通用户（`sub != oidc_admin_subject`）必须只能得到普通权限且访问管理接口返回 `403`。
   - 前端隐藏管理菜单只是体验优化，真正的门禁必须落在后端 API 层。

---

## 5. 启用 SSO 后的本地登录与登出规范

### 5.1 禁用本地密码入口

参考 `funflix` 实践：
- 提供公开配置探测接口 `GET /api/v1/auth/oidc/config` 返回 `{"enabled": true | false}`。
- 当启用 Casdoor SSO 时：
  - 后端拦截并关闭本地密码登录（`POST /api/v1/auth/login`）和本地注册（`POST /api/v1/auth/register`），返回 `404`。
  - 前端登录页根据 `/api/v1/auth/oidc/config` 自动切换为单个 **「使用统一账号登录」** 按钮，隐藏用户名/密码表单与注册页签。
- 未配置 SSO 时（如纯本地离线开发），可选保留本地登录回退方案，或直接对接测试 Casdoor。

### 5.2 登出语义

- 标准登出（`POST /api/v1/auth/logout`）只清除**本应用自己的会话 Cookie**，**不会**自动注销 Casdoor 或其他 `farfarfun` 应用的登录态。
- 如业务明确需要「全站统一退出」或「被封禁后秒级踢下线」：
  - 跳转 Casdoor discovery 中的 `end_session_endpoint`（RP-Initiated Logout）；
  - 并使用可撤销的服务端会话（Redis / 数据库 Session 表）或短有效期会话 + Casdoor Back-Channel Logout，不能只依赖前端跳转。

---

## 6. 推荐标准端点约定

为降低跨项目维护与反代配置成本，建议所有 `farfarfun` Web 应用采用统一路径前缀：

| 方法 | 路径 | 权限 | 用途 |
| --- | --- | --- | --- |
| `GET` | `/api/v1/auth/oidc/config` | 公开 | 返回 `{"enabled": true}`，供前端渲染登录页 |
| `GET` | `/api/v1/auth/oidc/login` | 公开 | 校验 `next`，发起 OIDC Authorization Code + PKCE 重定向 |
| `GET` | `/api/v1/auth/oidc/callback` | 公开 | 接收 Casdoor 回调，验签建会话，303 跳回站内 `next` |
| `GET` | `/api/v1/auth/me` | 登录 | 返回当前登录用户信息（`id` / `username` / `role`） |
| `POST` | `/api/v1/auth/logout` | 登录/公开 | 清除本应用会话 Cookie |
