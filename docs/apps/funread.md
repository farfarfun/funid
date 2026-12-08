# Funread 接入方案与实例

`funread`（电子书 / 漫画 / 文档阅读类个人应用）在架构上通常有两种形态：

- **形态 A（无用户表轻应用）**：只需要门禁和识别当前是谁/是否为管理员，没有复杂的用户外键关系。
- **形态 B（完整后端 Web 应用）**：需要保存每个用户的书架、阅读进度、批注、书签，技术栈可能是 **Python FastAPI** 或 **Node.js / Express**。

无论哪种形态，都必须遵守 [应用接入硬性规范](requirements.md)。

---

## 1. Casdoor 侧配置

1. 在 Casdoor `farfarfun` Organization 下新建独立 Application：`funread`。
2. 登记精确的 HTTPS Redirect URL：
   ```text
   https://read.farfarfun.com/api/v1/auth/oidc/callback
   ```
3. 按需挂载登录 Provider（如 GitHub、微信、QQ、支付宝、邮箱验证码）。
4. 记录 `client_id`、`client_secret` 以及统一 `admin` 账号的 ID Token `sub`。

---

## 2. 形态 A：无用户表轻应用模式（最简接入）

如果 `funread` 暂时不需要建 `user` 表，或者仅需门禁（例如私人书库仅登录可见 + 管理员可上传/整理书目）：

- **直接参考可运行示例**：[examples/stateless-app](../../examples/stateless-app)
- **核心做法**：
  1. 走标准 OIDC Authorization Code + PKCE S256 完成回调验签。
  2. 将验证后的最小身份对象直接写入后端签名的 `HttpOnly; Secure; SameSite=Lax` Cookie 会话：
     ```json
     {
       "iss": "https://id.farfarfun.com",
       "sub": "farfarfun/alice",
       "name": "Alice",
       "role": "guest"
     }
     ```
  3. 管理员接口实时核对 `session["user"]["iss"] == config.issuer` 且 `session["user"]["sub"] == config.admin_subject`。
  4. **零数据库迁移成本**，半小时即可完成全套统一登录接入。

---

## 3. 形态 B：带阅读进度 / 书架的完整后端模式

如果 `funread` 需要将阅读进度、书签、收藏持久化到数据库：

### 3.1 Python FastAPI 技术栈

直接复用 [examples/fastapi-vue](../../examples/fastapi-vue) 模板：
- 用户表沿用 `(oidc_issuer, oidc_subject)` 唯一约束，书架/阅读进度表通过 `user_id` 关联本地 `User.id`（或直接使用 `(oidc_issuer, oidc_subject)` 逻辑主键）。
- 配置文件放 `~/.farfarfun/funread/config.toml`（`chmod 600`）。

### 3.2 Node.js / Express / Next.js 技术栈

直接复用 [examples/nodejs-express](../../examples/nodejs-express) 模板（基于官方 `openid-client` v6 + `express-session`）：

1. 启动时通过 `discovery(new URL(config.issuer), config.clientId, config.clientSecret)` 拉取 Casdoor OIDC 元数据。
2. `/api/v1/auth/oidc/login` 生成 `code_verifier`、`code_challenge`（S256）、`state`、`nonce` 存入 `req.session`，重定向至 Casdoor。
3. `/api/v1/auth/oidc/callback` 调用 `authorizationCodeGrant(...)` 完成验签与换票，从 `tokens.claims()` 提取 `(iss, sub)`，创建/读取书架用户并写入 `HttpOnly` 会话。
4. 若前面挂了 Caddy / Nginx 反代，Express 必须设置 `app.set('trust proxy', 1)`，否则 `cookie.secure = true` 不会生效！

---

## 4. 阅读器场景专属注意点

1. **多设备同步阅读进度**：
   - 只要用户在不同设备都用同一 Casdoor 账号登录，后端拿到的 `(iss, sub)` 完全一致，自然实现 PC / 平板 / 手机的进度同步。
2. **文件流 / 电子书下载鉴权**：
   - `/api/v1/books/{id}/download` 或 EPUB/PDF 静态资源路由**不能**裸露给公网，必须经过后端鉴权依赖（或 Caddy `forward_auth`）校验会话 Cookie。
3. **长会话与阅读中断**：
   - 阅读场景单次停留时间长，可将 `session_max_age` 设为 30 天（`2592000` 秒），避免翻页中途突然掉线；前端收到 `401` 时携带当前阅读页路径 `?redirect=/book/42/chapter/7` 引导重新登录，登录后借助 `next` 参数自动回到原章节。
