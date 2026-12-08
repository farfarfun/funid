"""配置文件读取与校验（严格读取受限 config.toml，不回退敏感环境变量）。"""

from __future__ import annotations

import math
import secrets
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DEFAULT_CONFIG_PATH = Path.home() / ".farfarfun" / "myapp" / "config.toml"


@dataclass(frozen=True)
class SessionConfig:
    session_secret: str
    session_max_age: int
    session_cookie_secure: bool
    ephemeral_secret: bool


@dataclass(frozen=True)
class OidcConfig:
    issuer: str
    client_id: str
    client_secret: str
    redirect_uri: str
    admin_subject: str
    timeout_seconds: float


def read_config(path: Path | None = None) -> dict[str, Any]:
    target = path or DEFAULT_CONFIG_PATH
    if not target.exists():
        return {}
    return tomllib.loads(target.read_text(encoding="utf-8"))


def load_session_config(raw: dict[str, Any]) -> SessionConfig:
    secret = str(raw.get("session_secret") or "").strip()
    ephemeral = not secret
    if ephemeral:
        secret = secrets.token_hex(32)
    max_age = int(raw.get("session_max_age", 2592000))
    if max_age <= 0:
        raise RuntimeError("session_max_age 必须是正整数")
    secure = bool(raw.get("session_cookie_secure", True))
    return SessionConfig(
        session_secret=secret,
        session_max_age=max_age,
        session_cookie_secure=secure,
        ephemeral_secret=ephemeral,
    )


def load_oidc_config(raw: dict[str, Any]) -> OidcConfig | None:
    keys = ("issuer", "client_id", "client_secret", "redirect_uri", "admin_subject")
    values = {k: str(raw.get(f"oidc_{k}") or "").strip() for k in keys}
    if not any(values.values()):
        return None
    if not all(values.values()):
        raise RuntimeError("配置文件中的五个 oidc_* 字段必须全部配置")

    issuer = values["issuer"].rstrip("/")
    issuer_url = urlsplit(issuer)
    if (
        issuer_url.scheme != "https"
        or not issuer_url.hostname
        or issuer_url.path
        or issuer_url.query
        or issuer_url.fragment
        or len(issuer) > 255
    ):
        raise RuntimeError("oidc_issuer 必须是无路径的 HTTPS 地址")

    redirect = urlsplit(values["redirect_uri"])
    if redirect.scheme != "https" or not redirect.hostname or redirect.query or redirect.fragment:
        raise RuntimeError("oidc_redirect_uri 必须是无查询参数和片段的 HTTPS 地址")

    raw_timeout = raw.get("oidc_timeout_seconds", 120)
    try:
        timeout = float(raw_timeout)
    except (TypeError, ValueError) as err:
        raise RuntimeError("oidc_timeout_seconds 必须是正数") from err
    if not math.isfinite(timeout) or timeout <= 0:
        raise RuntimeError("oidc_timeout_seconds 必须是正数")

    return OidcConfig(
        issuer=issuer,
        client_id=values["client_id"],
        client_secret=values["client_secret"],
        redirect_uri=values["redirect_uri"],
        admin_subject=values["admin_subject"],
        timeout_seconds=timeout,
    )
