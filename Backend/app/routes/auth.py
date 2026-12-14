from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth
from app.errors import CodedHTTPException

router = APIRouter(tags=["Authentication"])
logger = logging.getLogger("ai_sentinel.auth")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


@router.post("/auth/login")
def login(body: LoginRequest, response: Response):
    manager = auth.auth_manager
    if not manager.enabled:
        raise HTTPException(
            status_code=409,
            detail="Authentication is disabled by server configuration.",
        )
    try:
        token, claims = manager.authenticate(body.username, body.password)
    except auth.AuthError as exc:
        logger.warning(
            "authentication_failed",
            extra={"event": "authentication_failed"},
        )
        raise CodedHTTPException(
            exc.status_code,
            exc.detail,
            code=exc.code,
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    settings = manager.settings
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.token_ttl_seconds,
        path=settings.cookie_path,
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    logger.info(
        "authentication_succeeded",
        extra={"event": "authentication_succeeded"},
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": max(0, int(claims["exp"]) - int(time.time())),
        "user": {"username": claims["sub"], "role": claims["role"]},
    }


@router.post("/auth/logout")
def logout(request: Request, response: Response):
    manager = auth.auth_manager
    claims: dict[str, Any] = getattr(request.state, "auth", {}) or {}
    manager.revoke(claims)
    response.delete_cookie(
        key=manager.settings.cookie_name,
        path=manager.settings.cookie_path,
        secure=manager.settings.cookie_secure,
        httponly=True,
        samesite=manager.settings.cookie_samesite,
    )
    response.headers["Cache-Control"] = "no-store"
    return {"logged_out": True}


@router.get("/auth/me")
def me(request: Request):
    claims: dict[str, Any] = getattr(request.state, "auth", {}) or {}
    return {
        "username": claims.get("sub"),
        "role": claims.get("role"),
        "expires_at": claims.get("exp"),
        "auth_disabled": bool(claims.get("auth_disabled", False)),
    }
