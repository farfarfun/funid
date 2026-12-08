"""独立游戏 / 移动端 API 服务端 Access Token 校验器（基于 Casdoor JWKS）。

重要安全要求：
1. 独立 API 应校验 Access Token 的签名、iss、aud、exp、sub，不可把 ID Token 当作 Bearer Token。
2. 仅允许非对称签名算法（如 RS256 / ES256），拒绝 alg=none 或对称算法混淆。
3. 管理员接口仍须核对 sub == admin_subject。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
from joserfc import jwk, jwt
from joserfc.errors import JoseError


@dataclass(frozen=True)
class VerifiedPrincipal:
    issuer: str
    subject: str
    is_admin: bool
    claims: dict[str, Any]


class BearerTokenVerifier:
    def __init__(
        self,
        *,
        issuer: str,
        expected_audience: str,
        admin_subject: str,
        jwks_cache_ttl: float = 300.0,
        static_jwks: dict[str, Any] | None = None,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.expected_audience = expected_audience
        self.admin_subject = admin_subject
        self.jwks_cache_ttl = jwks_cache_ttl
        self._jwks_cache: jwk.KeySet | None = (
            jwk.KeySet.import_key_set(static_jwks) if static_jwks else None
        )
        self._jwks_expires_at: float = float("inf") if static_jwks else 0.0

    def _get_key_set(self) -> jwk.KeySet:
        now = time.monotonic()
        if self._jwks_cache is not None and now < self._jwks_expires_at:
            return self._jwks_cache
        with httpx.Client(timeout=15.0) as client:
            meta = (
                client.get(f"{self.issuer}/.well-known/openid-configuration")
                .raise_for_status()
                .json()
            )
            if meta.get("issuer") != self.issuer:
                raise ValueError("Discovery issuer 与配置不一致")
            jwks_data = client.get(meta["jwks_uri"]).raise_for_status().json()
        self._jwks_cache = jwk.KeySet.import_key_set(jwks_data)
        self._jwks_expires_at = now + self.jwks_cache_ttl
        return self._jwks_cache

    def verify_access_token(self, token: str) -> VerifiedPrincipal:
        try:
            decoded = jwt.decode(
                token,
                self._get_key_set(),
                algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"],
            )
            registry = jwt.JWTClaimsRegistry(
                iss={"essential": True, "value": self.issuer},
                aud={"essential": True, "value": self.expected_audience},
                sub={"essential": True},
                exp={"essential": True},
            )
            registry.validate(decoded.claims)
        except JoseError as err:
            raise ValueError(f"Access Token 校验失败：{err}") from err

        # 拒绝将含 nonce 的典型 ID Token 当作 API Access Token（防御误用）
        if "nonce" in decoded.claims:
            raise ValueError("禁止将 ID Token 用作 API Bearer Access Token")

        subject = str(decoded.claims["sub"])
        return VerifiedPrincipal(
            issuer=self.issuer,
            subject=subject,
            is_admin=(subject == self.admin_subject),
            claims=dict(decoded.claims),
        )
