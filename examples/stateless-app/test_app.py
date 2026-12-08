"""无用户表轻应用 Casdoor OIDC 测试。"""

from __future__ import annotations

import pytest
from fastapi.responses import RedirectResponse
from httpx import ASGITransport, AsyncClient

from app import create_app


class FakeOidcClient:
    claims: dict[str, str] = {
        "iss": "https://id.farfarfun.com",
        "sub": "farfarfun/reader1",
        "preferred_username": "reader1",
    }

    async def authorize_redirect(self, request, redirect_uri: str) -> RedirectResponse:
        return RedirectResponse("https://id.farfarfun.com/login/oauth/authorize", status_code=302)

    async def authorize_access_token(self, request) -> dict:
        return {"id_token": "jwt", "userinfo": self.claims}


@pytest.fixture
def cfg_file(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text(
        'oidc_issuer = "https://id.farfarfun.com"\n'
        'oidc_client_id = "funread"\n'
        'oidc_client_secret = "secret"\n'
        'oidc_redirect_uri = "https://read.farfarfun.com/api/v1/auth/oidc/callback"\n'
        'oidc_admin_subject = "built-in/admin-uid"\n'
        'session_secret = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"\n'
        "session_cookie_secure = true\n",
        encoding="utf-8",
    )
    return p


async def test_stateless_login_admin_guard_and_logout(cfg_file):
    app = create_app(cfg_file)
    fake = FakeOidcClient()
    app.state.oidc_client = fake

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://read.farfarfun.com"
    ) as client:
        assert (await client.get("/api/v1/auth/me")).status_code == 401

        await client.get("/api/v1/auth/oidc/login?next=/book/9")
        cb = await client.get("/api/v1/auth/oidc/callback")
        assert cb.status_code == 303
        assert cb.headers["location"] == "/book/9"

        me = (await client.get("/api/v1/auth/me")).json()
        assert me["sub"] == "farfarfun/reader1"
        assert me["role"] == "guest"
        assert (await client.get("/api/v1/admin/library")).status_code == 403

        # 管理员身份
        fake.claims = {
            "iss": "https://id.farfarfun.com",
            "sub": "built-in/admin-uid",
            "preferred_username": "admin",
        }
        await client.get("/api/v1/auth/oidc/login")
        assert (await client.get("/api/v1/auth/oidc/callback")).status_code == 303
        assert (await client.get("/api/v1/admin/library")).status_code == 200

        # 登出失效
        await client.post("/api/v1/auth/logout")
        assert (await client.get("/api/v1/auth/me")).status_code == 401
