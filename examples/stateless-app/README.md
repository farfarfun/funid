# 示例 3：无用户表轻应用接入（Stateless Session 模式）

适用于**没有任何本地用户表或数据库持久化需求**的轻量 Web 应用（例如轻量版 `funread` 阅读器、个人仪表盘、内部工具）。

## 核心特点

- **零数据库 / 零迁移**：不为了接 Casdoor 强行建 `user` 表。
- 仍严格执行 **Authorization Code + PKCE S256** 与 ID Token 校验。
- 验证成功后，将最小身份快照 `{iss, sub, name, role}` 存入服务端签名 `HttpOnly; Secure; SameSite=Lax` Cookie。
- 管理员接口每次请求实时核对 `user["iss"] == config.issuer` 且 `user["sub"] == config.admin_subject`。

## 运行测试

```bash
uv run pytest -v
```
