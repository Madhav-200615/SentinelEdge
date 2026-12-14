from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sys
import time
from dataclasses import dataclass
from typing import Any

from app import config

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
TOKEN_VERSION = 1


class AuthConfigError(ValueError):
    """Raised when authentication configuration is unsafe or incomplete."""


class AuthError(Exception):
    def __init__(self, status_code: int, code: str, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class AuthSettings:
    enabled: bool = True
    username: str = "supervisor"
    password_hash: str = ""
    secret: str = ""
    token_ttl_seconds: int = 28800
    cookie_name: str = config.AUTH_COOKIE_NAME
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_path: str = "/"

    @classmethod
    def from_config(cls) -> "AuthSettings":
        return cls(
            enabled=not config.AUTH_DISABLED,
            username=config.AUTH_USERNAME,
            password_hash=config.AUTH_PASSWORD_HASH,
            secret=config.AUTH_SECRET,
            token_ttl_seconds=config.AUTH_TOKEN_TTL_SECONDS,
            cookie_name=config.AUTH_COOKIE_NAME,
            cookie_secure=config.AUTH_COOKIE_SECURE,
            cookie_samesite=config.AUTH_COOKIE_SAMESITE,
            cookie_path=config.AUTH_COOKIE_PATH,
        )

    def validation_errors(self) -> list[str]:
        if not self.enabled:
            return []
        errors: list[str] = []
        if not self.username or len(self.username) > 128:
            errors.append("AI_SENTINEL_AUTH_USERNAME must be 1-128 characters.")
        if len(self.secret) < 32:
            errors.append("AI_SENTINEL_AUTH_SECRET must be at least 32 characters.")
        try:
            validate_password_hash(self.password_hash)
        except AuthConfigError as exc:
            errors.append(str(exc))
        if self.token_ttl_seconds < 60 or self.token_ttl_seconds > 604800:
            errors.append("AI_SENTINEL_AUTH_TOKEN_TTL_SECONDS must be between 60 and 604800.")
        if self.cookie_samesite not in {"lax", "strict", "none"}:
            errors.append("AI_SENTINEL_AUTH_COOKIE_SAMESITE must be lax, strict, or none.")
        if self.cookie_samesite == "none" and not self.cookie_secure:
            errors.append("SameSite=None cookies require AI_SENTINEL_AUTH_COOKIE_SECURE=1.")
        if self.cookie_name != config.AUTH_COOKIE_NAME:
            errors.append("The session cookie name is fixed and cannot be overridden.")
        return errors

    def validate(self) -> None:
        errors = self.validation_errors()
        if errors:
            raise AuthConfigError(" ".join(errors))


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    if not isinstance(password, str) or len(password) < 8:
        raise AuthConfigError("Password must contain at least 8 characters.")
    if len(password) > 1024:
        raise AuthConfigError("Password is too long.")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64encode(salt)}${_b64encode(digest)}"


def _parse_password_hash(encoded: str) -> tuple[int, int, int, bytes, bytes]:
    try:
        scheme, n_raw, r_raw, p_raw, salt_raw, digest_raw = encoded.split("$")
        if scheme != "scrypt":
            raise ValueError("unsupported scheme")
        n, r, p = int(n_raw), int(r_raw), int(p_raw)
        salt = _b64decode(salt_raw)
        digest = _b64decode(digest_raw)
    except (ValueError, TypeError) as exc:
        raise AuthConfigError("Invalid scrypt password hash format.") from exc
    if not (2**14 <= n <= 2**20 and 1 <= r <= 16 and 1 <= p <= 4):
        raise AuthConfigError("Password hash scrypt parameters are outside safe bounds.")
    if not 8 <= len(salt) <= 64 or not 16 <= len(digest) <= 64:
        raise AuthConfigError("Password hash salt or digest length is invalid.")
    return n, r, p, salt, digest


def validate_password_hash(encoded: str) -> None:
    if not encoded:
        raise AuthConfigError(
            "AI_SENTINEL_AUTH_PASSWORD_HASH is required. Generate one with "
            "'python -m app.auth hash-password'."
        )
    _parse_password_hash(encoded)


def verify_password(password: str, encoded: str) -> bool:
    if not isinstance(password, str) or len(password) > 1024:
        return False
    try:
        n, r, p, salt, expected = _parse_password_hash(encoded)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (AuthConfigError, ValueError):
        return False
    return hmac.compare_digest(actual, expected)


_DUMMY_HASH = hash_password("dummy-password-for-constant-time-login")


class AuthManager:
    def __init__(self, settings: AuthSettings):
        self.settings = settings
        self._revoked: dict[str, int] = {}

    @property
    def enabled(self) -> bool:
        return self.settings.enabled

    def issue_token(
        self,
        username: str | None = None,
        *,
        role: str = "supervisor",
        ttl_seconds: int | None = None,
    ) -> str:
        if not self.settings.secret:
            raise AuthConfigError("AI_SENTINEL_AUTH_SECRET is not configured.")
        now = int(time.time())
        ttl = self.settings.token_ttl_seconds if ttl_seconds is None else ttl_seconds
        payload = {
            "v": TOKEN_VERSION,
            "sub": username or self.settings.username,
            "role": role,
            "iat": now,
            "exp": now + ttl,
            "jti": secrets.token_urlsafe(18),
        }
        body = _b64encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
        signature = hmac.new(self.settings.secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        return f"{body}.{_b64encode(signature)}"

    def authenticate(self, username: str, password: str) -> tuple[str, dict[str, Any]]:
        username_ok = hmac.compare_digest(
            username.encode("utf-8"),
            self.settings.username.encode("utf-8"),
        )
        stored_hash = self.settings.password_hash if username_ok else _DUMMY_HASH
        password_ok = verify_password(password, stored_hash)
        if not (username_ok and password_ok):
            raise AuthError(401, "INVALID_CREDENTIALS", "Invalid username or password.")
        token = self.issue_token(self.settings.username)
        return token, self.verify_token(token)

    def verify_token(self, token: str) -> dict[str, Any]:
        if not token or len(token) > 4096:
            raise AuthError(401, "NOT_AUTHENTICATED", "Authentication is required.")
        try:
            body, signature_raw = token.split(".", 1)
            signature = _b64decode(signature_raw)
            expected = hmac.new(
                self.settings.secret.encode("utf-8"),
                body.encode("ascii"),
                hashlib.sha256,
            ).digest()
            if not hmac.compare_digest(signature, expected):
                raise ValueError("bad signature")
            payload = json.loads(_b64decode(body).decode("utf-8"))
        except (ValueError, TypeError, json.JSONDecodeError):
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.") from None
        if not isinstance(payload, dict):
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.")
        if payload.get("v") != TOKEN_VERSION:
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.")
        now = int(time.time())
        try:
            expires_at = int(payload["exp"])
            issued_at = int(payload["iat"])
        except (KeyError, TypeError, ValueError):
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.") from None
        if expires_at <= now:
            raise AuthError(401, "TOKEN_EXPIRED", "Session has expired. Sign in again.")
        if issued_at > now + 60:
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.")
        jti = payload.get("jti")
        if not isinstance(jti, str) or not jti:
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.")
        self._purge_revocations(now)
        if jti in self._revoked:
            raise AuthError(401, "SESSION_REVOKED", "Session has been signed out.")
        subject = payload.get("sub")
        if not isinstance(subject, str) or not hmac.compare_digest(
            subject.encode("utf-8"), self.settings.username.encode("utf-8")
        ):
            raise AuthError(401, "INVALID_TOKEN", "Session token is invalid.")
        if payload.get("role") != "supervisor":
            raise AuthError(403, "FORBIDDEN", "This account is not authorized for this action.")
        return payload

    def revoke(self, payload: dict[str, Any]) -> None:
        jti = payload.get("jti")
        expires_at = payload.get("exp")
        if isinstance(jti, str) and isinstance(expires_at, int):
            self._revoked[jti] = expires_at

    def _purge_revocations(self, now: int) -> None:
        if len(self._revoked) < 256:
            return
        self._revoked = {jti: exp for jti, exp in self._revoked.items() if exp > now}


auth_manager = AuthManager(AuthSettings.from_config())


def _main() -> int:
    import argparse
    import getpass

    parser = argparse.ArgumentParser(description="AI Sentinel authentication utilities.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    hash_parser = subparsers.add_parser("hash-password", help="Generate an AI_SENTINEL_AUTH_PASSWORD_HASH value.")
    hash_parser.add_argument("--password-stdin", action="store_true", help="Read the password from stdin.")
    subparsers.add_parser("generate-secret", help="Generate an AI_SENTINEL_AUTH_SECRET value.")
    args = parser.parse_args()

    if args.command == "hash-password":
        if args.password_stdin:
            password = sys.stdin.read().rstrip("\n")
        else:
            password = getpass.getpass("Password: ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                print("Passwords do not match.")
                return 2
        try:
            print(hash_password(password))
        except AuthConfigError as exc:
            print(str(exc))
            return 2
        return 0

    if args.command == "generate-secret":
        print(secrets.token_urlsafe(48))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(_main())
