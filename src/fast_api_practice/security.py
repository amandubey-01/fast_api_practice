from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import settings

_password_hasher = PasswordHasher()
_DUMMY_HASH = _password_hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        verified = _password_hasher.verify(password_hash or _DUMMY_HASH, password)
    except InvalidHashError:
        # Pre-authentication accounts have an unusable password hash.
        _password_hasher.verify(_DUMMY_HASH, "not-a-real-password")
        return False
    except VerificationError:
        return False
    return bool(password_hash) and verified


def create_token(user_id: int) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(
        claims, settings.secret_key.get_secret_value(), algorithm=settings.algorithm
    )


def decode_token(token: str) -> int:
    claims = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[settings.algorithm],
        options={"require": ["sub", "iat", "exp"]},
    )
    return int(claims["sub"])
