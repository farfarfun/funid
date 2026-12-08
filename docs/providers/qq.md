# QQ 互联登录接入指南

QQ 登录面向国内桌面与移动端用户，支持扫码与快捷登录，基于腾讯 **QQ 互联（OAuth 2.0）**。

---

## 1. 在 QQ 互联平台申请网站应用

1. 访问 [QQ 互联开放平台](https://connect.qq.com/)，登录并完成开发者实名认证（个人或企业均可，但应用审核严格程度不同）。
2. 进入 **应用管理 → 网站应用 → 创建应用**：
   - **网站名称 / 简介**：填写 `farfarfun` 统一认证入口说明（注意审核时会真实访问官网域名）。
   - **网站地址**：`https://id.farfarfun.com`（或主站 `https://farfarfun.com`）。
   - **ICP 备案号**：国内服务器必须具备有效的工信部 ICP 备案号，且网站底部需按要求展示备案号链接。
   - **网站回调域**：
     ```text
     https://id.farfarfun.com/callback
     ```
     > 可用 `;` 分隔多个回调地址（例如同时登记预发环境）。
3. 提交审核通过后，在应用详情中获取：
   - **APP ID**
   - **APP Key**

> **关于 UnionID**：如果未来有多个 QQ 应用（网站应用 + 移动应用）需要打通同一 QQ 身份，请在 QQ 互联应用权限页额外申请 **UnionID** 接口权限。

---

## 2. 在 Casdoor 添加 QQ Provider

1. 登录 Casdoor 管理后台 `https://id.farfarfun.com`。
2. 进入 **Identity → Providers → Add**。
3. 填写配置（对照 Casdoor `idp/qq.go` 实现，使用 `get_user_info` scope）：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_oauth_qq` |
| **Display name** | `QQ` |
| **Category** | `OAuth` |
| **Type** | `QQ` |
| **Client ID** | QQ 互联应用的 **APP ID** |
| **Client secret** | QQ 互联应用的 **APP Key** |

4. 点击 **Save** 保存。

---

## 3. 挂载到业务 Application

1. 进入 **Applications** → 编辑目标业务应用（如 `funflix`、`funread`、`fungame`）。
2. 在 **Providers** 栏点击 **Add**，选择 `provider_oauth_qq`。
3. 配置 `Can sign up` / `Can sign in` / `Can unlink`，点击 **Save**。

---

## 4. 审核与排查要点

### 审核通过率提升建议

- 审核期间确保 `https://id.farfarfun.com` 可正常打开且页面清晰展示站名、登录入口与底部备案号。
- 登录按钮需使用 QQ 互联官方规范图标，不要修改变形。
- 避免将测试域名或空白页提交审核。

### 常见报错

| 报错码 / 现象 | 原因 | 解决方法 |
| --- | --- | --- |
| `100010` (`redirect uri is illegal`) | QQ 互联配置的回调域与 `https://id.farfarfun.com/callback` 不匹配 | 核对协议 `https://`、域名、路径 `/callback` 完全一致 |
| 登录后无邮箱 | QQ 互联 `get_user_info` 仅返回昵称、头像、OpenID，不返回邮箱 | 属正常现象；用户可在 `id.farfarfun.com/account` 自行绑定邮箱或手机号，业务应用只认 `(iss, sub)` |
| 换 Token 失败 | `APP Key` 填错或过期 | 在 QQ 互联后台核对并重新复制 APP Key |
