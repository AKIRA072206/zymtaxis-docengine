"""Signed session cookies, CSRF tokens and authentication middleware.

Session tokens are HMAC-SHA256 signed JSON payloads stored in an HttpOnly
cookie.  Mutating HTML form requests must also present a CSRF token derived
from the session token.  Machine telemetry endpoints authenticate with their
own ``X-Deployment-Key`` header and are intentionally exempt.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from contextvars import ContextVar
from typing import Optional
from urllib.parse import parse_qs, quote

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse

from docengine.config import settings

SESSION_COOKIE = "docengine_session"
PUBLIC_PATHS = {"/login", "/health", "/favicon.ico"}
PUBLIC_PREFIXES = ("/static/", "/api/telemetry/")

csrf_token_var: ContextVar[str] = ContextVar("csrf_token", default="")


def current_csrf_token() -> str:
    return csrf_token_var.get()


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(data: str) -> str:
    secret = settings.secret_key.encode("utf-8")
    return _b64encode(hmac.new(secret, data.encode("utf-8"), hashlib.sha256).digest())


def create_session_token(user_id: int, username: str, max_age_seconds: Optional[int] = None) -> str:
    max_age = max_age_seconds if max_age_seconds is not None else settings.session_max_age_seconds
    payload = {"uid": int(user_id), "u": username, "exp": int(time.time()) + int(max_age)}
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_sign(body)}"


def read_session_token(token: Optional[str]) -> Optional[dict]:
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(body)):
        return None
    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, TypeError, binascii.Error):
        return None
    if not isinstance(payload, dict):
        return None
    try:
        expires = int(payload.get("exp", 0))
    except (TypeError, ValueError):
        return None
    if expires < int(time.time()) or "uid" not in payload:
        return None
    return payload


def csrf_token_for_session(session_token: str) -> str:
    return _sign("csrf:" + session_token)


def safe_next(next_url: Optional[str], default: str = "/businesses") -> str:
    candidate = (next_url or "").strip()
    if not candidate.startswith("/") or candidate.startswith("//") or "\\" in candidate:
        return default
    return candidate


class AuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        token = request.cookies.get(SESSION_COOKIE)

        # Public login page: skip auth but still redirect authenticated users.
        if path == "/login" and request.method == "GET":
            if read_session_token(token) is not None:
                return RedirectResponse("/businesses", status_code=303)
            csrf_token_var.set("")
            return await call_next(request)

        if path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES):
            csrf_token_var.set("")
            return await call_next(request)

        payload = read_session_token(token)
        if payload is None:
            if path.startswith("/api/"):
                return JSONResponse({"detail": "No autenticado"}, status_code=401)
            target = quote(path, safe="/")
            if request.url.query:
                target += "?" + quote(request.url.query, safe="=&")
            return RedirectResponse(f"/login?next={target}", status_code=303)

        request.state.username = payload.get("u", "")
        csrf = csrf_token_for_session(token)
        csrf_token_var.set(csrf)

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            # Read the body first so BaseHTTPMiddleware caches it for the
            # downstream route, then validate the CSRF form field.
            body = await request.body()
            content_type = request.headers.get("content-type", "")
            if "application/x-www-form-urlencoded" in content_type:
                parsed = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
                provided = (parsed.get("_csrf") or [""])[0]
            elif "multipart/form-data" in content_type:
                form = await request.form()
                provided = form.get("_csrf")
            else:
                provided = None
            if not isinstance(provided, str) or not hmac.compare_digest(provided, csrf):
                return PlainTextResponse("Token CSRF inválido o ausente.", status_code=400)

        return await call_next(request)
