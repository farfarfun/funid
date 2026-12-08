"""RFC 8252 Native / CLI / Game 客户端 Casdoor 登录示例（Authorization Code + PKCE S256）。"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import os
import secrets
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from joserfc import jwk, jwt

DEFAULT_CREDENTIAL_FILE = Path.home() / ".farfarfun" / "fungame" / "credentials.json"


@dataclass(frozen=True)
class PkcePair:
    code_verifier: str
    code_challenge: str
    method: str = "S256"


def generate_pkce_pair() -> PkcePair:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return PkcePair(code_verifier=verifier, code_challenge=challenge)


def build_authorize_url(
    authorization_endpoint: str,
    *,
    client_id: str,
    redirect_uri: str,
    pkce: PkcePair,
    state: str,
    nonce: str,
    scope: str = "openid profile email offline_access",
) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": scope,
            "state": state,
            "nonce": nonce,
            "code_challenge": pkce.code_challenge,
            "code_challenge_method": pkce.method,
        }
    )
    return f"{authorization_endpoint}?{query}"


def verify_id_token(
    id_token: str,
    jwks_data: dict[str, Any],
    *,
    expected_issuer: str,
    expected_client_id: str,
    expected_nonce: str,
) -> dict[str, Any]:
    key_set = jwk.KeySet.import_key_set(jwks_data)
    decoded = jwt.decode(
        id_token,
        key_set,
        algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"],
    )
    claims_registry = jwt.JWTClaimsRegistry(
        iss={"essential": True, "value": expected_issuer},
        aud={"essential": True, "value": expected_client_id},
        sub={"essential": True},
        exp={"essential": True},
        nonce={"essential": True, "value": expected_nonce},
    )
    claims_registry.validate(decoded.claims)
    return dict(decoded.claims)


def save_credentials(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    finally:
        if tmp.exists():
            os.chmod(tmp, 0o600)
    tmp.replace(path)


def wait_for_loopback_callback(port: int, expected_state: str, timeout: float = 180.0) -> str:
    """仅监听 127.0.0.1 接收单次 OIDC 回调并校验 state。"""
    result: dict[str, str | None] = {"code": None, "error": None}
    done = threading.Event()

    class CallbackHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlsplit(self.path)
            if parsed.path != "/callback":
                self.send_response(404)
                self.end_headers()
                return
            params = parse_qs(parsed.query)
            got_state = (params.get("state") or [""])[0]
            got_error = (params.get("error") or [""])[0]
            got_code = (params.get("code") or [""])[0]

            if got_error:
                result["error"] = f"授权被拒绝：{got_error}"
            elif not secrets.compare_digest(got_state, expected_state):
                result["error"] = "state 校验失败，可能存在 CSRF 攻击"
            elif not got_code:
                result["error"] = "回调缺少 code 参数"
            else:
                result["code"] = got_code

            self.send_response(200 if result["code"] else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            body = (
                "<h3>登录成功，请返回客户端窗口。</h3>"
                if result["code"]
                else f"<h3>登录失败：{result['error']}</h3>"
            )
            self.wfile.write(body.encode("utf-8"))
            done.set()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server = http.server.HTTPServer(("127.0.0.1", port), CallbackHandler)
    server.timeout = 0.5
    thread = threading.Thread(target=lambda: _serve_until_event(server, done), daemon=True)
    thread.start()
    try:
        if not done.wait(timeout):
            raise TimeoutError("等待浏览器登录回调超时")
        if result["error"]:
            raise RuntimeError(result["error"])
        assert result["code"] is not None
        return result["code"]
    finally:
        done.set()
        thread.join(timeout=2)
        server.server_close()


def _serve_until_event(server: http.server.HTTPServer, done: threading.Event) -> None:
    while not done.is_set():
        server.handle_request()


def login_interactive(
    issuer: str,
    client_id: str,
    *,
    port: int = 18923,
    credential_file: Path = DEFAULT_CREDENTIAL_FILE,
    timeout: float = 30.0,
) -> dict[str, Any]:
    issuer = issuer.rstrip("/")
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    pkce = generate_pkce_pair()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)

    with httpx.Client(timeout=timeout) as client:
        metadata = client.get(f"{issuer}/.well-known/openid-configuration").raise_for_status().json()
        if metadata.get("issuer") != issuer:
            raise RuntimeError(f"Discovery issuer 不匹配：{metadata.get('issuer')}")

        auth_url = build_authorize_url(
            metadata["authorization_endpoint"],
            client_id=client_id,
            redirect_uri=redirect_uri,
            pkce=pkce,
            state=state,
            nonce=nonce,
        )
        print(f"正在打开浏览器前往登录：\n{auth_url}\n")
        webbrowser.open(auth_url)

        code = wait_for_loopback_callback(port=port, expected_state=state)
        token_resp = client.post(
            metadata["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": pkce.code_verifier,
            },
        )
        token_resp.raise_for_status()
        tokens = token_resp.json()
        jwks_data = client.get(metadata["jwks_uri"]).raise_for_status().json()

    claims = verify_id_token(
        tokens["id_token"],
        jwks_data,
        expected_issuer=issuer,
        expected_client_id=client_id,
        expected_nonce=nonce,
    )
    record = {
        "issuer": issuer,
        "sub": claims["sub"],
        "preferred_username": claims.get("preferred_username") or claims.get("name"),
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "expires_in": tokens.get("expires_in"),
    }
    save_credentials(credential_file, record)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="farfarfun CLI / Game 客户端统一登录工具")
    parser.add_argument("--issuer", default="https://id.farfarfun.com")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--port", type=int, default=18923)
    args = parser.parse_args()
    record = login_interactive(args.issuer, args.client_id, port=args.port)
    print(f"登录成功！sub={record['sub']}，凭据已保存至 {DEFAULT_CREDENTIAL_FILE}")


if __name__ == "__main__":
    main()
