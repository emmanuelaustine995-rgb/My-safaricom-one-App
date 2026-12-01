from datetime import datetime, timedelta, timezone
import re
import jwt
from pwdlib import PasswordHash
from .settings import settings

_password_hash = PasswordHash.recommended()
_PHONE_RE = re.compile(r"^\+[1-9][0-9]{7,14}$")


def normalize_phone(phone: str) -> str:
    value = phone.strip().replace(" ", "").replace("-", "")
    if value.startswith("0") and len(value) == 10:
        value = "+254" + value[1:]
    elif value.startswith("254"):
        value = "+" + value
    if not _PHONE_RE.fullmatch(value):
        raise ValueError("Enter a valid phone number with country code, e.g. +2547XXXXXXXX")
    return value


def hash_password(password: str) -> str:
    if len(password) < 10 or len(password) > 128:
        raise ValueError("Password must be between 10 and 128 characters")
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        return False


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def read_access_token(token: str) -> int:
    payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    subject = payload.get("sub")
    if not subject or not subject.isdigit():
        raise jwt.InvalidTokenError("Invalid subject")
    return int(subject)
