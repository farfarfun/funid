# 支付宝（Alipay）登录接入指南

Casdoor 的支付宝 OAuth 登录采用 **RSA2 公钥证书模式**（而非普通密钥模式），需要在 Casdoor 的 **Certs** 页面先录入两张 `x509` 证书，再在 Provider 中关联。

---

## 1. 在支付宝开放平台准备 APPID 与三份证书

1. 登录 [支付宝开放平台](https://open.alipay.com/)，完成开发者入驻。
2. 进入控制台 → 创建 **网页&移动应用**，记录应用的 **APPID**，并为应用添加能力 **「获取会员基础信息」**（`auth_user` 授权登录）。
3. 使用官方「支付宝开放平台密钥工具」生成 **RSA2（2048 位）** 密钥对与 CSR 文件，得到：
   - 应用私钥：`appPrivateKey.txt`（妥善保密，绝不提交仓库）
   - 应用公钥 / CSR 文件
4. 在支付宝应用详情 → **开发设置 → 接口加签方式** 中选择 **公钥证书模式**，上传 CSR 文件后，下载以下三份证书文件：
   - `appCertPublicKey.crt`（应用公钥证书）
   - `alipayCertPublicKey.crt`（支付宝公钥证书）
   - `alipayRootCert.crt`（支付宝根证书）
5. 在 **开发设置 → 授权回调地址** 中填写 Casdoor 的全局回调地址：
   ```text
   https://id.farfarfun.com/callback
   ```
6. 确认应用已提交并上线（上线前可在沙箱或绑定测试账号验证）。

---

## 2. 在 Casdoor 创建两张证书（Certs）

登录 Casdoor 管理后台 `https://id.farfarfun.com`，进入 **Certs → Add**，按顺序创建两张证书。

### 2.1 应用证书（例如命名 `cert_alipay_app`）

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `cert_alipay_app` |
| **Display name** | `Alipay App Cert` |
| **Scope** | `JWT` 或默认（保持与 **Type** 匹配） |
| **Type** | `x509` |
| **Certificate** | 粘贴 `appCertPublicKey.crt` 的完整文件内容 |
| **Private key** | 粘贴 `appPrivateKey.txt` 的完整内容（如工具导出为裸 Base64，请确认是否需按 PEM `-----BEGIN PRIVATE KEY-----` 格式包裹，参考下方排错） |

### 2.2 根证书（例如命名 `cert_alipay_root`）

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `cert_alipay_root` |
| **Display name** | `Alipay Root Cert` |
| **Type** | `x509` |
| **Certificate** | 粘贴 `alipayCertPublicKey.crt` 的完整文件内容 |
| **Private key** | 粘贴 `alipayRootCert.crt` 的完整文件内容（注意：Casdoor 复用此字段存放根证书！） |

> **极易填反的地方**：
> - 应用证书的 `Certificate` 是 `appCertPublicKey.crt`，`Private key` 是 `appPrivateKey.txt`。
> - 根证书的 `Certificate` 是 `alipayCertPublicKey.crt`，`Private key` 是 `alipayRootCert.crt`。

---

## 3. 在 Casdoor 添加 Alipay Provider

1. 进入 **Identity → Providers → Add**。
2. 填写配置：

| Casdoor 字段 | 填写内容 |
| --- | --- |
| **Name** | `provider_oauth_alipay` |
| **Display name** | `支付宝` |
| **Category** | `OAuth` |
| **Type** | `Alipay` |
| **Client ID** | 支付宝应用的 **APPID** |
| **Cert**（应用证书） | 选择 `cert_alipay_app` |
| **Root Cert**（根证书） | 选择 `cert_alipay_root` |

3. 点击 **Save** 保存。

---

## 4. 挂载到业务 Application

1. 进入 **Applications** → 编辑目标业务应用（如 `funflix`、`funread`、`fungame`）。
2. 在 **Providers** 栏点击 **Add**，选择 `provider_oauth_alipay`。
3. 设置 `Can sign up` / `Can sign in` / `Can unlink`，保存。

---

## 5. 关键风险提示：`user_id` 与 `open_id` 迁移

根据 Casdoor 官方实现与支付宝开放平台政策：

- 早期支付宝应用返回 `user_id`（2088 开头），2023 年后新建应用全面切换为应用级 `open_id`。
- Casdoor 优先取 `user_id`，若为空则回退使用 `open_id`；两者皆空会报错 `alipay GetUserInfo error: both user_id and open_id are empty`。
- **切勿在已有线上用户后，把支付宝应用从 `user_id` 切换为 `open_id`**，否则所有老用户的支付宝绑定 ID 都会变化，导致无法匹配原有 Casdoor 账号。

---

## 6. 常见报错排查

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `asn1: syntax error: sequence truncated` | 证书与私钥填错位置，或私钥未正确粘贴完整 | 逐一核对两张 `x509` 证书的 4 个字段映射，确保未漏行、无多余空格 |
| `failed to compute app_cert_sn` / `alipay_root_cert_sn` | 证书不是支付宝官方下载的 `.crt` 公钥证书（例如误用了普通公钥字符串） | 确认在支付宝控制台开启了「公钥证书模式」并下载三份 `.crt` 文件 |
| 回调后报权限不足 / `insufficient-isv-permissions` | 应用未开通「获取会员基础信息」能力或未上线 | 在支付宝开放平台产品绑定页添加该能力并完成上线 |
| 登录后无邮箱 | 支付宝基础授权不返回邮箱 | 正常现象；用户在 `id.farfarfun.com/account` 绑定邮箱/手机即可 |
