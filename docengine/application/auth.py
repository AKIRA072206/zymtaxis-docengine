"""Application user management and password verification.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a random salt; plaintext
passwords are never persisted or logged.  Authentication is intentionally
minimal: enough to gate the internal tool without adding external dependencies.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Optional

from sqlalchemy.orm import Session

PASSWORD_ALGORITHM = "pbkdf2_sha256"
PASSWORD_ITERATIONS = 600_000
PASSWORD_MIN_LENGTH = 8
PRODUCTION_PASSWORD_MIN_LENGTH = 12
WEAK_BOOTSTRAP_PASSWORDS = {
    "admin",
    "password",
    "changeme",
    "change-this-admin-password",
}
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,50}$")

# Used to keep login timing similar when the username does not exist.
_DUMMY_HASH = (
    f"{PASSWORD_ALGORITHM}${PASSWORD_ITERATIONS}$"
    + secrets.token_hex(16)
    + "$"
    + "0" * 64
)


class AuthError(Exception):
    """Expected authentication/user-management failure."""


def normalize_username(username: str) -> str:
    return (username or "").strip().lower()


def hash_password(password: str, *, iterations: int = PASSWORD_ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), iterations)
    return f"{PASSWORD_ALGORITHM}${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt, expected = (stored_hash or "").split("$")
        if algorithm != PASSWORD_ALGORITHM:
            return False
        iterations = int(iterations_text)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("ascii"), iterations)
    return hmac.compare_digest(digest.hex(), expected)


def _validate_credentials(username: str, password: str) -> None:
    if not USERNAME_RE.match(username):
        raise AuthError("Usuario inválido: use 3-50 caracteres (letras, números, ., _, -).")
    if len(password) < PASSWORD_MIN_LENGTH:
        raise AuthError(f"La contraseña debe tener al menos {PASSWORD_MIN_LENGTH} caracteres.")


def create_user(session: Session, repo, username: str, password: str):
    normalized = normalize_username(username)
    _validate_credentials(normalized, password)
    if repo.get_user_by_username(normalized) is not None:
        raise AuthError("Ya existe un usuario con ese nombre.")
    user = repo.create_user(username=normalized, password_hash=hash_password(password), is_active=True)
    session.commit()
    return user


def bootstrap_admin(session: Session, repo, username: str, password: str, *, production: bool = False):
    """Create the first admin only when the users table is empty.

    Returns the created user, or ``None`` when users already exist.  Missing or
    weak credentials fail loudly instead of leaving the app without a way in.
    """
    if repo.count_users() > 0:
        return None
    normalized = normalize_username(username)
    if not normalized or not password:
        raise AuthError(
            "No hay usuarios: configure ADMIN_USERNAME/ADMIN_PASSWORD o cree uno con "
            "`python -m docengine.cli create-user <usuario>`."
        )
    if production and (
        len(password) < PRODUCTION_PASSWORD_MIN_LENGTH
        or password.lower() in WEAK_BOOTSTRAP_PASSWORDS
    ):
        raise AuthError(
            "ADMIN_PASSWORD débil para producción: use al menos "
            f"{PRODUCTION_PASSWORD_MIN_LENGTH} caracteres y evite contraseñas por defecto."
        )
    return create_user(session, repo, normalized, password)


def reset_password(session: Session, repo, username: str, password: str):
    normalized = normalize_username(username)
    user = repo.get_user_by_username(normalized)
    if user is None:
        raise AuthError("Usuario no encontrado.")
    _validate_credentials(normalized, password)
    user.password_hash = hash_password(password)
    session.commit()
    return user


def authenticate_user(repo, username: str, password: str):
    normalized = normalize_username(username)
    user = repo.get_user_by_username(normalized)
    if user is None or not user.is_active:
        verify_password(password, _DUMMY_HASH)
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user
