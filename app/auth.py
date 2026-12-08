"""Autenticação opcional via `APP_PASSWORD` para exposição remota."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from fastapi import HTTPException, Request, status

from app.config import Settings, get_settings

SESSION_COOKIE_NAME = "diario_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 dias


def is_auth_enabled(settings: Settings | None = None) -> bool:
    """Indica se a proteção por senha está ativa no ambiente atual."""
    cfg = settings or get_settings()
    return bool(cfg.app_password)


def _signing_key(settings: Settings) -> bytes:
    """Deriva chave HMAC estável a partir de `SESSION_SECRET` ou `APP_PASSWORD`."""
    if settings.session_secret:
        return settings.session_secret.encode("utf-8")
    return hashlib.sha256(
        f"diario-concertos:{settings.app_password}".encode("utf-8")
    ).digest()


def create_session_token(settings: Settings | None = None) -> str:
    """Emite token de sessão assinado com timestamp e nonce."""
    cfg = settings or get_settings()
    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)
    payload = f"{ts}:{nonce}"
    sig = hmac.new(_signing_key(cfg), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_session_token(token: str | None, settings: Settings | None = None) -> bool:
    """Valida assinatura HMAC e expiração do token de sessão."""
    if not token:
        return False
    cfg = settings or get_settings()
    if not cfg.app_password:
        return True

    parts = token.split(":")
    if len(parts) != 3:
        return False
    ts_str, nonce, sig = parts
    if not ts_str.isdigit() or not nonce:
        return False

    now = int(time.time())
    issued_at = int(ts_str)
    if issued_at > now + 60 or (now - issued_at) > SESSION_MAX_AGE:
        return False

    payload = f"{ts_str}:{nonce}"
    expected_sig = hmac.new(
        _signing_key(cfg), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(sig, expected_sig)


def check_password(candidate: str, settings: Settings | None = None) -> bool:
    """Compara a senha enviada em tempo constante."""
    cfg = settings or get_settings()
    if not cfg.app_password:
        return True
    return hmac.compare_digest(candidate, cfg.app_password)


def is_request_authenticated(request: Request) -> bool:
    """Verifica cookie de sessão ou header Bearer quando autenticação está ativa."""
    cfg = get_settings()
    if not is_auth_enabled(cfg):
        return True

    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if verify_session_token(cookie_token, cfg):
        return True

    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        return check_password(token, cfg)

    return False


def require_auth(request: Request) -> None:
    """Dependência FastAPI que exige sessão autenticada quando `APP_PASSWORD` está ativo."""
    if not is_request_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação necessária.",
        )
