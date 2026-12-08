# Funflix 接入实例解析（生产参考实现）

`funflix` 是 `farfarfun` 生态中第一个完成 Casdoor 统一认证落地的生产应用，技术栈为 **Python FastAPI + Authlib + SQLAlchemy (Async) + Vue 3 (Naive UI) + Node.js 静态/反代服务**。

本仓库在 [examples/fastapi-vue](../../examples/fastapi-vue) 中提供了基于 Funflix 提炼的**独立可运行精简版工程**与完整单元测试，便于新项目直接复制改造。

---

## 1. Funflix 架构与部署关系

```text
浏览器
  │ HTTPS (flix.farfarfun.com)
  ▼
Caddy / funflix-web 静态与反代层
  ├── /web/*     -> Vue 3 SPA 静态资源
  └── /api/v1/*  -> funflix-api (127.0.0.1:18810)
                       │ HTTPS OIDC Discovery / Token Exchange
                       ▼
                  id.farfarfun.com (Casdoor)
```

---

## 2. Casdoor 侧配置

1. 在 Casdoor 的 `farfarfun` Organization 下新建 Application：`funflix`。
2. **Redirect URLs** 精确填写：
   ```text
   https://flix.farfarfun.com/api/v1/auth/oidc/callback
   ```
3. 在 Application 的 **Providers** 中按需勾选 GitHub、微信、邮箱/短信等 Provider。
4. 用全平台统一的 Casdoor `admin` 账号试登一次，确认其 ID Token 中的 `sub` 值。

---

## 3. Funflix 配置文件

在运行 `funflix-api` 的主机账号下创建 `~/.farfarfun/funflix/api/config.toml`（权限 `chmod 600`）：

```toml
host = "127.0.0.1"
port = 18810

oidc_issuer = "https://id.farfarfun.com"
oidc_client_id = "<Casdoor funflix Application 的 Client ID>"
oidc_client_secret = "<Casdoor funflix Application 的 Client Secret>"
oidc_redirect_uri = "https://flix.farfarfun.com/api/v1/auth/oidc/callback"
oidc_admin_subject = "<统一 admin 账号的 ID Token sub>"
oidc_timeout_seconds = 120

# 使用 openssl rand -hex 32 生成并固定保存
session_secret = "<至少 32 字节的固定随机密钥>"
session_max_age = 2592000
session_cookie_secure = true
```

> **设计亮点**：Funflix 显式只从受限文件 `config.toml` 读取会话和 OIDC 密钥，不再从 `FUNFLIX_OIDC_*` 环境变量读取，避免环境变量被子进程或日志意外泄漏。

---

## 4. 数据库模型与迁移要点

Funflix 在 `User` 模型上增加了两个可空列与一组联合唯一约束（源文件：`funflix/models/user.py`）：

```python
class User(UserMixin, TimestampMixin, Base):
    __tablename__ = "user"
    __table_args__ = (
        sa.UniqueConstraint("username", name="uq_user_username"),
        sa.UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_user_oidc_identity"),
    )

    oidc_issuer: Mapped[str | None] = mapped_column(sa.String(255))
    oidc_subject: Mapped[str | None] = mapped_column(sa.String(255))
```

同时执行两步 Alembic 迁移（见 [templates/migration_oidc_alembic.py](../../templates/migration_oidc_alembic.py)）：
1. 添加 `oidc_issuer`、`oidc_subject` 及唯一约束 `uq_user_oidc_identity`。
2. 将 `user.password_hash` 修改为 `nullable=True`，允许 SSO 用户无本地密码。

部署升级顺序：

```bash
chmod 600 ~/.farfarfun/funflix/api/config.toml
funflix db upgrade
fundeploy service funflix restart
```

---

## 5. 后端核心实现拆解

参考 `funflix-api/src/funflix_api/v1/sso.py`、`deps.py` 与 `app.py`：

1. **客户端注册（Authlib + PKCE S256）**：
   ```python
   app.state.oidc_client = oauth.register(
       name="casdoor",
       client_id=config.client_id,
       client_secret=config.client_secret,
       server_metadata_url=f"{config.issuer}/.well-known/openid-configuration",
       client_kwargs={
           "scope": "openid profile email",
           "code_challenge_method": "S256",
           "timeout": config.timeout_seconds,
       },
   )
   ```
2. **防开放重定向（`_next_path`）**：
   - 仅允许以 `/web/` 开头、无 scheme/netloc、无 `//`、`\`、控制字符，且 `posixpath.normpath` 后仍在 `/web/` 下的路径；其余全部回退 `/web/`。
3. **回调查人建人**：
   - `authorize_access_token(request)` 自动校验 `state`、PKCE、ID Token 签名与 `nonce`。
   - 二次断言 `token.get("id_token")`、`claims.get("iss") == config.issuer`、`claims.get("sub")` 非空且 ≤ 255。
   - 按 `(User.oidc_issuer == config.issuer, User.oidc_subject == subject)` 唯一查询，首次登录自动创建无密码用户，并发创建冲突捕获 `IntegrityError` 回查。
   - 检查 `user.is_active`，停用用户立即 `session_store.logout(request)` 并返回 `403`。
   - 按 `subject == config.admin_subject` 同步角色为 `admin` 或 `guest`，写入签名 `SessionMiddleware` cookie（`same_site="lax"`, `https_only=True`），返回 `303` 跳转回站内。
4. **管理员双保险守卫（`deps.py`）**：
   ```python
   async def sso_admin_user(request: Request, user: LocalAdminUserDep) -> Any:
       config = request.app.state.oidc_config
       if config and (user.oidc_issuer != config.issuer or user.oidc_subject != config.admin_subject):
           raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
       return user
   ```
5. **启用 SSO 时关闭本地登录中间件（`app.py`）**：
   - 拦截 `POST /api/v1/auth/login` 与 `POST /api/v1/auth/register` 返回 `404`。
   - 拦截 `GET /api/v1/auth/config` 固定返回 `{"registration_enabled": false}`。

---

## 6. 前端核心实现拆解（Vue 3）

参考 `funflix-web/src/views/LoginView.vue`：

1. 页面挂载时调用 `GET /api/v1/auth/oidc/config`；若 `enabled === true`，只渲染 **「使用统一账号登录」** 按钮，完全隐藏本地账号密码输入框和注册页签。
2. 点击按钮时，过滤 `route.query.redirect`（仅放行站内路径且防 `/login` 自循环），使用整页导航跳往后端 OIDC 入口：
   ```ts
   window.location.assign(`/api/v1/auth/oidc/login?next=${encodeURIComponent(next)}`)
   ```
   > **注意**：发起 OIDC 登录必须用整页跳转（`window.location.assign`），**不能**用 `fetch` / `axios` XHR 请求，否则会被浏览器跨域策略拦截。
3. 回调由后端完成并种下 `HttpOnly` Cookie 后直接 303 重定向回 `/web/...`，前端不接触任何 OIDC Token，只需正常请求 `/api/v1/auth/me` 拉取当前登录状态即可。
