# 示例 4：CLI / 桌面 / 游戏客户端接入（Fungame 模式）

适用于无法安全保存 `client_secret` 的 **Public Client**（如终端 CLI、Pygame/Unity/Godot/Electron 桌面游戏或本地工具）。

## 包含模块

1. `funid_cli_login.py`：
   - 遵循 **RFC 8252**：启动仅绑定 `127.0.0.1` 的临时回环 HTTP 服务接收回调。
   - 生成 **PKCE S256** (`code_verifier` / `code_challenge`)、`state`、`nonce`，调起系统默认浏览器前往 Casdoor 登录（支持 Steam / QQ / 微信 / GitHub 等）。
   - 换取 Token 后校验 ID Token 的签名（通过 Casdoor JWKS）、`iss`、`aud`、`nonce`、`exp`，并将凭据以 `0600` 权限落盘（生产推荐优先使用系统 Keyring）。
2. `api_bearer_verifier.py`：
   - 配套的**游戏后端 API Bearer Access Token 校验器**，演示资源服务端如何缓存 JWKS 并严格验证 `Authorization: Bearer <access_token>` 的签名、`iss`、`aud`、`exp` 与 `sub`（拒绝将 ID Token 当作 API Bearer Token，拒绝 `alg: none`）。

## 运行测试

```bash
uv run pytest -v
```

## 本地交互式登录示例

```bash
# 先在 Casdoor 为 fungame-client 登记回调地址：http://127.0.0.1:18923/callback
uv run python funid_cli_login.py \
  --issuer https://id.farfarfun.com \
  --client-id fungame-client \
  --port 18923
```
