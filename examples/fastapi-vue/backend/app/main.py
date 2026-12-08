"""FastAPI 应用装配：SessionMiddleware、SSO 门禁与本地登录禁用中间件。"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.middleware.sessions import SessionMiddleware

from app.config import load_session_config, read_config
from app.models import Base, User
from app.sso import SESSION_USER_ID_KEY, configure_oidc, get_db_session
from app.sso import router as sso_router


async def require_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> User:
    user_id = request.session.get(SESSION_USER_ID_KEY)
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "请先登录")
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        request.session.pop(SESSION_USER_ID_KEY, None)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "账号不可用")
    return user


async def require_admin_user(
    request: Request,
    user: Annotated[User, Depends(require_current_user)],
) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    config = request.app.state.oidc_config
    if config and (user.oidc_issuer != config.issuer or user.oidc_subject != config.admin_subject):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "需要管理员权限")
    return user


def create_app(
    config_path: Path | None = None,
    database_url: str = "sqlite+aiosqlite:///./example_app.db",
) -> FastAPI:
    raw = read_config(config_path)
    session_cfg = load_session_config(raw)
    engine = create_async_engine(database_url)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="farfarfun OIDC Reference App", lifespan=lifespan)
    app.state.engine = engine
    app.state.session_maker = session_maker

    app.add_middleware(
        SessionMiddleware,
        secret_key=session_cfg.session_secret,
        max_age=session_cfg.session_max_age,
        same_site="lax",
        https_only=session_cfg.session_cookie_secure,
    )

    sso_enabled = configure_oidc(app, raw)
    if sso_enabled:
        @app.middleware("http")
        async def disable_local_login(request: Request, call_next):
            if request.method == "POST" and request.url.path in {
                "/api/v1/auth/login",
                "/api/v1/auth/register",
            }:
                return JSONResponse({"detail": "请使用单点登录"}, status_code=404)
            return await call_next(request)

    app.include_router(sso_router, prefix="/api/v1")

    @app.get("/api/v1/auth/me")
    async def me(user: Annotated[User, Depends(require_current_user)]) -> dict[str, str]:
        return {"id": user.id, "username": user.username, "role": user.role}

    @app.post("/api/v1/auth/logout")
    async def logout(request: Request) -> dict[str, bool]:
        request.session.clear()
        return {"ok": True}

    @app.get("/api/v1/items")
    async def list_items(user: Annotated[User, Depends(require_current_user)]) -> dict:
        return {"viewer": user.username, "items": ["demo-item-1"]}

    @app.get("/api/v1/admin/stats")
    async def admin_stats(admin: Annotated[User, Depends(require_admin_user)]) -> dict:
        return {"operator": admin.username, "status": "ok"}

    return app


app = create_app()
