"""Small independent helpers for local setup and password policy."""
import os
import re
import secrets

# Deny legacy demo password and a few obvious weak choices, even at login.
COMMON = {"demo123", "password", "password123", "password1234", "123456789012", "qwertyuiop12", "admin12345678", "letmein123456"}


def blocked_password(value):
    return value.strip().casefold() in COMMON


def valid_password(value):
    return 12 <= len(value) <= 128 and bool(value.strip()) and not blocked_password(value)


def valid_username(value):
    return bool(re.fullmatch(r"[a-z0-9_.-]{3,40}", value))


def load_secret(path):
    """Persist a private random signing key across server restarts."""
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        value = path.read_text(encoding="ascii").strip()
    else:
        value = secrets.token_hex(32)
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(value)
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise RuntimeError("Invalid local secret key; restore the key or set SECRET_KEY securely.")
    return value
