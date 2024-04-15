from fastapi import APIRouter, Depends, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.security import get_current_user
from app.schemas.user import (
    UserRegister, UserLogin, UserResponse, TokenResponse,
    RefreshTokenRequest, ForgotPasswordRequest, ResetPasswordRequest,
    ChangePasswordRequest, Enable2FAResponse, Verify2FARequest,
)
from app.services import auth_service, oauth_service
from app.models.user import User

router = APIRouter()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    return auth_service.register_user(db, payload)


@router.get("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    auth_service.verify_email(db, token)
    return {"message": "Email verified successfully"}


@router.post("/login")
def login(payload: UserLogin, db: Session = Depends(get_db)):
    return auth_service.login_user(db, payload.email, payload.password)


@router.post("/login/2fa", response_model=TokenResponse)
def login_2fa(temp_token: str, payload: Verify2FARequest, db: Session = Depends(get_db)):
    return auth_service.verify_2fa_and_login(db, temp_token, payload.code)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    return auth_service.refresh_access_token(db, payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshTokenRequest):
    auth_service.logout_user(payload.refresh_token)


@router.post("/forgot-password", status_code=status.HTTP_204_NO_CONTENT)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    auth_service.forgot_password(db, payload.email)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    auth_service.reset_password(db, payload.token, payload.new_password)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    auth_service.change_password(db, current_user, payload.current_password, payload.new_password)


# 2FA
@router.post("/2fa/enable", response_model=Enable2FAResponse)
def enable_2fa(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return auth_service.enable_2fa(current_user, db)


@router.post("/2fa/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_2fa(
    payload: Verify2FARequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    auth_service.confirm_2fa(current_user, db, payload.code)


@router.post("/2fa/disable", status_code=status.HTTP_204_NO_CONTENT)
def disable_2fa(
    payload: Verify2FARequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    auth_service.disable_2fa(current_user, db, payload.code)


# OAuth - Google
@router.get("/oauth/google")
def google_login():
    url = oauth_service.get_google_oauth_url()
    return RedirectResponse(url)


@router.get("/oauth/google/callback", response_model=TokenResponse)
async def google_callback(code: str, db: Session = Depends(get_db)):
    return await oauth_service.handle_google_callback(db, code)
