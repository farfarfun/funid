"""Alembic 迁移模板：为现有 user 表添加 OIDC 联合唯一身份约束并允许无本地密码。

适用于从本地密码登录平滑升级到 Casdoor SSO 的应用（同时兼容 SQLite 与 PostgreSQL）。
使用前请将 revision / down_revision 和表名按业务实际情况修改。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "replace_with_new_revision"
down_revision: str | None = "replace_with_previous_revision"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("oidc_issuer", sa.String(255), nullable=True))
        batch.add_column(sa.Column("oidc_subject", sa.String(255), nullable=True))
        batch.create_unique_constraint(
            "uq_user_oidc_identity", ["oidc_issuer", "oidc_subject"]
        )
        batch.alter_column(
            "password_hash",
            existing_type=sa.String(128),
            existing_nullable=False,
            nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.alter_column(
            "password_hash",
            existing_type=sa.String(128),
            existing_nullable=True,
            nullable=False,
        )
        batch.drop_constraint("uq_user_oidc_identity", type_="unique")
        batch.drop_column("oidc_subject")
        batch.drop_column("oidc_issuer")
