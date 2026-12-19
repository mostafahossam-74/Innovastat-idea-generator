"""Password hashing, login sessions, and invite / password-reset links.

Tokens are random 256-bit strings. Only their SHA-256 hash is stored, so a
database leak does not expose working sessions or invite links. Passwords are
hashed with scrypt (Python standard library).
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuthToken, User, as_utc, utcnow

_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 64}
MIN_PASSWORD_LENGTH = 10


class AuthError(ValueError):
    pass


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return hmac.compare_digest(digest.hex(), digest_hex)


def check_password_strength(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Use at least {MIN_PASSWORD_LENGTH} characters.")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User, kind: str) -> str:
    """Create a session / invite / reset token. Returns the raw token (shown once, never stored)."""
    s = get_settings()
    lifetime = timedelta(days=s.session_days) if kind == "session" else (
        timedelta(days=s.invite_days) if kind == "invite" else timedelta(hours=2))
    if kind in ("invite", "reset"):
        # Only the newest link works.
        for old in db.scalars(select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.kind == kind,
                                                      AuthToken.used_at.is_(None))).all():
            old.used_at = utcnow()
    raw = secrets.token_urlsafe(32)
    db.add(AuthToken(user_id=user.id, kind=kind, token_hash=_hash_token(raw), expires_at=utcnow() + lifetime))
    return raw


def find_token(db: Session, raw: str, kinds: tuple[str, ...]) -> AuthToken | None:
    tok = db.scalar(select(AuthToken).where(AuthToken.token_hash == _hash_token(raw), AuthToken.kind.in_(kinds)))
    if tok is None or tok.used_at is not None or as_utc(tok.expires_at) < utcnow():
        return None
    return tok


def login(db: Session, email: str, password: str) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    # Same message for every failure, so the form doesn't reveal which emails exist.
    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise AuthError("Incorrect email or password.")
    if user.pending_approval:
        raise AuthError("Your account is waiting for approval by the Innovastat team.")
    if not user.active:
        raise AuthError("This account is deactivated.")
    user.last_login_at = utcnow()
    token = issue_token(db, user, "session")
    db.commit()
    return user, token


def logout(db: Session, raw: str) -> None:
    tok = find_token(db, raw, ("session",))
    if tok:
        tok.used_at = utcnow()
        db.commit()


def set_password_with_token(db: Session, raw: str, password: str) -> User:
    tok = find_token(db, raw, ("invite", "reset"))
    if tok is None:
        raise AuthError("This link is invalid or has expired. Ask an administrator for a new one.")
    check_password_strength(password)
    user = tok.user
    user.password_hash = hash_password(password)
    tok.used_at = utcnow()
    # Signing out everywhere else after a password change.
    for s in db.scalars(select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.kind == "session",
                                                AuthToken.used_at.is_(None))).all():
        s.used_at = utcnow()
    db.commit()
    return user


def user_for_session(db: Session, raw: str) -> User | None:
    tok = find_token(db, raw, ("session",))
    if tok is None or not tok.user.active or tok.user.pending_approval:
        return None
    return tok.user
