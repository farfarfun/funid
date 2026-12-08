# 微信登录接入指南（PC 扫码 / 公众号网页 / 小程序）

微信登录涉及微信开放平台与微信公众平台两套体系，场景差异很大。本文按场景分别给出配置方法与 **UnionID 统一身份** 的最佳实践。

---

## 1. 三种微信登录场景对比

| 场景 | 适用端 | 所需微信资质 | Casdoor Provider 配置 | 限制说明 |
| --- | --- | --- | --- | --- |
| **PC 网页扫码登录** | PC 浏览器 | **微信开放平台**已审核的「网站应用」（需企业/个体主体认证） | `Category: OAuth`<br/>`Type: WeChat`<br/>`Sub type: Web` | 仅适合 PC 端扫码 |
| **微信内网页授权** | 手机微信内置浏览器 | **微信公众平台**已认证的「服务号」 | `Category: OAuth`<br/>`Type: WeChat`<br/>`Sub type: Mobile` | **仅限微信内置浏览器**；Safari/Chrome 等普通手机浏览器无法使用 |
| **微信小程序登录** | 微信小程序 | 微信小程序主体 | `Category: OAuth`<br/>`Type: WeChat Mini Program` | 通过小程序 `wx.login()` 获取 `code` 换态 |

> **关键提示**：微信官方不支持在普通手机浏览器（如 iOS Safari / Android Chrome）直接拉起公众号网页授权或微信登录。需要移动端网页体验时，建议在 Casdoor 同时开启邮箱验证码、短信验证码或支付宝/QQ 等登录方式作为补充。

---

## 2. 场景 A：PC 浏览器扫码登录（`WeChat / Web`）

### 2.1 微信开放平台配置

1. 登录 [微信开放平台](https://open.weixin.qq.com/)，进入 **管理中心 → 网站应用 → 创建网站应用**（完成开发者资质认证并通过审核）。
2. 在应用详情中设置 **授权回调域**：
   ```text
   id.farfarfun.com
   ```
   > **注意**：微信开放平台只填**纯域名**，不要加 `https://`，也不要加 `/callback` 路径！
3. 记录应用的 **AppID** 和 **AppSecret**。

### 2.2 Casdoor 配置

1. 登录 Casdoor 管理后台 → **Identity → Providers → Add**。
2. 填写字段：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_oauth_wechat_web` |
| **Display name** | `微信扫码` |
| **Category** | `OAuth` |
| **Type** | `WeChat` |
| **Sub type** | `Web`（默认） |
| **Client ID** | 开放平台网站应用的 **AppID** |
| **Client secret** | 开放平台网站应用的 **AppSecret** |

3. 保存。

---

## 3. 场景 B：微信内置浏览器登录（`WeChat / Mobile`）

### 3.1 微信公众号平台配置

1. 登录 [微信公众平台](https://mp.weixin.qq.com/)（需已认证服务号）。
2. 进入 **设置与开发 → 基本配置**：
   - 记录 **AppID** 和 **AppSecret**。
   - 配置 **IP 白名单**：加入 Casdoor 服务器的公网出口 IP。
   - 如需「PC 扫码关注公众号登录」，在服务器配置中设定自定义 **Token（令牌）**。
3. 进入 **设置与开发 → 公众号设置 → 功能设置 → 网页授权域名**：
   - 下载微信校验文件（如 `MP_verify_xxxx.txt`），通过 Caddy 或静态目录挂到 `https://id.farfarfun.com/MP_verify_xxxx.txt` 可访问。
   - 填入域名：`id.farfarfun.com`（同样不带协议和路径）。

### 3.2 Casdoor 配置

1. 进入 **Identity → Providers → Add**。
2. 填写字段：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_oauth_wechat_mobile` |
| **Display name** | `微信网页授权` |
| **Category** | `OAuth` |
| **Type** | `WeChat` |
| **Sub type** | `Mobile` |
| **Client ID 2** | 公众号的 **AppID** |
| **Client secret 2** | 公众号的 **AppSecret** |
| **Access token** | 公众号服务器配置的 **Token**（仅关注公众号扫码模式需要） |

> **说明**：如果希望**只建一个 WeChat Provider 同时覆盖 PC 与微信内**，可以在 `Sub type = Web` 的 Provider 中同时填入 `Client ID / Client secret`（开放平台）与 `Client ID 2 / Client secret 2`（公众号）；若在微信内置浏览器访问时未配置 `Client ID 2`，Casdoor 会提示：`Please open the login page in an external browser to sign in with WeChat, or ask the administrator to configure a WeChat Official Account`。
>
> 如想同时在 PC 端使用公众号二维码（支持引导关注公众号），在填写完 `Client ID 2 / Client secret 2 / Access token` 后，打开 **Use WeChat Media Platform in PC** 开关。

---

## 4. 场景 C：微信小程序登录（`WeChat Mini Program`）

如后续有微信小程序版应用接入统一账号：

1. 在 [微信公众平台（小程序）](https://mp.weixin.qq.com/) 获取小程序 **AppID** 和 **AppSecret**。
2. 在 Casdoor 添加 Provider：
   - **Category**：`OAuth`
   - **Type**：`WeChat Mini Program`
   - **Client ID**：小程序 `AppID`
   - **Client secret**：小程序 `AppSecret`
3. 小程序前端调用 `wx.login()` 获取临时 `code`，通过 Casdoor 小程序登录接口完成 `code2session` 换取统一身份与 Token。

---

## 5. 跨端身份统一：务必绑定开放平台 UnionID

**强烈建议**在 [微信开放平台](https://open.weixin.qq.com/) 中将你的**网站应用、公众号、小程序全部绑定到同一个微信开放平台账号**下：

- 绑定后，微信接口会返回跨端一致的 **`unionid`**。
- 同一个用户在 PC 扫码、微信内打开、小程序进入时，Casdoor 都会识别为**同一个用户**（同一个 `sub`），不会产生重复账号。
- 若未绑定开放平台，只能拿到各端独立的 `openid`，跨端登录会分裂成多个账号。

---

## 6. 挂载到 Application 并展示二维码标签页

1. 进入 Casdoor **Applications** → 编辑目标业务应用（如 `funflix`、`funread`、`fungame`）。
2. 在 **Providers** 栏添加对应的微信 Provider（`Web` 与/或 `Mobile`），设置 `Can sign up` / `Can sign in`。
3. **关键一步**：在 **Signin methods** 中加入 **`WeChat`**，这样 Casdoor 登录页才会直接出现「微信扫码」标签页。
4. 点击 **Save** 保存。

---

## 7. 常见问题排查

- **报错 `redirect_uri 参数错误`（错误码 10003）**：
  - 微信开放平台/公众号的授权回调域只填 `id.farfarfun.com`，不能含 `https://` 或 `/callback`。
  - 核对 Casdoor `app.conf` 中的 `origin` 是否为 `https://id.farfarfun.com`。
- **报错 `invalid ip`（错误码 40164）**：公众号未将 Casdoor 服务器的公网出口 IP 加入 IP 白名单。
- **微信登录用户没有邮箱/手机号**：微信不提供邮箱/手机号，用户登录后可访问 `https://id.farfarfun.com/account` 自行绑定邮箱或手机号，以便后续用其他方式登录同一身份。
