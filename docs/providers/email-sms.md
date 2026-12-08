# 邮箱与短信验证码 Provider 配置指南

除了 GitHub、Steam、微信、QQ、支付宝等第三方登录外，建议为 `id.farfarfun.com` 至少配置 **邮箱验证码**（零额外审核成本），并按需配置 **短信验证码**，作为：

1. 无第三方账号用户的通用注册/登录入口；
2. 手机普通浏览器（无法走微信内置授权时）的可靠登录方式；
3. 账号找回、敏感操作与 MFA 兜底渠道；
4. 跨三方登录账号自动关联的唯一可信依据（Application 的 `Binding rule` 仅允许使用已验证的 `Email` / `Phone`）。

---

## 1. 邮箱验证码（SMTP Email Provider）

### 1.1 准备 SMTP 凭据

可使用企业邮箱、QQ 邮箱、网易邮箱、Resend / AWS SES / 阿里云邮件推送等发信服务，准备好：
- **SMTP Host**（如 `smtp.qq.com`、`smtpdm.aliyun.com`、`smtp.resend.com`）
- **Port**（推荐 `465` SSL/TLS 或 `587` STARTTLS）
- **发信账号** 与 **授权码 / SMTP Password**
- **发件人地址（From）**（如 `no-reply@farfarfun.com`）

### 1.2 在 Casdoor 配置 Email Provider

1. 进入 **Identity → Providers → Add**。
2. 填写：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_email_smtp` |
| **Display name** | `Email SMTP` |
| **Category** | `Email` |
| **Type** | `Default` |
| **Username** | SMTP 登录账号 |
| **Password** | SMTP 授权码 / 密码（**不要用邮箱网页登录密码**） |
| **Host** | SMTP 服务器地址 |
| **Port** | `465`（勾选 SSL）或 `587` |
| **From address** | 发件邮箱（如 `no-reply@farfarfun.com`） |
| **From name** | `farfarfun ID` |
| **Email title / content** | 自定义包含 `%s` 验证码占位符的中文邮件模板 |

3. **务必先测试发送**：在 Provider 页面填写你的测试邮箱地址，点击 **Send Testing Email**，确认收到邮件且未进垃圾箱后再保存。

---

## 2. 短信验证码（SMS Provider）

### 2.1 准备短信服务（阿里云 / 腾讯云）

1. 在阿里云短信服务或腾讯云 SMS 控制台申请：
   - **短信签名**（如 `farfarfun`，需按国内合规要求审核）
   - **验证码模板**（如 `您的验证码为 ${code}，5 分钟内有效，请勿泄露给他人。`）
   - **最小权限子账号 AccessKey ID / Secret**（仅授予短信发送权限，不要用主账号密钥）

### 2.2 在 Casdoor 配置 SMS Provider

1. 进入 **Identity → Providers → Add**。
2. 填写：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_sms_aliyun`（或 `provider_sms_tencent`） |
| **Category** | `SMS` |
| **Type** | `Aliyun SMS` 或 `Tencent Cloud SMS` |
| **Access key / Secret** | 仅具发信权限的 IAM 子账号密钥 |
| **Sign name** | 已过审的短信签名 |
| **Template code** | 已过审的验证码模板 ID |
| **App ID** | 腾讯云 SMS 必填（阿里云留空） |

3. 使用页面的 **Send Testing SMS** 向自己手机号测试发送成功后再保存。

---

## 3. 挂载到 Application 并启用验证码登录

1. 进入 **Applications** → 编辑目标业务应用。
2. 在 **Providers** 中添加 `provider_email_smtp`（以及按需添加 `provider_sms_*`）。
3. 在 **Signin methods** 中确保包含 **`Verification code`**：
   - 若同时提供邮箱与短信，规则可设为 `All`；只配邮箱则设为 `Email only`。
4. 检查 **Signup items**：
   - 保持 `Email`（或 `Phone`）在普通注册时启用验证码校验（`Rule: Normal`），防止虚假邮箱注册与撞库。
5. 检查 **Binding rule**：
   - 仅勾选 `Email`、`Phone`，**不要勾选 `Name`**。
6. 验证码有效期与限流：
   - `fundeploy` 生成的 `~/.farfarfun/casdoor/data/app.conf` 默认将验证码有效期设为 **5 分钟**（`verificationCodeTimeout = 5`）。
   - 建议同时在 Casdoor 开启图形验证码 Provider（如 Cloudflare Turnstile / hCaptcha / Casdoor Default Captcha）防短信轰炸。
