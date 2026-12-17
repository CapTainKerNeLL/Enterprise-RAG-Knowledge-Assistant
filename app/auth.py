"""Password hashing and JWT helpers."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt


def hash_password(password: str) -> str:
    if not 8 <= len(password.encode()) <= 72:
        raise ValueError("Password must be 8 to 72 bytes long")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(username: str, secret: str, ttl_minutes: int) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)
    return jwt.encode({"sub": username, "exp": expiry}, secret, algorithm="HS256")


def decode_token(token: str, secret: str) -> str:
    """Return the username, or raise jwt.PyJWTError."""
    return jwt.decode(
        token, secret, algorithms=["HS256"], options={"require": ["sub", "exp"]}
    )["sub"]
