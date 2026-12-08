# Steam 登录接入指南

Steam 登录非常适合游戏类应用（如 `fungame`），同时也支持作为 `farfarfun` 生态通用第三方登录方式。

> **核心差异提醒**：Steam 底层使用 **OpenID 2.0**（非 OAuth 2.0），在 Casdoor 中的字段填法与常规 OAuth Provider **不同**，请务必留意下文的 **`Client secret`** 填法。

---

## 1. 前置条件

1. 一个 **非受限 Steam 账号**（至少在 Steam 商店消费满 5 美元或拥有至少一款付费游戏，否则 Steam 不会签发 Web API Key）。
2. 已配置好 HTTPS 的 Casdoor 域名：`id.farfarfun.com`。

---

## 2. 申请 Steam Web API Key

1. 访问 [Steam Web API Key 申请页](https://steamcommunity.com/dev/apikey)（管理/吊销入口：<https://steamcommunity.com/dev/revokekey>）。
2. 登录符合条件的 Steam 账号，完成 Steam Guard 验证。
3. 在 **Domain Name（域名）** 中填写 Casdoor 的公网域名：
   ```text
   id.farfarfun.com
   ```
   > 填写的是 Casdoor 域名，不是 `fungame` 或其他业务应用域名。
4. 勾选同意协议并提交，复制生成的 32 位十六进制 **Key**（例如 `A1B2C3D4...`）。

---

## 3. 在 Casdoor 添加 Steam Provider

> **最常见配置错误**：在 Casdoor 源码实现（`idp/goth.go` → `steam.New(clientSecret, redirectUrl)`）中，Steam Web API Key 读取的是 **`Client secret`** 字段，而不是 `Client ID`！

1. 登录 Casdoor 管理后台 `https://id.farfarfun.com`。
2. 进入 **Identity → Providers → Add**。
3. 按下表填写：

| Casdoor 字段 | 填写内容 | 说明 |
| --- | --- | --- |
| **Name** | `provider_oauth_steam` | 语义化名称 |
| **Display name** | `Steam` | 登录页展示名 |
| **Category** | `OAuth` | Casdoor 将 Steam 归类在 OAuth 下 |
| **Type** | `Steam` | 选择 `Steam` |
| **Client ID** | **留空** | Steam OpenID 不使用 Client ID |
| **Client secret** | 填入上一步申请的 **Steam Web API Key** | **必填**，用于调 Steam API 获取玩家昵称与头像 |

4. 点击 **Save** 保存。

---

## 4. 挂载到业务 Application

1. 进入 **Applications**，选择需要支持 Steam 登录的应用（例如 `fungame`）。
2. 在 **Providers** 栏点击 **Add**，添加 `provider_oauth_steam`。
3. 视业务开放策略设置 `Can sign up` / `Can sign in`，保存。

---

## 5. Steam 账号字段特性与绑定策略

了解 Casdoor 处理 Steam 返回的数据，避免业务侧踩坑：

1. **用户名默认是 SteamID64**：Casdoor 将 Steam 返回的 64 位数字 ID（如 `76561198000000000`）作为初始 `Username` 和第三方 `Id`，将玩家当前 Steam 昵称（PersonaName）设为 `DisplayName`，同时同步头像。
2. **不返回邮箱与手机号**：Steam OpenID 接口不提供用户邮箱（Casdoor 侧 `Email = ""`）。因此：
   - 无法通过 `Binding rule = Email` 自动合并到已有邮箱账号。
   - 若用户已有 `farfarfun` 账号，建议先用原有方式登录 `https://id.farfarfun.com/account`，在个人中心点击 **Link Steam** 完成关联。
   - 业务应用侧遵循统一规范：只认 Casdoor ID Token 的 `(iss, sub)`，不强依赖 `email` 字段非空。
3. **业务如何拿 SteamID64（如 `fungame` 需要读成就/库存）**：
   - 业务后端如需读取用户已绑定的 SteamID64，可从 Casdoor UserInfo / Profile 扩展字段或 Casdoor Management API 查询该 `sub` 关联的 `steam` 属性，而无需让业务直接重新走 Steam 登录。

---

## 6. 常见问题

| 问题 | 原因 | 解决方法 |
| --- | --- | --- |
| 登录跳转 Steam 后回调报错 / 无法拉取资料 | 把 Web API Key 填到了 `Client ID`，`Client secret` 留空 | 将 Web API Key 移到 **`Client secret`**，清空 `Client ID` |
| 报错 `invalid API key` 或超时 | 服务器无法直连 `steamcommunity.com` / `api.steampowered.com` | 检查 Casdoor 主机对 Steam 接口的网络连通性，必要时配置出站代理 |
| 提示不允许注册 / 缺少必填邮箱 | Application 的注册表单将 `Email` 设为必填且未放行三方免填 | 在 Application 的 **Signup items** 中将 Email 的规则按需调整为可选或仅普通注册必填，并确保 Provider 的 `Can sign up` 已开启 |
