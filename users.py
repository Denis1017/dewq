import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .db import connection
from .models import Credentials, ProfileFields
from .security import (COOKIE_NAME, DUMMY_SALT, PASSWORD_PREFIX, SESSION_SECONDS, Session,
                       changing_session, check_login_rate, check_origin, check_password,
                       current_session, hash_password, public_user, session_digest)

router = APIRouter(prefix="/api")


@router.post("/session")
def login(payload: Credentials, request: Request, response: Response):
    check_origin(request)
    check_login_rate(request)
    with connection() as db:
        user = db.execute("SELECT * FROM users WHERE login = ?", (payload.login,)).fetchone()
    salt = user["password_salt"] if user else DUMMY_SALT
    digest = user["password_hash"] if user else PASSWORD_PREFIX + "00" * 64
    verified = check_password(payload.password, salt, digest)
    if user is None or not verified:
        raise HTTPException(401, "Invalid login or password")
    replacement = hash_password(payload.password) if not digest.startswith(PASSWORD_PREFIX) else None
    with connection() as db:
        user = db.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        if user is None or user["password_hash"] != digest or user["password_salt"] != salt:
            raise HTTPException(401, "Invalid login or password")
        if replacement:
            db.execute("UPDATE users SET password_salt = ?, password_hash = ? WHERE id = ?", (*replacement, user["id"]))
        old_sid = request.cookies.get(COOKIE_NAME)
        if old_sid:
            db.execute("DELETE FROM sessions WHERE sid_hash = ?", (session_digest(old_sid),))
        sid = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (time.time(),))
        db.execute("INSERT INTO sessions(sid_hash,user_id,csrf_token,expires_at) VALUES (?,?,?,?)",
                   (session_digest(sid), user["id"], csrf_token, time.time() + SESSION_SECONDS))
    response.set_cookie(COOKIE_NAME, sid, max_age=SESSION_SECONDS, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https", path="/")
    return {"user": public_user(user), "csrf_token": csrf_token}


@router.get("/me")
def me(session: Session = Depends(current_session)):
    return {"user": session.user, "csrf_token": session.csrf_token}


@router.patch("/me")
def update_me(payload: ProfileFields, session: Session = Depends(changing_session)):
    with connection() as db:
        db.execute(
            "UPDATE users SET display_name = ? WHERE id = ?",
            (payload.display_name, session.user["id"]),
        )
        user = db.execute("SELECT * FROM users WHERE id = ?", (session.user["id"],)).fetchone()
    return {"user": public_user(user), "csrf_token": session.csrf_token}


@router.delete("/session", status_code=204)
def logout(response: Response, session: Session = Depends(changing_session)):
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE sid_hash = ?", (session.sid_hash,))
    response.delete_cookie(COOKIE_NAME, path="/")
