"""Casdoor OIDC 路由与安全工具（对照 Funflix 生产实现）。"""

from __future__ import annotations

import hashlib
import logging
import posixpath
from urllib.parse import urlsplit

import httpx
from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.applications import Starlette

from app.config import OidcConfig, load_oidc_config
from app.models import User

router = APIRouter(prefix="/auth/oidc", tags=["auth"])
logger = logging.getLogger(__name__)
_MAX_NEXT_LENGTH = 512
SESSION_USER_ID_KEY = "user_id"


async def get_db_session(request: Request):
    async with request.app.state.session_maker() as session:
        yield session


def configure_oidc(app: Starlette, raw_config: dict) -> bool:
    config = load_oidc_config(raw_config)
    app.state.oidc_config = config
    if config is None:
        return False
    oauth = OAuth()
    app.state.oidc_client = oauth.register(
        name="casdoor",
        client_id=config.client_id,
        client_secret=config.client_secret,
        server_metadata_url=f"{config.issuer}/.well-known/openid-configuration",
        client_kwargs={
            "scope": "openid profile email",
            "code_challenge_method": "S256",
            "timeout": config.timeout_seconds,
        },
    )
    return True


def safe_next_path(value: str, prefix: str = "/web/") -> str:
    """只放行站内受控路径，拦截开放重定向、协议相对 URL、反斜杠与路径穿越。"""
    base = prefix.rstrip("/")
    if (
        not value
        or len(value) > _MAX_NEXT_LENGTH
        or not value.startswith(prefix)
        or value.startswith("//")
        or "\\" in value
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        return prefix
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return prefix
    normalized = posixpath.normpath(parts.path)
    if normalized != base and not normalized.startswith(prefix):
        return prefix
    return value


def build_sso_username(issuer: str, subject: str, preferred: str) -> str:
    digest = hashlib.sha256(f"{issuer}\0{subject}".encode()).hexdigest()[:16]
    base = "".join(c if c.isalnum() or c in "_-" else "_" for c in preferred).strip("_")[:39]
    return f"sso_{base or 'user'}_{digest}"


@router.get("/config")
async def oidc_config(request: Request) -> dict[str, bool]:
    return {"enabled": request.app.state.oidc_config is not None}


@router.get("/login")
async def oidc_login(request: Request, next: str = "/web/") -> RedirectResponse:
    config: OidcConfig | None = request.app.state.oidc_config
    if config is None:
        raise HTTPException(404, "未配置单点登录")
    request.session["sso_next"] = safe_next_path(next)
    try:
        return await request.app.state.oidc_client.authorize_redirect(request, config.redirect_uri)
    except httpx.HTTPError as err:
        logger.warning("OIDC authorize_redirect 失败：%s", err)
        raise HTTPException(502, "单点登录服务暂不可用") from err


@router.get("/callback")
async def oidc_callback(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    config: OidcConfig | None = request.app.state.oidc_config
    if config is None:
        raise HTTPException(404, "未配置单点登录")
    try:
        token = await request.app.state.oidc_client.authorize_access_token(request)
    except (OAuthError, JoseError) as err:
        raise HTTPException(400, "单点登录校验失败") from err
    except httpx.HTTPError as err:
        logger.warning("OIDC authorize_access_token 失败：%s", err)
        raise HTTPException(502, "单点登录服务暂不可用") from err

    claims = token.get("userinfo")
    if (
        not token.get("id_token")
        or not claims
        or claims.get("iss") != config.issuer
        or not claims.get("sub")
    ):
        raise HTTPException(400, "单点登录身份无效")

    subject = str(claims["sub"])
    if len(subject) > 255:
        raise HTTPException(400, "单点登录身份过长")

    query = select(User).where(User.oidc_issuer == config.issuer, User.oidc_subject == subject)
    user = await session.scalar(query)
    role = "admin" if subject == config.admin_subject else "guest"

    if user is None:
        preferred = str(claims.get("preferred_username") or subject.rsplit("/", 1)[-1])
        user = User(
            username=build_sso_username(config.issuer, subject, preferred),
            password_hash=None,
            role=role,
            oidc_issuer=config.issuer,
            oidc_subject=subject,
        )
        session.add(user)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            user = await session.scalar(query)
            if user is None:
                raise

    if not user.is_active:
        request.session.pop(SESSION_USER_ID_KEY, None)
        request.session.pop("sso_next", None)
        raise HTTPException(403, "账号已停用")

    if user.role != role:
        user.role = role
        await session.commit()

    request.session[SESSION_USER_ID_KEY] = user.id
    next_path = safe_next_path(request.session.pop("sso_next", "/web/"))
    if next_path == "/web/" and user.role == "admin":
        next_path = "/web/dashboard"
    return RedirectResponse(next_path, status_code=303)
