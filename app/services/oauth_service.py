import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import User, OAuthProvider
from app.services.auth_service import _issue_tokens

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def get_google_oauth_url() -> str:
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"


async def handle_google_callback(db: Session, code: str) -> dict:
    # exchange code for tokens
    async with httpx.AsyncClient() as client:
        token_res = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_REDIRECT_URI,
            "grant_type": "authorization_code",
        })

    if token_res.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to exchange Google code")

    access_token = token_res.json().get("access_token")

    # fetch user info
    async with httpx.AsyncClient() as client:
        user_res = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"}
        )

    if user_res.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to fetch Google user info")

    google_user = user_res.json()
    email = google_user.get("email")
    name = google_user.get("name", "")
    google_id = google_user.get("id")

    # find or create user
    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            email=email,
            full_name=name,
            oauth_provider=OAuthProvider.GOOGLE,
            oauth_id=google_id,
            is_verified=True,  # Google emails are already verified
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    elif user.oauth_provider != OAuthProvider.GOOGLE:
        raise HTTPException(status_code=400, detail="Email already registered with password login")

    return _issue_tokens(user)
