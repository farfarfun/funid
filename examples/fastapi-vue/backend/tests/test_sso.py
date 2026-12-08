"""FastAPI Casdoor OIDC 集成完整自动化测试。"""

from __future__ import annotations

from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.responses import RedirectResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import load_oidc_config
from app.main import create_app
from app.models import Base, User


class FakeOidcClient:
    claims: dict[str, str] = {
        "iss": "https://id.farfarfun.com",
        "sub": "farfarfun/alice",
        "preferred_username": "alice",
    }

    async def authorize_redirect(self, request, redirect_uri: str) -> RedirectResponse:
        assert redirect_uri == "https://myapp.farfarfun.com/api/v1/auth/oidc/callback"
        return RedirectResponse("https://id.farfarfun.com/login/oauth/authorize", status_code=302)

    async def authorize_access_token(self, request) -> dict:
        return {"id_token": "validated-jwt", "userinfo": self.claims}


@pytest.fixture
def sso_config(tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_text(
        'oidc_issuer = "https://id.farfarfun.com"\n'
        'oidc_client_id = "myapp"\n'
        'oidc_client_secret = "super-secret"\n'
        'oidc_redirect_uri = "https://myapp.farfarfun.com/api/v1/auth/oidc/callback"\n'
        'oidc_admin_subject = "built-in/admin-uid"\n'
        "oidc_timeout_seconds = 60\n"
        'session_secret = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"\n'
        "session_max_age = 3600\n"
        "session_cookie_secure = true\n",
        encoding="utf-8",
    )
    cfg.chmod(0o600)
    return cfg


@pytest.mark.parametrize("bad_timeout", [0, -5, "nan", "abc"])
def test_rejects_invalid_timeout(bad_timeout) -> None:
    with pytest.raises(RuntimeError, match="oidc_timeout_seconds"):
        load_oidc_config(
            {
                "oidc_issuer": "https://id.farfarfun.com",
                "oidc_client_id": "myapp",
                "oidc_client_secret": "secret",
                "oidc_redirect_uri": "https://myapp.farfarfun.com/api/v1/auth/oidc/callback",
                "oidc_admin_subject": "built-in/admin-uid",
                "oidc_timeout_seconds": bad_timeout,
            }
        )


def test_rejects_partial_oidc_config() -> None:
    with pytest.raises(RuntimeError, match="五个 oidc_\\*"):
        load_oidc_config({"oidc_issuer": "https://id.farfarfun.com"})


async def test_login_redirect_sets_pkce_s256_state_nonce_and_secure_cookie(sso_config, tmp_path):
    app = create_app(sso_config, database_url=f"sqlite+aiosqlite:///{tmp_path / 't1.db'}")
    app.state.oidc_client.load_server_metadata = AsyncMock(
        return_value={"authorization_endpoint": "https://id.farfarfun.com/login/oauth/authorize"}
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://myapp.farfarfun.com"
    ) as client:
        resp = await client.get("/api/v1/auth/oidc/login")

    assert resp.status_code == 302
    params = parse_qs(urlsplit(resp.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"][0]
    assert params["state"][0]
    assert params["nonce"][0]
    cookie_header = resp.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "secure" in cookie_header
    assert "samesite=lax" in cookie_header


async def test_full_sso_lifecycle_and_security_guards(sso_config, tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 't2.db'}"
    app = create_app(sso_config, database_url=db_url)
    async with app.state.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    fake = FakeOidcClient()
    app.state.oidc_client = fake

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://myapp.farfarfun.com"
    ) as client:
        # 1. 配置探测 & 禁用本地密码登录
        assert (await client.get("/api/v1/auth/oidc/config")).json() == {"enabled": True}
        assert (await client.post("/api/v1/auth/login", json={})).status_code == 404
        assert (await client.post("/api/v1/auth/register", json={})).status_code == 404

        # 2. 普通用户首次登录
        await client.get("/api/v1/auth/oidc/login?next=/web/books/42")
        cb = await client.get("/api/v1/auth/oidc/callback")
        assert cb.status_code == 303
        assert cb.headers["location"] == "/web/books/42"

        me = (await client.get("/api/v1/auth/me")).json()
        assert me["role"] == "guest"
        assert me["username"].startswith("sso_alice_")
        assert (await client.get("/api/v1/items")).status_code == 200
        assert (await client.get("/api/v1/admin/stats")).status_code == 403

        # 3. 开放重定向拦截
        await client.get("/api/v1/auth/oidc/login?next=https://evil.example.com/")
        cb2 = await client.get("/api/v1/auth/oidc/callback")
        assert cb2.headers["location"] == "/web/"

        # 4. 重复登录指向同一用户，且无本地密码
        async with app.state.session_maker() as db:
            users = (await db.scalars(select(User))).all()
            assert len(users) == 1
            assert users[0].password_hash is None
            users[0].is_active = False
            await db.commit()

        # 5. 停用用户立即被拦截
        assert (await client.get("/api/v1/items")).status_code == 403
        await client.get("/api/v1/auth/oidc/login")
        assert (await client.get("/api/v1/auth/oidc/callback")).status_code == 403

        # 6. 同名 admin 普通用户不能提权
        fake.claims = {
            "iss": "https://id.farfarfun.com",
            "sub": "farfarfun/fake-admin",
            "preferred_username": "admin",
        }
        await client.get("/api/v1/auth/oidc/login")
        assert (await client.get("/api/v1/auth/oidc/callback")).status_code == 303
        assert (await client.get("/api/v1/auth/me")).json()["role"] == "guest"
        assert (await client.get("/api/v1/admin/stats")).status_code == 403

        # 7. 真正的统一管理员可进入管理接口
        fake.claims = {
            "iss": "https://id.farfarfun.com",
            "sub": "built-in/admin-uid",
            "preferred_username": "admin",
        }
        await client.get("/api/v1/auth/oidc/login")
        cb_admin = await client.get("/api/v1/auth/oidc/callback")
        assert cb_admin.status_code == 303
        assert cb_admin.headers["location"] == "/web/dashboard"
        assert (await client.get("/api/v1/admin/stats")).status_code == 200

        # 8. 登出后本应用会话失效
        assert (await client.post("/api/v1/auth/logout")).status_code == 200
        assert (await client.get("/api/v1/auth/me")).status_code == 401

        # 9. 错误 issuer 被拒绝
        fake.claims = {"iss": "https://evil-id.example.com", "sub": "built-in/admin-uid"}
        assert (await client.get("/api/v1/auth/oidc/callback")).status_code == 400

    await app.state.engine.dispose()
