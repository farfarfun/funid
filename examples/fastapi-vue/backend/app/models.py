"""本地最小用户表模型：通过 (oidc_issuer, oidc_subject) 联合唯一约束绑定身份。"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "user"
    __table_args__ = (
        sa.UniqueConstraint("username", name="uq_user_username"),
        sa.UniqueConstraint("oidc_issuer", "oidc_subject", name="uq_user_oidc_identity"),
    )

    id: Mapped[str] = mapped_column(
        sa.String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    username: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    # SSO 用户不需要本地密码，password_hash 必须允许 NULL
    password_hash: Mapped[str | None] = mapped_column(sa.String(128), nullable=True)
    role: Mapped[str] = mapped_column(sa.String(16), nullable=False, default="guest")
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    oidc_issuer: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    oidc_subject: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
