# 示例 1：FastAPI + Vue 3 完整全栈接入（Funflix 模式）

本示例提炼自 `funflix-api` + `funflix-web` 生产代码，适用于**需要维护本地用户表、业务数据外键和角色权限**的完整 Web 应用。

## 核心能力

- 从 `config.toml`（默认 `~/.farfarfun/myapp/config.toml`）加载五个 `oidc_*` 必填项并做严格 HTTPS / 正数超时校验。
- 使用 `Authlib` + Casdoor Discovery 实现 **Authorization Code + PKCE S256**。
- 回调仅从**已验证 ID Token** 取 `(iss, sub)` 查找或创建本地无密码用户（联合唯一约束 `uq_user_oidc_identity`）。
- 启用 SSO 后自动关闭本地登录/注册入口（返回 `404`）。
- 管理员接口每次请求均校验 `is_active` + `role == "admin"` + `(oidc_issuer, oidc_subject) == (config.issuer, config.admin_subject)`。
- 完整防止开放重定向（`_next_path`）。
- 配套 Vue 3 前端登录页（`frontend/src/views/LoginView.vue`）与 API 客户端（`frontend/src/api/auth.ts`）。

## 运行测试

```bash
cd backend
uv run pytest -v
```

## 本地运行服务

```bash
cd backend
cp config.toml.example ~/.farfarfun/myapp/config.toml
chmod 600 ~/.farfarfun/myapp/config.toml
# 填入真实 Casdoor 配置后启动：
uv run uvicorn app.main:app --host 127.0.0.1 --port 18820
```
