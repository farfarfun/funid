# Fungame 接入方案与实例（Web / 桌面 / CLI 游戏客户端）

`fungame` 类应用往往既有 **Web 端（排行榜 / 联机大厅 / 网页小游戏）**，也可能有 **原生客户端（Python / Rust / Unity / Electron / 终端 CLI 游戏）**。两者的 OIDC 接入方式有重要区别，本文给出完整规范与可运行示例。

---

## 1. 两种形态的接入方式选择

| 形态 | Casdoor Client 类型 | 认证流程 | 会话 / 凭证载体 | 参考示例 |
| --- | --- | --- | --- | --- |
| **Web 版游戏 / 大厅** | Confidential Client（后端有 Secret） | Authorization Code + PKCE S256 | 后端 `HttpOnly; Secure; SameSite=Lax` Cookie | [examples/fastapi-vue](../../examples/fastapi-vue) / [examples/nodejs-express](../../examples/nodejs-express) |
| **桌面 / CLI / 原生游戏客户端** | **Public Client（绝不内置 Client Secret）** | **Authorization Code + PKCE S256 + RFC 8252 本机回环回调**（无浏览器环境可选 Device Flow） | 系统钥匙串保存 Access Token / Refresh Token，请求游戏 API 时带 `Authorization: Bearer <access_token>` | [examples/cli-game-client](../../examples/cli-game-client) |

> **安全铁律**：原生桌面程序、CLI 工具、移动 App、打包分发的二进制游戏属于**公开客户端（Public Client）**，因为任何打包进客户端的字符串都能被反编译提取。**绝对不要把 `client_secret` 硬编码在游戏客户端里**，必须依赖 **PKCE S256** 保护授权码交换流程。

---

## 2. Casdoor 侧配置（针对原生 / CLI 游戏客户端）

1. 在 Casdoor `farfarfun` Organization 下创建独立 Application：`fungame-client`（如果同时有 Web 大厅，Web 大厅另建 `fungame-web`）。
2. 在 **Providers** 中按需勾选 **Steam**、GitHub、微信、QQ、支付宝、邮箱等（玩家最常用 Steam / QQ / 微信）。
3. **Redirect URLs** 配置本机回环回调地址（RFC 8252）：
   - 固定端口模式（最兼容 Casdoor 精确匹配）：例如 `http://127.0.0.1:18923/callback`（客户端监听 `127.0.0.1:18923`，且仅绑定回环地址 `127.0.0.1`，不暴露 `0.0.0.0`）。
   - 如果需要 Web 版，Web 版使用独立的 `https://game.farfarfun.com/api/v1/auth/oidc/callback`。
4. **Grant types**：启用 `Authorization Code`（以及按需启用 `Refresh Token`；无浏览器终端可额外关注 Device Flow）。

---

## 3. 原生 / CLI 游戏客户端登录流程（RFC 8252 + PKCE）

完整可运行代码见 [examples/cli-game-client](../../examples/cli-game-client)。流程如下：

```mermaid
sequenceDiagram
    autonumber
    participant Client as fungame 客户端 (本机)
    participant Browser as 系统默认浏览器
    participant CD as Casdoor (id.farfarfun.com)
    participant API as fungame 业务 API (api.game.farfarfun.com)

    Client->>Client: 生成 PKCE verifier/challenge、state、nonce<br/>启动 127.0.0.1:18923 临时 HTTP 回调服务
    Client->>Browser: 打开系统浏览器访问 Casdoor /login/oauth/authorize
    Browser->>CD: 玩家用 Steam / QQ / 微信 / GitHub 完成登录
    CD-->>Browser: 302 重定向至 http://127.0.0.1:18923/callback?code=...&state=...
    Browser->>Client: 命中本机临时回环服务器
    Client->>Client: 校验 state，关闭临时监听，提示“可关闭浏览器”
    Client->>CD: 用 code + code_verifier 换取 Access Token & ID Token
    Client->>Client: 校验 ID Token 签名/nonce/iss/aud/exp，安全落盘 Token
    Client->>API: 带 Authorization: Bearer <access_token> 提交成绩/存档
    API->>CD: 拉取 JWKS（本地缓存）验签 Access Token，校验 iss/aud/exp
    API-->>Client: 按 (iss, sub) 读写玩家存档与排行榜
```

### 为什么要用系统默认浏览器而不是内嵌 WebView？

1. 遵循 **RFC 8252（OAuth 2.0 for Native Apps）** 最佳实践；
2. 玩家可以复用系统浏览器里已有的 Casdoor / GitHub / Steam 登录态，免重复输入密码；
3. 避免第三方登录（如微信扫码、GitHub Passkey / WebAuthn）在简陋 WebView 中不兼容或被风控拦截。

---

## 4. 游戏服务端 API 如何校验 Bearer Token

当原生客户端直接调用 `fungame` 后端 API（例如上传分数、拉取云存档、联机匹配）时：

1. **必须传 Access Token，不能传 ID Token**（ID Token 是给客户端识别用户展示用的，Access Token 才是给资源服务器鉴权用的）。
2. 游戏 API 后端通过 Casdoor Discovery 获取 `jwks_uri` 并缓存公钥，对每次请求的 `Authorization: Bearer <token>` 校验：
   - JWT 签名有效（仅允许非对称算法如 `RS256` / `ES256`，拒绝 `alg: none`）
   - `iss == "https://id.farfarfun.com"`
   - `aud` 包含当前允许的 `fungame-client`（严格校验受众，防止其他应用的 Token 跨站重放）
   - `exp` 未过期（可允许少量时钟偏移如 30 秒）
   - `sub` 非空
3. 业务表以 `(iss, sub)` 作为玩家唯一标识，超级管理员判定仍核对 `sub == oidc_admin_subject`。
4. 完整验证代码见 [examples/cli-game-client/api_bearer_verifier.py](../../examples/cli-game-client/api_bearer_verifier.py)。

---

## 5. 客户端本地 Token 存储安全要求

- **不要**以明文存在项目目录或权限为 `0644` 的文件里。
- 优先使用操作系统钥匙串（macOS Keychain / Windows Credential Manager / Linux Secret Service，如 Python `keyring`）。
- 仅在无钥匙串的纯终端 Linux 环境回退到 `~/.farfarfun/fungame/credentials.json`，且强制 `chmod 600`。
- 提供 `fungame logout` 命令清除本地凭据文件。
