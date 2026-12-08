# 第三方登录 Provider 接入总览

在 `farfarfun` 认证体系中，所有第三方身份源（OAuth / OpenID / 邮箱 / 短信）均**只在 Casdoor 管理后台配置一次**，然后按需勾选挂载到各业务 Application（如 `funflix`、`funread`、`fungame`）。

业务应用**不需要**接触任何第三方平台的 AppID、AppSecret、证书或 SDK。

---

## 1. 已支持 / 推荐的 Provider 一览

| Provider | 分类 / 类型 | Casdoor 关键凭据字段 | 第三方平台回调地址 | 是否返回邮箱 | 详细指南 |
| --- | --- | --- | --- | --- | --- |
| **GitHub** | `OAuth` / `GitHub` | `Client ID`、`Client secret` | `https://id.farfarfun.com/callback` | 通常返回（取决于用户设置） | [github.md](github.md) |
| **Steam** | `OAuth` / `Steam` | **`Client secret`** 填 Web API Key（`Client ID` 留空） | 注册域名 `id.farfarfun.com` | **否**（`Email` 为空） | [steam.md](steam.md) |
| **微信（PC 扫码）** | `OAuth` / `WeChat` / `Web` | `Client ID`、`Client secret` | 授权回调域填 `id.farfarfun.com`（纯域名） | **否** | [wechat.md](wechat.md) |
| **微信（公众号内）** | `OAuth` / `WeChat` / `Mobile` | `Client ID 2`、`Client secret 2`、`Access token` | 网页授权域名填 `id.farfarfun.com` | **否** | [wechat.md](wechat.md) |
| **微信小程序** | `OAuth` / `WeChat Mini Program` | 小程序 `AppID`、`AppSecret` | 服务端 `code2session`（无需回调） | **否** | [wechat.md](wechat.md) |
| **QQ** | `OAuth` / `QQ` | `Client ID` (App ID)、`Client secret` (App Key) | `https://id.farfarfun.com/callback` | **否** | [qq.md](qq.md) |
| **支付宝** | `OAuth` / `Alipay` | `Client ID` (APPID) + **两张 `x509` Cert** | `https://id.farfarfun.com/callback` | **否** | [alipay.md](alipay.md) |
| **邮箱验证码** | `Email` / `Default` (SMTP) | SMTP Host / Port / 账号 / 授权码 | 无 | **是（已验证）** | [email-sms.md](email-sms.md) |
| **短信验证码** | `SMS` / 阿里云或腾讯云 | AccessKey / 签名 / 模板 ID | 无 | 否（返回已验证手机号） | [email-sms.md](email-sms.md) |

---

## 2. 将 Provider 挂载到 Application 的通用步骤

每配置完一个 Provider，还必须把它关联到具体的业务 Application，登录页才会显示对应入口：

1. 进入 Casdoor 管理后台 → **Applications** → 编辑目标应用（例如 `funflix`、`funread`、`fungame`）。
2. 在 **Providers** 列表中点击 **Add**，选择刚创建的 Provider：
   - **Can sign up**：是否允许**新用户**直接通过该三方登录自动创建账号。
     - 公开站点（如 `funread`、`fungame`）：通常开启 `true`。
     - 邀请制 / 私密站点（如私密部署的 `funflix`）：若只允许已有用户绑定后登录，可关闭 `Can sign up`，仅保留 `Can sign in = true`。
   - **Can sign in**：允许已关联账号通过此方式登录（通常开启 `true`）。
   - **Can unlink**：是否允许用户在个人中心解绑（需注意防止用户解绑唯一登录方式导致无法登录）。
   - **Prompted**：是否在登录页直接显示按钮。
   - **Rule**：一般保持 `None`（特殊如微信按需选 `All` 或区分端）。
3. 检查 **Signin methods**（登录方式列表）：
   - 密码登录：`Password`（按需开关）
   - 验证码登录：`Verification code`（关联 Email / SMS Provider 后生效）
   - 微信二维码标签页：`WeChat`（关联 WeChat Provider 后加入）
4. 点击 **Save** 保存，随后在无痕窗口访问对应业务应用的登录入口进行实测。

---

## 3. 账号绑定与合并规则（安全关键！）

在 Casdoor Application 的 **Binding rule**（账号自动匹配规则）设置中：

- **允许勾选**：`Email`、`Phone`（前提是邮箱/手机号经过验证码校验）。
- **严禁勾选**：`Name`（用户名/昵称可被他人抢注或碰撞，勾选 `Name` 会造成严重的账号接管风险！）。

### 无邮箱 / 无手机号的三方源（Steam、微信、QQ、支付宝）如何关联同一账号？

Steam、微信、QQ、支付宝默认都不提供已验证邮箱或手机号，因此：
1. 用户如果**先用邮箱/GitHub 注册了账号**，再直接点 Steam/微信/QQ 登录，Casdoor 无法自动匹配到原账号，可能会创建出一个新用户（除非关掉 `Can sign up`）。
2. **推荐流程**：
   - 用户先用常用方式登录 `https://id.farfarfun.com/account`（Casdoor 个人中心）。
   - 在个人中心的 **Third-party application** 列表中点击 **Link**，手动绑定 Steam、微信、QQ、支付宝、GitHub。
   - 绑定完成后，无论使用哪一个三方账号登录，都会落到**同一个 Casdoor `sub`**，全站所有业务应用自动共享同一身份。

---

## 4. 常见通用排查

| 现象 | 常见原因 | 排查方法 |
| --- | --- | --- |
| 三方平台报错 `redirect_uri mismatch` | 三方平台填成了业务应用地址，或 HTTP/HTTPS 不一致，或多写了尾部 `/` | 确认三方平台填的是 `https://id.farfarfun.com/callback`（微信填纯域名 `id.farfarfun.com`） |
| Casdoor 回调页白屏或 500 | `app.conf` 中 `origin` 未设为 `https://id.farfarfun.com`，或反代丢失 `Host` / `X-Forwarded-Proto` | 检查 `~/.farfarfun/casdoor/data/app.conf` 的 `origin` 与 Caddy 配置 |
| 登录页没出现图标 | Provider 建了但未添加到 Application 的 **Providers** 列表，或微信未在 **Signin methods** 加入 `WeChat` | 检查 Application 编辑页的 Providers 与 Signin methods |
| 新用户点击三方登录报不允许注册 | Application 禁用了注册或该 Provider 关闭了 `Can sign up` | 按站点策略核对 Application 的 `Enable sign up` 与 Provider 的 `Can sign up` |
