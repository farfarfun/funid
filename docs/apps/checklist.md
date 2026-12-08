# 新应用接入 Casdoor 上线验收清单

每个 `farfarfun` 业务应用（`funflix`、`funread`、`fungame` 等）在正式开放访问前，按本清单逐项核对并打勾。

---

## 一、Casdoor 管理后台核对

- [ ] 已在统一的 `farfarfun` Organization 下为本应用创建**独立** Application（未与其他应用复用 `client_id` / `client_secret`）。
- [ ] **Redirect URLs** 已精确填写本应用 HTTPS 回调地址，**未使用通配符**。
- [ ] 已确认 `https://id.farfarfun.com/.well-known/openid-configuration` 返回的 `issuer` 与配置完全一致。
- [ ] 已为本 Application 关联所需的第三方 Provider（GitHub / Steam / 微信 / QQ / 支付宝 / 邮箱 / 短信），且所有三方凭据仅保存在 Casdoor。
- [ ] Application 的 **Binding rule** 仅包含 `Email` / `Phone`，**未勾选 `Name`**。
- [ ] 已确认约定的全平台超级管理员 `admin` 账号可通过**本 Application** 成功登录，并已获取其真实 ID Token `sub`。

## 二、配置文件与部署安全

- [ ] 服务端配置保存在 `~/.farfarfun/<service>/config.toml`（或密钥管理系统），文件权限为 `0600`，未提交至 Git 仓库。
- [ ] `oidc_client_secret` 仅存在于后端配置，未打包进前端 JS/HTML 或暴露在公开 API 响应中。
- [ ] `session_secret` 为固定高强度随机值（≥ 32 字节），不会在重启后重置。
- [ ] 生产环境全程 HTTPS，会话 Cookie 设置了 `HttpOnly; Secure; SameSite=Lax`（若经 Caddy/Nginx 反代，已正确配置可信代理头）。
- [ ] 若应用有本地用户表，已完成数据库迁移：`password_hash` 可空，且已添加 `UNIQUE (oidc_issuer, oidc_subject)` 约束。

## 三、功能与安全测试（上线必测）

- [ ] **配置探测**：访问 `/api/v1/auth/oidc/config` 返回 `{"enabled": true}`；登录页显示统一登录入口，本地密码登录与注册入口已关闭（返回 `404`）。
- [ ] **PKCE 与随机参数**：发起 `/api/v1/auth/oidc/login` 时，跳转 URL 中包含 `code_challenge_method=S256`、`code_challenge`、`state`、`nonce`。
- [ ] **普通用户首次 & 重复登录**：
  - 首次登录创建无本地密码的普通用户（如 `guest`）。
  - 退出后再次登录，落回**同一个本地用户**（未重复建号）。
- [ ] **超级管理员权限**：
  - 使用统一 `admin` 账号登录，获得管理员角色并可正常访问管理接口。
  - 另建一个用户名/昵称同样叫 `admin` 的普通用户（不同 `sub`），确认其仅获得普通权限，访问管理接口返回 `403`。
- [ ] **账号停用生效**：在业务库中将测试用户设为 `is_active = false`，确认再次回调登录或访问受保护接口返回 `403` 且会话被清除。
- [ ] **非法回调拦截**：
  - 伪造/错误 `state` 被拒绝（`400`）。
  - 错误 `iss` 或无效签名 Token 被拒绝（`400`）。
  - 开放重定向参数（如 `?next=https://evil.example.com/`、`?next=//evil.example.com`、`?next=/web/../admin`）均被拦截并回退默认站内页。
- [ ] **登出验证**：调用登出接口后，本应用会话 Cookie 立即失效，再访受保护接口返回 `401`。
- [ ] **各登录方式实测**：在无痕浏览器中逐一实测本应用开启的每一个 Provider（GitHub / Steam / 微信 / QQ / 支付宝 / 邮箱 / 短信）均能走通完整登录流程。
