# 统一认证架构与部署约定

本文说明 `farfarfun` 统一认证中心（`id.farfarfun.com`，基于 Casdoor）的组织划分、部署拓扑、双层回调地址规则及运维安全基线。

> Casdoor 原生二进制的安装、升级、PostgreSQL 配置与备份命令已集成在 `fundeploy` 中，详见 [fundeploy Casdoor 部署文档](https://github.com/farfarfun/fundeploy/blob/main/docs/casdoor.md)。

---

## 1. 认证拓扑与职责边界

```mermaid
sequenceDiagram
    autonumber
    actor User as 用户浏览器
    participant App as 业务应用后端<br/>(如 flix.farfarfun.com)
    participant CD as Casdoor<br/>(id.farfarfun.com)
    participant IdP as 第三方登录平台<br/>(GitHub/Steam/WeChat/QQ/Alipay)

    User->>App: 访问 /api/v1/auth/oidc/login
    App-->>User: 302 跳转 Casdoor /login/oauth/authorize<br/>(携带 state, nonce, PKCE code_challenge)
    User->>CD: 在 Casdoor 登录页选择第三方登录（如微信/GitHub）
    CD-->>User: 302 跳转第三方平台授权页
    User->>IdP: 扫码 / 确认授权
    IdP-->>CD: 回调 https://id.farfarfun.com/callback?code=...
    CD->>IdP: 用 code 换取三方身份信息，匹配或创建 Casdoor 用户
    CD-->>User: 302 回调 https://flix.farfarfun.com/api/v1/auth/oidc/callback?code=...&state=...
    User->>App: 携带 code & state 访问业务回调
    App->>CD: 服务端用 code + client_secret + code_verifier 换 Token
    App->>App: 校验 state/nonce/签名/iss/aud/exp，按 (iss, sub) 定位用户并签发 HttpOnly Cookie
    App-->>User: 303 重定向回业务站内页面
```

### 职责切分

| 组件 | 负责事项 | 不负责事项 |
| --- | --- | --- |
| **Casdoor (`id.farfarfun.com`)** | 用户注册与登录 UI、第三方 OAuth/OpenID Provider、短信/邮箱验证码、MFA、OIDC Token 签发 | 业务表结构、业务角色细粒度权限、站点私密业务数据 |
| **业务应用 (`funflix` / `funread` / `fungame` 等)** | OIDC Client 登录与校验、按 `(iss, sub)` 绑定本地用户（按需）、本地 HttpOnly 会话、业务权限与超级管理员校验 | 存储任何第三方登录的 Client Secret / 证书、自行实现密码或短信登录 |
| **Caddy 反向代理** | HTTPS TLS 证书自动签发与续期、将公网 443 反代至本机 `127.0.0.1:8805`（Casdoor）及各应用端口 | 业务鉴权逻辑 |

---

## 2. 最容易混淆的概念：双层回调地址

配置第三方登录和应用接入时，必须严格区分两类回调地址：

| 回调地址类型 | 填在哪里 | 指向谁 | 标准格式 |
| --- | --- | --- | --- |
| **外部 Provider 回调地址** | GitHub / Steam / 微信 / QQ / 支付宝开发者后台 | **Casdoor 自身** | `https://id.farfarfun.com/callback`（微信开放平台填纯域名 `id.farfarfun.com`） |
| **业务应用 Redirect URL** | Casdoor 管理后台 → Applications → 对应应用 → `Redirect URLs` | **业务应用后端** | 如 `https://flix.farfarfun.com/api/v1/auth/oidc/callback` |

> **切记**：不要把业务应用的回调地址填进 GitHub / 微信 / QQ 开发者后台；也不要在 Casdoor 的 `Redirect URLs` 里使用 `*` 通配符。

---

## 3. Casdoor 组织与账号模型规划

### 3.1 Organization 规划

| Organization | 用途 | 说明 |
| --- | --- | --- |
| `built-in` | Casdoor 系统内置管理组织 | 仅存放 Casdoor 超级管理员（`built-in/admin`），请立即启用 MFA |
| `farfarfun` | 全站统一用户组织 | 所有业务应用（`funflix`、`funread`、`fungame` 等）均挂载在此 Organization 下，实现跨应用单点登录与身份互通 |

### 3.2 Application 规划

每个业务应用在 `farfarfun` Organization 下创建独立 Application：

| Application 名称 | 推荐域名 | Client 类型 | 回调地址示例 |
| --- | --- | --- | --- |
| `funflix` | `flix.farfarfun.com` | Confidential（Web 后端保存 Secret） | `https://flix.farfarfun.com/api/v1/auth/oidc/callback` |
| `funread` | `read.farfarfun.com` | Confidential（Web 后端） | `https://read.farfarfun.com/api/v1/auth/oidc/callback` |
| `fungame` | `game.farfarfun.com` / 本机客户端 | Public（Native/CLI 用 PKCE 无 Secret）或 Confidential（Web） | Web：`https://game.farfarfun.com/api/v1/auth/oidc/callback`<br/>Native：`http://127.0.0.1:<port>/callback` |

> **重要**：所有业务应用即使属于同一开发者，也**必须各自创建独立 Application**，不要复用 `client_id` / `client_secret`，以便单独吊销、审计和配置不同登录方式。

### 3.3 全平台超级管理员（`admin`）

`farfarfun` 生态约定统一的 Casdoor 管理员账号作为所有业务平台的超级管理员：

1. 确认该管理员账号可以通过目标 Application 登录（核对 Organization 设置；若 `admin` 在 `built-in` 或 `farfarfun`，需确认该 Application 允许其登录，或在 `farfarfun` 组织下设立统一的平台管理员账号）。
2. 完成一次真实 OIDC 登录，从**已验证的 ID Token** 中读取该账号的 `sub`（例如 Casdoor 的用户 ID UUID 或 `owner/name`，以实际 ID Token 的 `sub` 字段为准）。
3. 将该 `sub` 填入每个业务应用的 `oidc_admin_subject`。
4. **严禁**以 `preferred_username == "admin"`、邮箱或昵称来判断管理员权限。

---

## 4. 部署与运维速查

完整安装细节见 [fundeploy/docs/casdoor.md](https://github.com/farfarfun/fundeploy/blob/main/docs/casdoor.md)，核心步骤如下：

### 4.1 防火墙前置要求

启动 Casdoor **之前**，务必通过主机防火墙及云安全组：
- 仅对公网开放 **TCP 80 / 443**（Caddy）
- **禁止公网直连 TCP 8805**（Casdoor 默认绑定所有网卡）和 **UDP 1812**（RADIUS）

### 4.2 安装与启动

```bash
# 1. 安装（推荐固定已验证版本或最新版）
fundeploy service casdoor install

# 2. 编辑 ~/.farfarfun/casdoor/data/app.conf
#    将 origin 改为真实 HTTPS 域名：origin = https://id.farfarfun.com
#    多副本或高可靠场景建议切换 PostgreSQL（参见 fundeploy 文档）

# 3. 启动并验证
fundeploy service casdoor start
fundeploy service casdoor status
```

### 4.3 Caddy 反代与 Discovery 验证

参考 [templates/Caddyfile.example](../templates/Caddyfile.example) 配置 Caddy 后，验证 OIDC Discovery 文档：

```bash
curl -fsS https://id.farfarfun.com/.well-known/openid-configuration | jq '{issuer, authorization_endpoint, token_endpoint, jwks_uri, end_session_endpoint}'
```

确认返回的 `issuer` 与 `https://id.farfarfun.com` **完全一致**（无多余尾部斜杠、无 HTTP）。业务应用的 `oidc_issuer` 必须以该 discovery 接口返回的 `issuer` 为准。

### 4.4 本机配置文件权限规范

`farfarfun` 生态统一将服务端运行时配置文件放在：

```text
~/.farfarfun/<service>/config.toml
# 或带子服务时，如 ~/.farfarfun/funflix/api/config.toml
```

必须限制文件权限并禁止提交至 Git 仓库：

```bash
chmod 700 ~/.farfarfun/<service>
chmod 600 ~/.farfarfun/<service>/config.toml
```

### 4.5 备份与升级

- **SQLite 单实例**：停服 → 打包 `~/.farfarfun/casdoor/data` → 启服（包含库、上传文件与配置）。
- **PostgreSQL**：停服 → `pg_dump -Fc` 导出 `casdoor` 库 + 打包 `data/` → 启服。
- **升级**：先备份，再执行 `fundeploy service casdoor upgrade`；回退用 `fundeploy service casdoor rollback <version>`。
