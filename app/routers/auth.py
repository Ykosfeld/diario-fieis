"""Endpoints de status e sessão para autenticação opcional."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_MAX_AGE,
    check_password,
    create_session_token,
    is_auth_enabled,
    is_request_authenticated,
)
from app.schemas import AuthStatusResponse, LoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(request: Request) -> AuthStatusResponse:
    """Retorna se a proteção por senha está habilitada e se o cliente está autenticado."""
    return AuthStatusResponse(
        auth_enabled=is_auth_enabled(),
        authenticated=is_request_authenticated(request),
    )


@router.post("/login", response_model=AuthStatusResponse)
def login(payload: LoginRequest, request: Request, response: Response) -> AuthStatusResponse:
    """Valida a senha configurada em `APP_PASSWORD` e grava cookie de sessão HttpOnly."""
    enabled = is_auth_enabled()
    if enabled and not check_password(payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha incorreta.",
        )

    if enabled:
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=create_session_token(),
            max_age=SESSION_MAX_AGE,
            httponly=True,
            samesite="lax",
            secure=is_https,
            path="/",
        )

    return AuthStatusResponse(auth_enabled=enabled, authenticated=True)


@router.post("/logout", response_model=AuthStatusResponse)
def logout(response: Response) -> AuthStatusResponse:
    """Remove o cookie de sessão do navegador."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    enabled = is_auth_enabled()
    return AuthStatusResponse(auth_enabled=enabled, authenticated=not enabled)
