import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id with library defaults: memory-hard, so a stolen hash is expensive to attack.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    # InvalidHashError is a ValueError, not a VerificationError, so a corrupted hash in the
    # column would raise instead of returning False and turn a login into a 500.
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def opaque_token() -> str:
    # Refresh and reset tokens are random, not derived: nothing about the user is guessable.
    return secrets.token_urlsafe(48)


def token_hash(token: str) -> str:
    # SHA-256 is enough here: the input is 48 random bytes, so there is nothing to brute-force.
    return hashlib.sha256(token.encode()).hexdigest()


def issue_access_token(user_id: str, role: str, secret: str, minutes: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=minutes)).timestamp()),
        "type": "access",
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, secret: str) -> dict:
    # Raises jwt.ExpiredSignatureError or jwt.InvalidTokenError; callers map those to 401.
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("not an access token")
    return payload
