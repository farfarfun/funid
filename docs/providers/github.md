# GitHub 登录接入指南

GitHub 是开发者最常用的登录方式，审批零门槛，推荐作为 `id.farfarfun.com` 第一个接通的第三方登录源。

---

## 1. 在 GitHub 创建应用（推荐使用 GitHub App）

Casdoor 官方推荐创建 **GitHub App** 而非旧版 OAuth App，因为 GitHub App 支持配置**多个 Callback URL**，便于同时支持测试环境与生产环境。

1. 登录 GitHub，打开 **Settings → Developer settings → GitHub Apps → [New GitHub App](https://github.com/settings/apps/new)**（如果是组织统一维护，建议在 `farfarfun` 组织设置下创建：`https://github.com/organizations/farfarfun/settings/apps/new`）。
2. 填写基础信息：
   - **GitHub App name**：例如 `farfarfun-id`（全站唯一）
   - **Homepage URL**：`https://id.farfarfun.com`
   - **Callback URL**：
     ```text
     https://id.farfarfun.com/callback
     ```
     > 如需本地/预发环境测试，可点击 **Add Callback URL** 额外添加测试域名的 `/callback`。
   - **Expire user authorization tokens**：可保持默认。
   - **Webhook**：**取消勾选** `Active`（登录认证不需要 Webhook）。
3. 权限（Permissions）：
   - **Account permissions → Email addresses**：设为 **Read-only**（用于读取用户邮箱，便于 Casdoor 按已验证邮箱匹配账号）。
   - 其余 Repository / Organization 权限全部保持 `No access`（遵循最小权限原则）。
4. **Where can this GitHub App be installed?**：选择 `Any account`。
5. 点击 **Create GitHub App**。
6. 在创建后的应用详情页中：
   - 记录 **Client ID**（注意不是 App ID，是 `Iv1.xxx` 或 `Ov23li...` 形式的 **Client ID**）。
   - 点击 **Generate a new client secret**，立即复制保存 **Client secret**。

> 如果使用旧版 **OAuth App**（Settings → Developer settings → OAuth Apps），只需将 **Authorization callback URL** 设为 `https://id.farfarfun.com/callback`，同样取 Client ID 和 Client Secret。

---

## 2. 在 Casdoor 添加 GitHub Provider

1. 登录 Casdoor 管理后台 `https://id.farfarfun.com`。
2. 进入 **Identity → Providers → Add**。
3. 填写配置：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_oauth_github`（语义化命名） |
| **Display name** | `GitHub` |
| **Category** | `OAuth` |
| **Type** | `GitHub` |
| **Client ID** | GitHub App 的 **Client ID** |
| **Client secret** | GitHub App 生成的 **Client secret** |

4. 点击 **Save** 保存。

---

## 3. 挂载到业务 Application

1. 进入 **Applications**，选择要启用 GitHub 登录的应用（如 `funflix`、`funread`、`fungame`）。
2. 在 **Providers** 栏点击 **Add**，选择 `provider_oauth_github`。
3. 按业务策略设置 `Can sign up` / `Can sign in` / `Can unlink`，点击 **Save**。

---

## 4. 验收与常见问题

### 验收步骤

1. 在无痕浏览器打开业务应用登录页，跳转至 `id.farfarfun.com`。
2. 点击 GitHub 图标，确认授权页展示的应用名为 `farfarfun-id` 且仅请求基础资料与邮箱权限。
3. 授权完成后应自动回到业务应用并建立登录态；重复登录应指向同一用户（同一 `sub`）。

### 常见问题

- **`The redirect_uri is not associated with this application`**：检查 GitHub App 的 Callback URL 是否与 `https://id.farfarfun.com/callback` 完全一致（区分 `http`/`https` 和末尾斜杠）。
- **拿到的是空邮箱**：部分 GitHub 用户开启了隐私邮箱（Keep my email addresses private），且未授予 `Email addresses: Read-only` 权限；补齐该权限或引导用户在 Casdoor 个人中心补充绑定邮箱。
- **服务器网络超时**：国内主机访问 `github.com` / `api.github.com` 可能不稳定，如出现换 Token 超时，可在 Casdoor 所在主机配置可信出站代理，并适当调大业务应用的 `oidc_timeout_seconds`（Funflix 默认 `120` 秒）。
