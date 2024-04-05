import redis
from app.core.config import settings

redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)


def blacklist_token(jti: str, expire_seconds: int) -> None:
    """Add a token's jti to the blacklist (used for logout/revocation)."""
    redis_client.setex(f"blacklist:{jti}", expire_seconds, "1")


def is_token_blacklisted(jti: str) -> bool:
    return redis_client.exists(f"blacklist:{jti}") == 1


def store_token(key: str, value: str, expire_seconds: int) -> None:
    redis_client.setex(key, expire_seconds, value)


def get_token(key: str) -> str | None:
    return redis_client.get(key)


def delete_token(key: str) -> None:
    redis_client.delete(key)
