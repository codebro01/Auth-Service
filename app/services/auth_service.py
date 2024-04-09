from datetime import datetime, timedelta
from uuid import uuid4

import pyotp
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.redis import store_token, get_token, delete_token, blacklist_token
from app.core.email import send_verification_email, send_password_reset_email
from app.models.user import User, OAuthProvider
from app.schemas.user import UserRegister


def register_user(db: Session, payload: UserRegister) -> User:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # send verification email
    token = str(uuid4())
    store_token(f"verify:{token}", str(user.id), expire_seconds=86400)  # 24hrs
    send_verification_email(user.email, token)

    return user


def verify_email(db: Session, token: str) -> User:
    user_id = get_token(f"verify:{token}")
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid or expired verification link")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_verified = True
    db.commit()
    delete_token(f"verify:{token}")
    return user


def login_user(db: Session, email: str, password: str) -> dict:
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password or ""):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is inactive")

    if user.is_2fa_enabled:
        # return partial token — frontend must verify TOTP next
        temp_token = str(uuid4())
        store_token(f"2fa_pending:{temp_token}", str(user.id), expire_seconds=300)
        return {"requires_2fa": True, "temp_token": temp_token}

    user.last_login = datetime.utcnow()
    db.commit()

    return _issue_tokens(user)


def verify_2fa_and_login(db: Session, temp_token: str, code: str) -> dict:
    user_id = get_token(f"2fa_pending:{temp_token}")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid or expired 2FA session")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    totp = pyotp.TOTP(user.totp_secret)
    if not totp.verify(code):
        raise HTTPException(status_code=401, detail="Invalid 2FA code")

    delete_token(f"2fa_pending:{temp_token}")
    user.last_login = datetime.utcnow()
    db.commit()

    return _issue_tokens(user)


def refresh_access_token(db: Session, refresh_token: str) -> dict:
    payload = decode_token(refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid token type")

    jti = payload.get("jti")
    stored = get_token(f"refresh:{jti}")
    if not stored:
        raise HTTPException(status_code=401, detail="Refresh token revoked or expired")

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    # rotate refresh token
    delete_token(f"refresh:{jti}")
    return _issue_tokens(user)


def logout_user(refresh_token: str) -> None:
    try:
        payload = decode_token(refresh_token)
        jti = payload.get("jti")
        if jti:
            delete_token(f"refresh:{jti}")
    except Exception:
        pass  # already invalid, that's fine


def forgot_password(db: Session, email: str) -> None:
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return  # don't reveal whether email exists

    token = str(uuid4())
    store_token(f"reset:{token}", str(user.id), expire_seconds=3600)  # 1hr
    send_password_reset_email(user.email, token)


def reset_password(db: Session, token: str, new_password: str) -> None:
    user_id = get_token(f"reset:{token}")
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link")

    user = db.query(User).filter(User.id == int(user_id)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.hashed_password = get_password_hash(new_password)
    db.commit()
    delete_token(f"reset:{token}")


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.hashed_password or ""):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.hashed_password = get_password_hash(new_password)
    db.commit()


def enable_2fa(user: User, db: Session) -> dict:
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    qr_uri = totp.provisioning_uri(name=user.email, issuer_name="AuthService")

    # store secret temporarily until verified
    store_token(f"2fa_setup:{user.id}", secret, expire_seconds=600)
    return {"secret": secret, "qr_uri": qr_uri}


def confirm_2fa(user: User, db: Session, code: str) -> None:
    secret = get_token(f"2fa_setup:{user.id}")
    if not secret:
        raise HTTPException(status_code=400, detail="2FA setup session expired")

    totp = pyotp.TOTP(secret)
    if not totp.verify(code):
        raise HTTPException(status_code=400, detail="Invalid code")

    user.totp_secret = secret
    user.is_2fa_enabled = True
    db.commit()
    delete_token(f"2fa_setup:{user.id}")


def disable_2fa(user: User, db: Session, code: str) -> None:
    if not user.is_2fa_enabled:
        raise HTTPException(status_code=400, detail="2FA is not enabled")

    totp = pyotp.TOTP(user.totp_secret)
    if not totp.verify(code):
        raise HTTPException(status_code=400, detail="Invalid code")

    user.totp_secret = None
    user.is_2fa_enabled = False
    db.commit()


def _issue_tokens(user: User) -> dict:
    access_token = create_access_token({"sub": str(user.id)})
    refresh_token = create_refresh_token({"sub": str(user.id)})

    # store refresh token jti in redis
    payload = decode_token(refresh_token)
    jti = payload.get("jti")
    expire_seconds = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    store_token(f"refresh:{jti}", str(user.id), expire_seconds=expire_seconds)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }
