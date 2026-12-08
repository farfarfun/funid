# funid

**`funid`** 是 [farfarfun](https://github.com/farfarfun) 生态的统一身份认证中心（`id.farfarfun.com`，基于 [Casdoor](https://casdoor.org/)）规范、运维手册与业务应用接入示例仓库。

所有 farfarfun 旗下业务应用（如 `funflix`、`funread`、`fungame` 等）均以 **Casdoor 作为唯一认证入口**，通过标准 **OpenID Connect (OIDC)** 协议接入登录；所有第三方登录（GitHub、Steam、微信、QQ、支付宝、邮箱、短信等）的凭据与回调统一收敛在 Casdoor，**业务应用不再各自对接三方 OAuth，也不再维护本地密码登录**。

## 整体架构

```mermaid
flowchart LR
    subgraph Providers["第三方身份源 (仅配置在 Casdoor)"]
        GH["GitHub"]
        ST["Steam"]
        WX["WeChat (PC / 公众号 / 小程序)"]
        QQ["QQ 互联"]
        ALI["Alipay (支付宝)"]
        ES["邮箱 / 短信验证码"]
    end

    subgraph ID["统一认证中心 id.farfarfun.com"]
        CD["Casdoor (Organization: farfarfun)"]
    end

    subgraph Apps["farfarfun 业务应用 (标准 OIDC Client)"]
        FLIX["funflix<br/>FastAPI + Vue"]
        READ["funread<br/>Web / 轻应用"]
        GAME["fungame<br/>CLI / 桌面 / 游戏客户端"]
        OTHER["其他个人应用..."]
    end

    GH & ST & WX & QQ & ALI & ES <-->|"Callback: https://id.farfarfun.com/callback"| CD
    CD <-->|"OIDC Authorization Code + PKCE S256"| FLIX & READ & GAME & OTHER
```

## 核心原则

1. **单一认证入口**：所有用户统一归属 Casdoor 的 `farfarfun` Organization，同一用户在全站各应用使用同一身份。
2. **一应用一 Client**：每个业务应用创建独立的 Casdoor Application（独立 `client_id` / `client_secret`），**禁止跨应用复用密钥**，回调地址精确登记 HTTPS URL，禁用通配符。
3. **三方凭据不泄漏到业务**：GitHub、Steam、微信、QQ、支付宝、SMTP、短信的 AppSecret / 证书全部只保存在 Casdoor，业务应用只消费标准 OIDC。
4. **身份绑定只认 `(iss, sub)`**：应用侧使用已验证 ID Token 中的 `(iss, sub)` 识别和关联用户，**禁止**用邮箱、手机号、用户名、昵称或微信 `openid` 自动合并账号。
5. **全平台超级管理员一致**：约定的 Casdoor `admin` 身份（通过其固定 `(issuer, sub)` 识别）在所有应用拥有超级管理员权限，管理员接口每次请求均在服务端校验。
6. **业务权限各自自治**：Casdoor 管“你是谁（Authentication）”，业务应用管“你能做什么（Authorization）”与业务数据。

## 文档导航

### 一、架构与运维

- [统一认证架构与部署约定](docs/architecture.md) — Organization / Application 规划、双层回调地址区分、Caddy 反代、备份与安全基线（部署命令衔接 [fundeploy](https://github.com/farfarfun/fundeploy/blob/main/docs/casdoor.md)）

### 二、第三方登录 Provider 接入指南（在 Casdoor 配置）

| Provider | 协议 / 模式 | 关键注意项 | 文档 |
| --- | --- | --- | --- |
| 总览与绑定策略 | — | 双层回调、Binding rule（仅 `Email`/`Phone`）、账号合并风险 | [docs/providers/README.md](docs/providers/README.md) |
| **GitHub** | OAuth 2.0（推荐 GitHub App） | 支持多回调地址，一套 App 覆盖测试与生产 | [docs/providers/github.md](docs/providers/github.md) |
| **Steam** | OpenID 2.0 | API Key 填在 **`Client secret`**（`Client ID` 留空）；不返回邮箱 | [docs/providers/steam.md](docs/providers/steam.md) |
| **WeChat（微信）** | 开放平台 `Web` / 公众号 `Mobile` / 小程序 | PC 扫码与微信内网页需分别配置；绑定开放平台统一 UnionID | [docs/providers/wechat.md](docs/providers/wechat.md) |
| **QQ** | QQ 互联 OAuth 2.0 | 需域名备案与审核；跨端统一需申请 UnionID 权限 | [docs/providers/qq.md](docs/providers/qq.md) |
| **Alipay（支付宝）** | RSA2 公钥证书模式 | 需先建 2 张 `x509` 证书；注意 `user_id` → `open_id` 切换兼容 | [docs/providers/alipay.md](docs/providers/alipay.md) |
| **邮箱 & 短信** | SMTP / 阿里云 / 腾讯云短信 | 作为基础注册与绑定验证方式，建议验证码 5 分钟过期 | [docs/providers/email-sms.md](docs/providers/email-sms.md) |

### 三、个人 / 业务应用接入规范与实例

- [farfarfun 应用接入硬性规范](docs/apps/requirements.md) — 面向所有新旧应用的统一接入要求（完整提炼自 `funflix` 生产实践）
- [Funflix 接入实例解析](docs/apps/funflix.md) — 生产参考实现（FastAPI + Authlib + SQLAlchemy + Vue 3 + 本地用户表）
- [Funread 接入方案](docs/apps/funread.md) — Web 阅读类应用接入（涵盖无用户表轻应用模式 & 完整后端 Node.js / Python 模式）
- [Fungame 接入方案](docs/apps/fungame.md) — 游戏 / 桌面 / CLI 客户端接入（PKCE + RFC 8252 本地回环回调 + 独立 API Access Token 校验）
- [新应用上线验收清单](docs/apps/checklist.md) — 上线前逐项核对的测试与安全清单

### 四、配置模板与可运行示例

- **配置模板**：
  - [templates/config.toml.example](templates/config.toml.example) — `~/.farfarfun/<service>/config.toml` 标准配置模板
  - [templates/Caddyfile.example](templates/Caddyfile.example) — Casdoor 与业务应用反代配置示例
  - [templates/migration_oidc_alembic.py](templates/migration_oidc_alembic.py) — SQLAlchemy / Alembic 迁移模板
- **可运行参考工程**（均附带自动化测试，见 [examples/README.md](examples/README.md)）：
  - [examples/fastapi-vue](examples/fastapi-vue) — **完整全栈 Web 应用**（参考 Funflix：FastAPI + Authlib + SQLAlchemy + Vue 3）
  - [examples/nodejs-express](examples/nodejs-express) — **Node.js / Express Web 应用**（`openid-client` PKCE S256 + Session Cookie）
  - [examples/stateless-app](examples/stateless-app) — **无用户表轻应用**（FastAPI，签名 HttpOnly Cookie 存已验证身份）
  - [examples/cli-game-client](examples/cli-game-client) — **CLI / 桌面 / 游戏客户端**（PKCE S256 + 本机回环回调 + 后端 Bearer Token 校验）

## 快速验证本仓库示例

```bash
# 1. 运行 FastAPI 完整全栈示例测试
cd examples/fastapi-vue/backend && uv run pytest

# 2. 运行无用户表轻应用示例测试
cd examples/stateless-app && uv run pytest

# 3. 运行 CLI / 游戏客户端示例测试
cd examples/cli-game-client && uv run pytest

# 4. 运行 Node.js Express 示例测试
cd examples/nodejs-express && npm test
```

## 相关仓库

- [fundeploy](https://github.com/farfarfun/fundeploy/blob/main/docs/casdoor.md) — Casdoor 原生二进制安装、数据库（SQLite / PostgreSQL）、Caddy 与备份升级命令
- [funflix-api](https://github.com/farfarfun/funflix-api/blob/main/src/funflix_api/v1/sso.py) — Funflix 生产级 Casdoor OIDC 后端实现
- [funauth](https://github.com/farfarfun/funauth/blob/main/docs/casdoor.md) — 旧本地认证工具库与早期 Casdoor 接入摘要

---

## 关于 farfarfun

[farfarfun](https://github.com/farfarfun) 是一个专注于实用工具库与个人应用的开源组织。

- 组织主页：<https://github.com/farfarfun>
- 联系：farfarfun@qq.com

本项目基于 [MIT](LICENSE) 协议开源。
