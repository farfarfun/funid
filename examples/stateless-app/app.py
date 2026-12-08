"""无用户表轻应用 Casdoor OIDC 参考实现（单文件精简版）。"""

from __future__ import annotations

import posixpath
import secrets
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

import httpx
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from starlette.middleware.sessions import SessionMiddleware

SESSION_IDENTITY_KEY = "oidc_identity"


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    admin_subject: str
    timeout_seconds: float = 120.0


def safe_next_path(value: str) -> str:
    if (
        not value
        or len(value) > 512
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        return "/"
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return "/"
    normalized = posixpath.normpath(parts.path)
    return value if normalized.startswith("/") else "/"


def _load_config(path: Path | None) -> tuple[dict[str, Any], OidcConfig | None]:
    raw = tomllib.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {}
    keys = ("issuer", "client_id", "client_secret", "redirect_uri", "admin_subject")
    values = {k: str(raw.get(f"oidc_{k}") or "").strip() for k in keys}
    if not any(values.values()):
        return raw, None
    if not all(values.values()):
        raise RuntimeError("五个 oidc_* 配置项必须全部填写")
    issuer = values["issuer"].rstrip("/")
    if urlsplit(issuer).scheme != "https" or urlsplit(values["redirect_uri"]).scheme != "https":
        raise RuntimeError("oidc_issuer 和 oidc_redirect_uri 必须使用 HTTPS")
    cfg = OidcConfig(
        issuer=issuer,
        client_id=values["client_id"],
        client_secret=values["client_secret"],
        redirect_uri=values["redirect_uri"],
        admin_subject=values["admin_subject"],
        timeout_seconds=float(raw.get("oidc_timeout_seconds", 120)),
    )
    return raw, cfg


def require_user(request: Request) -> dict[str, str]:
    identity = request.session.get(SESSION_IDENTITY_KEY)
    if not isinstance(identity, dict) or not identity.get("sub"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "请先登录")
    return identity


def require_admin(
    request: Request,
    identity: Annotated[dict[str, str], Depends(require_user)],
) -> dict[str, str]:
    cfg: OidcConfig | None = request.app.state.oidc_config
    if (
        cfg is None
        or identity.get("iss") != cfg.issuer
        or identity.get("sub") != cfg.admin_subject
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    return identity


def create_app(config_path: Path | None = None) -> FastAPI:
    raw, oidc_cfg = _load_config(config_path)
    app = FastAPI(title="funread stateless OIDC example")
    app.state.oidc_config = oidc_cfg

    app.add_middleware(
        SessionMiddleware,
        secret_key=str(raw.get("session_secret") or secrets.token_hex(32)),
        max_age=int(raw.get("session_max_age", 2592000)),
        same_site="lax",
        https_only=bool(raw.get("session_cookie_secure", True)),
    )

    if oidc_cfg is not None:
        oauth = OAuth()
        app.state.oidc_client = oauth.register(
            name="casdoor",
            client_id=oidc_cfg.client_id,
            client_secret=oidc_cfg.client_secret,
            server_metadata_url=f"{oidc_cfg.issuer}/.well-known/openid-configuration",
            client_kwargs={
                "scope": "openid profile email",
                "code_challenge_method": "S256",
                "timeout": oidc_cfg.timeout_seconds,
            },
        )

    @app.get("/api/v1/auth/oidc/config")
    async def oidc_config() -> dict[str, bool]:
        return {"enabled": app.state.oidc_config is not None}

    @app.get("/api/v1/auth/oidc/login")
    async def oidc_login(request: Request, next: str = "/") -> RedirectResponse:
        if app.state.oidc_config is None:
            raise HTTPException(404, "未配置单点登录")
        request.session["sso_next"] = safe_next_path(next)
        try:
            return await app.state.oidc_client.authorize_redirect(
                request, app.state.oidc_config.redirect_uri
            )
        except httpx.HTTPError as err:
            raise HTTPException(502, "单点登录服务暂不可用") from err

    @app.get("/api/v1/auth/oidc/callback")
    async def oidc_callback(request: Request) -> RedirectResponse:
        cfg: OidcConfig | None = app.state.oidc_config
        if cfg is None:
            raise HTTPException(404, "未配置单点登录")
        try:
            token = await app.state.oidc_client.authorize_access_token(request)
        except (OAuthError, JoseError) as err:
            raise HTTPException(400, "单点登录校验失败") from err
        except httpx.HTTPError as err:
            raise HTTPException(502, "单点登录服务暂不可用") from err

        claims = token.get("userinfo")
        if (
            not token.get("id_token")
            or not claims
            or claims.get("iss") != cfg.issuer
            or not claims.get("sub")
        ):
            raise HTTPException(400, "单点登录身份无效")

        subject = str(claims["sub"])
        role = "admin" if subject == cfg.admin_subject else "guest"
        request.session[SESSION_IDENTITY_KEY] = {
            "iss": cfg.issuer,
            "sub": subject,
            "name": str(claims.get("name") or claims.get("preferred_username") or subject),
            "role": role,
        }
        return RedirectResponse(safe_next_path(request.session.pop("sso_next", "/")), status_code=303)

    @app.get("/api/v1/auth/me")
    async def me(identity: Annotated[dict[str, str], Depends(require_user)]) -> dict[str, str]:
        return identity

    @app.post("/api/v1/auth/logout")
    async def logout(request: Request) -> dict[str, bool]:
        request.session.clear()
        return {"ok": True}

    @app.get("/api/v1/admin/library")
    async def admin_library(admin: Annotated[dict[str, str], Depends(require_admin)]) -> dict:
        return {"admin": admin["sub"], "writable": True}

    return app


app = create_app(Path.home() / ".farfarfun" / "funread" / "config.toml")
