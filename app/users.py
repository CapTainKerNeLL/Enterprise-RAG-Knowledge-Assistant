"""User storage."""
from .auth import hash_password


def create_user(pool, username, password, role="employee", departments=()):
    """Create a user. Returns False if the username already exists."""
    if role not in ("admin", "employee"):
        raise ValueError("role must be 'admin' or 'employee'")
    departments = sorted({d.strip().lower() for d in departments if d.strip()})
    with pool.connection() as conn:
        return conn.execute(
            "INSERT INTO users (username, password_hash, role, departments)"
            " VALUES (%s, %s, %s, %s) ON CONFLICT (username) DO NOTHING",
            (username, hash_password(password), role, departments),
        ).rowcount > 0


def get_user(pool, username):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE username = %s", (username,)
        ).fetchone()
