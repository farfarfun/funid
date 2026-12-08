# 可运行接入示例总览

本目录提供 4 套覆盖 `farfarfun` 全场景的可运行参考实现，每套示例均严格落实 [应用接入硬性规范](../docs/apps/requirements.md) 并自带自动化测试。

| 示例目录 | 适用场景 | 技术栈 | 核心特性 | 运行测试 |
| --- | --- | --- | --- | --- |
| [fastapi-vue](fastapi-vue) | **完整全栈 Web 应用**（参考 `funflix`） | Python FastAPI + Authlib + SQLAlchemy Async + Vue 3 | 本地 `User` 表 `(oidc_issuer, oidc_subject)` 唯一约束、无密码 SSO 用户、管理员每次请求双保险核对 `sub`、禁用本地密码登录、Vue 登录页 | `cd fastapi-vue/backend && uv run pytest` |
| [nodejs-express](nodejs-express) | **Node.js 全栈 / BFF 应用**（参考 `funread` 等） | Node.js ESM + Express + `openid-client` v6 + `express-session` | OIDC Discovery、PKCE S256、`state`/`nonce` 校验、`trust proxy` + `HttpOnly; Secure; SameSite=Lax` Cookie | `cd nodejs-express && npm test` |
| [stateless-app](stateless-app) | **无用户表轻应用**（轻量 `funread` / 内部工具） | Python FastAPI + Authlib | **零数据库**，将验证后的 `(iss, sub, name, role)` 直接存入签名 `HttpOnly` Cookie，实时核对超级管理员 `sub` | `cd stateless-app && uv run pytest` |
| [cli-game-client](cli-game-client) | **桌面 / CLI / 游戏客户端**（参考 `fungame`） | Python (`httpx` + `joserfc`) | Public Client 无 Secret、PKCE S256 + RFC 8252 本机回环回调、0600 本地凭据保存、配套游戏后端 JWKS Bearer Access Token 验签器 | `cd cli-game-client && uv run pytest` |
