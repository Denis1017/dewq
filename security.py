import hashlib
import hmac
import secrets
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from threading import BoundedSemaphore, Lock

from fastapi import Depends, HTTPException, Request

from .db import connection
from .models import UserProfile

COOKIE_NAME = "helpdesk_session"
SESSION_SECONDS = 8 * 60 * 60
PASSWORD_PREFIX = "scrypt$16384$8$5$"
PASSWORD_WORK = BoundedSemaphore(2)
DUMMY_SALT = "00" * 16
LOGIN_WINDOW = 60
LOGIN_ATTEMPTS = 12
login_attempts = OrderedDict()
login_lock = Lock()


def password_digest(password, salt, parallelism=5):
    return hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=16384, r=8, p=parallelism).hex()


def hash_password(password):
    salt = secrets.token_hex(16)
    with PASSWORD_WORK:
        return salt, PASSWORD_PREFIX + password_digest(password, salt)


def check_password(password, salt, digest):
    with PASSWORD_WORK:
        current = PASSWORD_PREFIX + password_digest(password, salt)
        legacy = password_digest(password, salt, parallelism=1)
    candidate = current if digest.startswith(PASSWORD_PREFIX) else legacy
    return hmac.compare_digest(candidate, digest)


def check_login_rate(request):
    address = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with login_lock:
        attempts = login_attempts.setdefault(address, deque())
        login_attempts.move_to_end(address)
        while attempts and attempts[0] <= now - LOGIN_WINDOW:
            attempts.popleft()
        while len(login_attempts) > 4096:
            login_attempts.popitem(last=False)
        if len(attempts) >= LOGIN_ATTEMPTS:
            retry_after = max(1, int(LOGIN_WINDOW - (now - attempts[0])) + 1)
            raise HTTPException(429, "Too many login attempts", headers={"Retry-After": str(retry_after)})
        attempts.append(now)


def session_digest(sid):
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def public_user(row):
    return UserProfile(**{key: row[key] for key in ("id", "login", "display_name", "role")}).model_dump()


@dataclass
class Session:
    user: dict
    sid_hash: str
    csrf_token: str


def current_session(request: Request):
    sid = request.cookies.get(COOKIE_NAME)
    if not sid or len(sid) > 256:
        raise HTTPException(401, "Authentication required")
    digest = session_digest(sid)
    with connection() as db:
        row = db.execute(
            "SELECT u.id, u.login, u.display_name, u.role, s.csrf_token "
            "FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.sid_hash = ? AND s.expires_at > ?",
            (digest, time.time()),
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Authentication required")
    return Session(public_user(row), digest, row["csrf_token"])


def check_origin(request):
    origin = request.headers.get("origin")
    expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
    if origin is not None and origin != expected:
        raise HTTPException(403, "Origin is not allowed")


def changing_session(request: Request, session: Session = Depends(current_session)):
    check_origin(request)
    supplied = request.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(supplied.encode("utf-8"), session.csrf_token.encode("utf-8")):
        raise HTTPException(403, "CSRF token is invalid")
    return session


def require_role(user, role):
    if user["role"] != role:
        raise HTTPException(403, "Action is not allowed for this role")
