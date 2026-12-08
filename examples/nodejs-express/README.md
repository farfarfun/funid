# 示例 2：Node.js + Express 接入示例（Funread / BFF 模式）

基于 **Node.js (ESM) + Express + 官方 `openid-client` v6 + `express-session`**，适用于 Node.js 后端、BFF 层或 Next.js / Nuxt 服务端。

## 核心特点

- 使用官方 `openid-client` v6 执行 OIDC Discovery、**PKCE S256**、`state` 与 `nonce` 校验。
- 配置 `app.set('trust proxy', 1)`，兼容 Caddy / Nginx 反代下的 `Secure` Cookie。
- 严格校检五个 `OIDC_*` 环境变量（或受限配置文件加载），防开放重定向，管理员路由每次请求校验 `(iss, sub)`。
- 启用 SSO 后禁用本地登录与注册端点。

## 安装与测试

```bash
npm install
npm test
```

## 本地启动

```bash
cp .env.example .env
# 填入真实 Casdoor 配置后启动（Node >= 20.6 原生支持 --env-file）：
node --env-file=.env src/server.mjs
```
