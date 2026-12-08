"""CLI / 游戏客户端 PKCE 登录与服务端 JWKS 验签自动化测试。"""

from __future__ import annotations

import base64
import hashlib
import os
import stat
import threading
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from joserfc import jwk, jwt

from api_bearer_verifier import BearerTokenVerifier
from funid_cli_login import (
    build_authorize_url,
    generate_pkce_pair,
    save_credentials,
    verify_id_token,
    wait_for_loopback_callback,
)


@pytest.fixture
def rsa_keypair():
    key = jwk.RSAKey.generate_key(2048, parameters={"kid": "casdoor-test-key", "use": "sig"})
    jwks = {"keys": [key.as_dict(private=False)]}
    return key, jwks


def test_pkce_s256_matches_rfc7636() -> None:
    pkce = generate_pkce_pair()
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(pkce.code_verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert pkce.method == "S256"
    assert pkce.code_challenge == expected

    url = build_authorize_url(
        "https://id.farfarfun.com/login/oauth/authorize",
        client_id="fungame-client",
        redirect_uri="http://127.0.0.1:18923/callback",
        pkce=pkce,
        state="state-123",
        nonce="nonce-456",
    )
    params = parse_qs(urlsplit(url).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"] == [expected]
    assert params["state"] == ["state-123"]
    assert params["nonce"] == ["nonce-456"]


def test_loopback_callback_accepts_matching_state_and_rejects_mismatch() -> None:
    port = 18929
    result: dict[str, str] = {}

    def run_wait():
        result["code"] = wait_for_loopback_callback(port, expected_state="good-state", timeout=5)

    t = threading.Thread(target=run_wait)
    t.start()
    time.sleep(0.15)
    resp = httpx.get(f"http://127.0.0.1:{port}/callback?code=auth-code-xyz&state=good-state")
    t.join(timeout=3)
    assert resp.status_code == 200
    assert result["code"] == "auth-code-xyz"

    # state 不匹配必须报错
    err_holder: list[Exception] = []

    def run_bad():
        try:
            wait_for_loopback_callback(port + 1, expected_state="expected", timeout=5)
        except Exception as exc:  # noqa: BLE001
            err_holder.append(exc)

    t2 = threading.Thread(target=run_bad)
    t2.start()
    time.sleep(0.15)
    resp2 = httpx.get(f"http://127.0.0.1:{port + 1}/callback?code=abc&state=tampered")
    t2.join(timeout=3)
    assert resp2.status_code == 400
    assert err_holder and "state" in str(err_holder[0])


def test_id_token_and_bearer_access_token_verification(rsa_keypair, tmp_path) -> None:
    key, jwks = rsa_keypair
    now = int(time.time())

    # 1. 合法 ID Token 校验通过
    id_tok = jwt.encode(
        {"alg": "RS256", "kid": "casdoor-test-key"},
        {
            "iss": "https://id.farfarfun.com",
            "aud": "fungame-client",
            "sub": "farfarfun/player1",
            "nonce": "n-123",
            "exp": now + 600,
        },
        key,
    )
    claims = verify_id_token(
        id_tok,
        jwks,
        expected_issuer="https://id.farfarfun.com",
        expected_client_id="fungame-client",
        expected_nonce="n-123",
    )
    assert claims["sub"] == "farfarfun/player1"

    # 2. 独立游戏 API 校验 Access Token
    verifier = BearerTokenVerifier(
        issuer="https://id.farfarfun.com",
        expected_audience="fungame-client",
        admin_subject="built-in/admin-uid",
        static_jwks=jwks,
    )
    access_tok = jwt.encode(
        {"alg": "RS256", "kid": "casdoor-test-key"},
        {
            "iss": "https://id.farfarfun.com",
            "aud": "fungame-client",
            "sub": "built-in/admin-uid",
            "exp": now + 600,
        },
        key,
    )
    principal = verifier.verify_access_token(access_tok)
    assert principal.subject == "built-in/admin-uid"
    assert principal.is_admin is True

    # 3. 拒绝将 ID Token（带 nonce）当作 Bearer Access Token
    with pytest.raises(ValueError, match="ID Token"):
        verifier.verify_access_token(id_tok)

    # 4. 拒绝跨应用 audience 的 Token
    other_app_tok = jwt.encode(
        {"alg": "RS256", "kid": "casdoor-test-key"},
        {
            "iss": "https://id.farfarfun.com",
            "aud": "funflix",
            "sub": "built-in/admin-uid",
            "exp": now + 600,
        },
        key,
    )
    with pytest.raises(ValueError, match="Access Token"):
        verifier.verify_access_token(other_app_tok)

    # 5. 凭据落盘权限必须为 0600
    cred_path = tmp_path / "fungame" / "credentials.json"
    save_credentials(cred_path, {"sub": "farfarfun/player1", "access_token": "tok"})
    mode = stat.S_IMODE(os.stat(cred_path).st_mode)
    assert mode == 0o600
